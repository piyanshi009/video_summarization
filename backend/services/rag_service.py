import json
import math
import os
import re
import time
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
from dotenv import load_dotenv

from .rag_chunker import chunk_transcript
from .firestore_store import load_cached_json_artifact

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(PROJECT_ROOT / ".env")


# =========================================================
# EMBEDDING PROVIDERS (MODULAR INTERFACE)
# =========================================================

class BaseEmbeddingProvider:
    """Abstract interface for semantic embedding providers."""
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError

    def embed_query(self, query: str) -> List[float]:
        results = self.embed_texts([query])
        return results[0] if results else []

    @property
    def model_name(self) -> str:
        return "base"


class LocalSemanticEmbeddingProvider(BaseEmbeddingProvider):
    """
    Lightweight, fast, self-contained semantic vectorizer using sublinear TF-IDF
    and character n-grams. Requires zero heavy packages, runs fully offline in NumPy,
    and acts as a high-reliability fallback.
    """
    def __init__(self, vocabulary_size: int = 4096):
        self.vocab_size = vocabulary_size

    @property
    def model_name(self) -> str:
        return "local-tfidf-vectorizer"

    def _hash_token(self, token: str) -> int:
        h = 2166136261
        for ch in token.encode("utf-8"):
            h = (h ^ ch) * 16777619
        return (h & 0x7FFFFFFF) % self.vocab_size

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        results = []
        for text in texts:
            words = re.findall(r"\b[a-zA-Z0-9_]{2,}\b", text.lower())
            vec = np.zeros(self.vocab_size, dtype=np.float32)

            for w in words:
                idx = self._hash_token(w)
                vec[idx] += 1.0

            # Also add 3-gram char hashes for spelling & substring matching
            cleaned = text.lower()
            for k in range(len(cleaned) - 2):
                tri = cleaned[k:k+3]
                idx = self._hash_token(tri)
                vec[idx] += 0.5

            # Sublinear scaling (1 + log(tf))
            nz = vec > 0
            vec[nz] = 1.0 + np.log(vec[nz])

            # L2 normalize
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm

            results.append(vec.tolist())
        return results


def get_default_embedding_provider() -> BaseEmbeddingProvider:
    """Returns the self-contained local semantic vectorizer (no external embedding API required)."""
    return LocalSemanticEmbeddingProvider()


# =========================================================
# COSINE SIMILARITY MATH
# =========================================================

def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """Computes cosine similarity between two 1D vectors."""
    a = np.array(vec_a, dtype=np.float32)
    b = np.array(vec_b, dtype=np.float32)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


# =========================================================
# VECTOR STORE & INDEXING
# =========================================================

def get_rag_index_path(video_id: str) -> Path:
    return OUTPUT_DIR / f"{video_id}_rag.json"


