import re

def _extract_json(raw: str) -> str:
    """Extract a JSON object from a possibly Markdown‑wrapped Gemini response.
    Handles cases like:
        ```json
        {"highlights": [...]} 
        ```
        or plain JSON without fences.
    Returns the JSON string or raises ValueError if none found.
    """
    raw = raw.strip()
    if not raw:
        raise ValueError("Gemini returned an empty response")
    # Try to find a code fence first
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    # If no fences, assume the whole string is JSON
    return raw

import json
import uuid
from pathlib import Path
from fastapi import HTTPException
from .summerizer import generate_content

# Directory where transcript and highlights are stored (same as OUTPUT_DIR in main.py)
PROJECT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def _load_transcript(video_id: str) -> dict:
    transcript_path = OUTPUT_DIR / f"{video_id}_transcript.json"
    if not transcript_path.exists():
        raise HTTPException(status_code=404, detail="Transcript not found for video_id")
    with transcript_path.open() as f:
        return json.load(f)

def _save_highlights(video_id: str, highlights: list) -> dict:
    highlights_path = OUTPUT_DIR / f"{video_id}_highlights.json"
    data = {
        "video_id": video_id,
        "highlights": highlights,
    }
    with highlights_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data

def _load_highlights(video_id: str) -> dict | None:
    highlights_path = OUTPUT_DIR / f"{video_id}_highlights.json"
    if highlights_path.exists():
        with highlights_path.open() as f:
            return json.load(f)
    return None

def _format_transcript_text(segments: list) -> str:
    """Create a single string from transcript segments for Gemini prompt."""
    return "\n".join(
        f"[{seg['start']}s - {seg['end']}s] {seg['text']}" for seg in segments
    )

def generate_highlights(video_id: str, force: bool = False) -> dict:
    """Main entry point used by the API.
    If highlights already exist and force is False, returns existing data.
    """
    if not force:
        existing = _load_highlights(video_id)
        if existing:
            return existing
    transcript = _load_transcript(video_id)
    segments = transcript.get("segments", [])
    if not segments:
        raise HTTPException(status_code=400, detail="Transcript is empty")
    transcript_text = _format_transcript_text(segments)
    # Prompt that asks Gemini to return JSON of highlights with required fields.
    prompt = (
        "You are an AI that extracts valuable video highlights from a transcript. "
        "Return a JSON object with a key `highlights` that maps to an array of highlight objects. "
        "Each highlight must contain the following fields: "
        "`title` (short, meaningful), `description` (brief explanation), "
        "`category` (one of: Key Concept, Important Explanation, Example, Key Insight, Conclusion), "
        "`start_time` (numeric seconds), `end_time` (numeric seconds). "
        "Do NOT include any additional fields, markdown, or text. "
        "Only use timestamps that exist in the transcript; do not fabricate. "
        "If a segment spans multiple transcript entries, you may merge them, but the start and end must match exact values from the transcript. "
        "Return ONLY valid JSON (no markdown or extra text).\n\n"
        f"Transcript:\n{transcript_text}\n\n"
        "Provide the JSON now."
    )
    prompt = (
        "You are an AI that extracts valuable video highlights from a transcript. "
        "Return a JSON array named `highlights` where each element has the following keys: "
        "`id` (a unique string), `title` (short, meaningful), `description` (brief explanation), "
        "`category` (one of: Key Concept, Important Explanation, Example, Key Insight, Conclusion), "
        "`start_time` (numeric seconds), `end_time` (numeric seconds), `duration` (seconds), "
        "`transcript_excerpt` (the exact transcript text for the segment), and `importance` (high, medium, low). "
        "Only use timestamps that exist in the transcript; do not fabricate. "
        "If a segment spans multiple transcript entries, you may merge them, but the start and end must match exact values from the transcript. "
        "Return ONLY valid JSON (no markdown or extra text).\n\n"
        f"Transcript:\n{transcript_text}\n\n"
        "Provide the JSON now."
    )
    try:
        raw_response = generate_content(prompt)
        # Extract possible JSON from Gemini response (may be wrapped in markdown fences)
        try:
            json_str = _extract_json(raw_response)
        except ValueError as ve:
            raise HTTPException(status_code=500, detail=f"Gemini returned empty response: {ve}")
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as jde:
            raise HTTPException(status_code=500, detail=f"Failed to parse Gemini JSON: {jde.msg}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to parse Gemini highlights: {e}")
    # The response may be a dict with 'highlights' key or directly a list.
    highlights = data.get("highlights") if isinstance(data, dict) else data
    if not isinstance(highlights, list):
        raise HTTPException(status_code=500, detail="Gemini did not return a highlights list")
    # Validate each highlight.
    validated = []
    for h in highlights:
        try:
            # Ensure required keys exist.
            required = ["title", "description", "category", "start_time", "end_time"]
            for key in required:
                if key not in h:
                    raise ValueError(f"Missing key {key}")
            start = float(h["start_time"])
            end = float(h["end_time"])
            if start >= end:
                raise ValueError("start_time must be less than end_time")
            # Clamp to video duration if known (optional, we skip if not provided).
            # Compute duration.
            h["duration"] = round(end - start, 2)
            h["id"] = str(uuid.uuid4())
            validated.append(h)
        except Exception as ve:
            # Skip malformed highlight but continue processing others.
            continue
    if not validated:
        raise HTTPException(status_code=500, detail="No valid highlights produced")
    return _save_highlights(video_id, validated)
