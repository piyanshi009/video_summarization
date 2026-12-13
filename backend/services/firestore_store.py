import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import firebase_admin
from fastapi import HTTPException, status
from firebase_admin import firestore

from .auth_service import _init_firebase_admin

_firestore_client = None
_client_lock = threading.Lock()

# Leave comfortable headroom below Firestore's 1 MiB (1,048,576 byte) doc limit
MAX_FIRESTORE_DOC_BYTES = 900_000


def get_firestore_client():
    """Return a singleton Cloud Firestore client reusing the existing Firebase Admin app."""
    global _firestore_client

    _init_firebase_admin()
    if not firebase_admin._apps:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Firebase Admin SDK is not configured. Firestore is unavailable.",
        )

    if _firestore_client is None:
        with _client_lock:
            if _firestore_client is None:
                _firestore_client = firestore.client()

    return _firestore_client


def _video_doc_ref(user_id: str, video_id: str):
    db = get_firestore_client()
    return db.collection("users").document(user_id).collection("videos").document(video_id)


def _artifact_doc_ref(user_id: str, video_id: str, artifact_name: str):
    return _video_doc_ref(user_id, video_id).collection("artifacts").document(artifact_name)


def save_video_record(user_id: str, video_id: str, record: Dict[str, Any]) -> Dict[str, Any]:
    """Create or overwrite a video metadata document under users/{userId}/videos/{videoId}."""
    payload = dict(record)
    payload["user_id"] = user_id
    payload["video_id"] = video_id
    payload.setdefault("updated_at", datetime.now(timezone.utc).isoformat())
    _video_doc_ref(user_id, video_id).set(payload, merge=True)
    return payload


def update_video_record(user_id: str, video_id: str, updates: Dict[str, Any]) -> None:
    """Update specific fields on an existing video metadata document."""
    payload = dict(updates)
    payload["updated_at"] = datetime.now(timezone.utc).isoformat()
    _video_doc_ref(user_id, video_id).set(payload, merge=True)


def get_video_record(user_id: str, video_id: str) -> Optional[Dict[str, Any]]:
    """Fetch a single video metadata document scoped to user_id."""
    snap = _video_doc_ref(user_id, video_id).get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    data.setdefault("video_id", video_id)
    data.setdefault("user_id", user_id)
    return data


def list_videos_for_user(user_id: str) -> List[Dict[str, Any]]:
    """List all video metadata documents under users/{userId}/videos ordered by upload_date."""
    db = get_firestore_client()
    docs = db.collection("users").document(user_id).collection("videos").stream()
    videos: List[Dict[str, Any]] = []
    for doc in docs:
        data = doc.to_dict() or {}
        data.setdefault("video_id", doc.id)
        data.setdefault("user_id", user_id)
        videos.append(data)

    videos.sort(key=lambda v: v.get("upload_date", ""))
    return videos


def save_artifact(user_id: str, video_id: str, artifact_name: str, data: Dict[str, Any]) -> bool:
    """
    Persist non-binary JSON/text artifact (transcript, highlights, quiz, study, visual)
    under users/{userId}/videos/{videoId}/artifacts/{artifactName}.
    Returns False (and skips) if payload exceeds Firestore's safe size threshold.
    """
    try:
        serialized = json.dumps(data, ensure_ascii=False)
        if len(serialized.encode("utf-8")) > MAX_FIRESTORE_DOC_BYTES:
            print(
                f"[Firestore Warning] Artifact '{artifact_name}' for {video_id} exceeds safe document size "
                f"({len(serialized)} bytes); skipping Firestore write."
            )
            return False

        payload = dict(data)
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
        _artifact_doc_ref(user_id, video_id, artifact_name).set(payload)
        return True
    except Exception as exc:
        print(f"[Firestore Warning] Failed to save artifact '{artifact_name}' for {video_id}: {exc}")
        return False


def load_artifact(user_id: str, video_id: str, artifact_name: str) -> Optional[Dict[str, Any]]:
    """Load an artifact document from users/{userId}/videos/{videoId}/artifacts/{artifactName}."""
    try:
        snap = _artifact_doc_ref(user_id, video_id, artifact_name).get()
        if not snap.exists:
            return None
        return snap.to_dict()
    except Exception as exc:
        print(f"[Firestore Warning] Failed to load artifact '{artifact_name}' for {video_id}: {exc}")
        return None


def merge_artifact(user_id: str, video_id: str, artifact_name: str, fields: Dict[str, Any]) -> bool:
    """Merge fields into an artifact document (e.g. saving individual study tasks)."""
    try:
        payload = dict(fields)
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
        _artifact_doc_ref(user_id, video_id, artifact_name).set(payload, merge=True)
        return True
    except Exception as exc:
        print(f"[Firestore Warning] Failed to merge artifact '{artifact_name}' for {video_id}: {exc}")
        return False


def load_cached_json_artifact(
    output_dir: Path,
    filename: str,
    user_id: Optional[str],
    video_id: str,
    artifact_name: str,
) -> Optional[Dict[str, Any]]:
    """
    Load a JSON artifact from local disk cache first; if absent (e.g. after Render restart
    or cross-environment access), fetch from Firestore and populate the local cache.
    """
    local_path = output_dir / filename
    if local_path.exists():
        try:
            with open(local_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass

    if user_id:
        remote = load_artifact(user_id, video_id, artifact_name)
        if isinstance(remote, dict):
            try:
                output_dir.mkdir(parents=True, exist_ok=True)
                with open(local_path, "w", encoding="utf-8") as f:
                    json.dump(remote, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
            return remote

    return None


def save_cached_json_artifact(
    output_dir: Path,
    filename: str,
    user_id: Optional[str],
    video_id: str,
    artifact_name: str,
    data: Dict[str, Any],
) -> None:
    """Persist a JSON artifact both to local disk cache and to Firestore."""
    output_dir.mkdir(parents=True, exist_ok=True)
    local_path = output_dir / filename
    with open(local_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    if user_id:
        save_artifact(user_id, video_id, artifact_name, data)


def mark_study_task_completed(user_id: str, video_id: str, task: str) -> None:
    """Record a completed study task (notes, flashcards, quiz, revision) on the video metadata doc."""
    try:
        update_video_record(
            user_id,
            video_id,
            {
                "study_tasks_completed": {task: True},
            },
        )
    except Exception as exc:
        print(f"[Firestore Warning] Failed to update study_tasks_completed for {video_id}: {exc}")


def delete_video_record(user_id: str, video_id: str) -> None:
    """Delete all artifact subcollection documents and the video document for user_id/video_id."""
    video_ref = _video_doc_ref(user_id, video_id)
    for artifact_doc in video_ref.collection("artifacts").stream():
        artifact_doc.reference.delete()
    video_ref.delete()