def load_rag_index(video_id: str) -> Optional[Dict[str, Any]]:
    """Loads a previously computed RAG index for the given video."""
    path = get_rag_index_path(video_id)
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def save_rag_index(video_id: str, index_data: Dict[str, Any]) -> None:
    """Persists a RAG index to outputs/{video_id}_rag.json."""
    path = get_rag_index_path(video_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(index_data, f, ensure_ascii=False, indent=2)


def index_video_transcript(
    video_id: str,
    force: bool = False,
    transcript_segments: Optional[List[Dict[str, Any]]] = None,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Divides the video's transcript into semantic chunks, generates embeddings,
    and stores them persistently in outputs/{video_id}_rag.json.
    Reuses existing index if force=False.
    """
    if not force:
        existing = load_rag_index(video_id)
        if existing and existing.get("chunks"):
            return existing

    # Load transcript segments if not provided (disk cache or Firestore fallback)
    if not transcript_segments:
        t_data = load_cached_json_artifact(
            OUTPUT_DIR,
            f"{video_id}_transcript.json",
            user_id,
            video_id,
            "transcript",
        )
        if not t_data:
            raise FileNotFoundError(f"Transcript not found for video: {video_id}")
        transcript_segments = t_data.get("segments", [])

    if not transcript_segments:
        raise ValueError(f"No transcript segments available for video: {video_id}")

    # Step 1: Chunking
    chunks = chunk_transcript(
        segments=transcript_segments,
        video_id=video_id,
        target_words=110,
        overlap_words=25,
        max_duration_sec=75.0,
    )

    if not chunks:
        raise ValueError(f"Transcript generated zero chunks for video: {video_id}")

    # Step 2: Embedding Generation
    provider = get_default_embedding_provider()
    chunk_texts = [c["text"] for c in chunks]

    embeddings = None
    model_used = provider.model_name

    try:
        embeddings = provider.embed_texts(chunk_texts)
    except Exception as e:
        # Graceful fallback to LocalSemanticEmbeddingProvider
        print(f"Primary embedding provider ({model_used}) failed: {e}. Falling back to local vectorizer.")
        fallback = LocalSemanticEmbeddingProvider()
        embeddings = fallback.embed_texts(chunk_texts)
        model_used = fallback.model_name

    # Step 3: Combine into persistent vector store
    for chunk, emb in zip(chunks, embeddings):
        chunk["embedding"] = emb

    index_data = {
        "video_id": video_id,
        "embedding_model": model_used,
        "created_at": time.time(),
        "total_chunks": len(chunks),
        "chunks": chunks,
    }

    save_rag_index(video_id, index_data)
    return index_data


# =========================================================
# QUESTION RETRIEVAL & CONTEXT RANKING
# =========================================================

def retrieve_relevant_chunks(
    video_id: str,
    query: str,
    top_k: int = 4,
    min_score: float = 0.15,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Embeds the user query and retrieves the top-k most relevant chunks
    strictly from the selected video's persistent index.
    """
    clean_query = query.strip()
    if not clean_query:
        return []

    index_data = load_rag_index(video_id)
    if not index_data or not index_data.get("chunks"):
        # Attempt lazy indexing
        try:
            index_data = index_video_transcript(video_id, user_id=user_id)
        except Exception as e:
            print(f"Lazy RAG indexing failed for {video_id}: {e}")
            return []

    chunks = index_data.get("chunks", [])
    if not chunks:
        return []

    indexed_model = index_data.get("embedding_model", "")

    # Match the query embedding to the model used for chunks
    if "local" in indexed_model:
        provider = LocalSemanticEmbeddingProvider()
    else:
        provider = get_default_embedding_provider()

    try:
        query_vec = provider.embed_query(clean_query)
    except Exception as e:
        print(f"Embedding query with {provider.model_name} failed: {e}. Falling back to local.")
        provider = LocalSemanticEmbeddingProvider()
        query_vec = provider.embed_query(clean_query)

    if not query_vec:
        return []

    # Guard against vector dimension mismatch (e.g., index built with Gemini, now running local fallback)
    first_emb = next((c.get("embedding") for c in chunks if c.get("embedding")), None)
    if first_emb and len(query_vec) != len(first_emb):
        try:
            index_data = index_video_transcript(video_id, force=True, user_id=user_id)
            chunks = index_data.get("chunks", [])
            provider = LocalSemanticEmbeddingProvider()
            query_vec = provider.embed_query(clean_query)
        except Exception as reindex_err:
            print(f"RAG re-index on dimension mismatch failed for {video_id}: {reindex_err}")
            return []

    # Score each chunk
    scored_chunks = []
    for chunk in chunks:
        emb = chunk.get("embedding")
        if not emb:
            continue
        score = cosine_similarity(query_vec, emb)
        scored_chunks.append({
            "chunk_id": chunk["chunk_id"],
            "video_id": chunk["video_id"],
            "start_timestamp": chunk["start_timestamp"],
            "end_timestamp": chunk["end_timestamp"],
            "text": chunk["text"],
            "score": round(score, 4),
        })

    # Sort descending by similarity
    scored_chunks.sort(key=lambda x: x["score"], reverse=True)

    # Filter by threshold and take top_k
    filtered = [c for c in scored_chunks if c["score"] >= min_score][:top_k]

    # If no chunk met threshold, return top 1 with a low score flag so Gemini knows
    if not filtered and scored_chunks:
        filtered = [scored_chunks[0]]

    return filtered


def format_rag_context(retrieved_chunks: List[Dict[str, Any]]) -> str:
    """Formats retrieved chunks with timestamps into structured context."""
    if not retrieved_chunks:
        return "No relevant video passages were found for this question."

    passages = []
    for c in retrieved_chunks:
        start = c["start_timestamp"]
        end = c["end_timestamp"]
        text = c["text"]
        passages.append(f"[{start}s - {end}s]: {text}")

    return "\n\n".join(passages)
