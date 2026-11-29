import json
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = PROJECT_DIR / "outputs"
FRAMES_DIR = OUTPUT_DIR / "frames"
METADATA_FILE = DATA_DIR / "videos_metadata.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
_store_lock = threading.Lock()


def _read_store() -> Dict[str, Dict[str, Any]]:
    if not METADATA_FILE.exists():
        return {}
    try:
        with open(METADATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_store(data: Dict[str, Dict[str, Any]]) -> None:
    tmp_path = METADATA_FILE.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    tmp_path.replace(METADATA_FILE)


def register_video(
    video_id: str,
    user_id: str,
    filename: str,
    language: str = "en",
    summary: Optional[str] = None,
    summary_error: Optional[str] = None,
    status_value: str = "completed",
    duration: float = 0.0,
) -> Dict[str, Any]:
    """Create or update an ownership-bound video metadata record."""
    record = {
        "video_id": video_id,
        "user_id": user_id,
        "filename": filename,
        "title": filename,
        "name": filename,
        "language": language,
        "duration": round(float(duration or 0.0), 2),
        "upload_date": datetime.now(timezone.utc).isoformat(),
        "status": status_value,
        "summary": summary,
        "summary_generated": bool(summary and summary.strip()),
        "summary_error": summary_error,
    }
    with _store_lock:
        store = _read_store()
        store[video_id] = record
        _write_store(store)
    return record


def _infer_duration_from_transcript(video_id: str) -> float:
    transcript_file = OUTPUT_DIR / f"{video_id}_transcript.json"
    if transcript_file.exists():
        try:
            with open(transcript_file, "r", encoding="utf-8") as f:
                t_data = json.load(f)
                segs = t_data.get("segments", [])
                if segs:
                    return round(float(segs[-1].get("end", 0.0)), 2)
        except Exception:
            pass
    return 0.0


def list_user_videos(user_id: str) -> List[Dict[str, Any]]:
    """Return all video records owned by the authenticated user."""
    with _store_lock:
        store = _read_store()

    videos = []
    for record in store.values():
        if record.get("user_id") == user_id:
            item = dict(record)
            if "duration" not in item or item["duration"] is None:
                item["duration"] = _infer_duration_from_transcript(item["video_id"])
            videos.append(item)

    videos.sort(key=lambda v: v.get("upload_date", ""))
    return videos


def verify_video_ownership(video_id: str, user_id: str) -> Dict[str, Any]:
    """
    Verify that video_id exists and belongs to user_id.
    Raises 404 if the video does not exist, or 403 if owned by another user.
    """
    with _store_lock:
        store = _read_store()

    record = store.get(video_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Video not found.",
        )

    if record.get("user_id") != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You do not own this video.",
        )

    return record


def delete_user_video(video_id: str, user_id: str) -> Dict[str, str]:
    """
    Verify ownership and delete the video, its metadata, and all associated
    generated artifacts (transcript, quiz, highlights, RAG index, visual frames).
    """
    verify_video_ownership(video_id, user_id)

    with _store_lock:
        store = _read_store()
        store.pop(video_id, None)
        _write_store(store)

    # Remove uploaded media files
    for media_file in UPLOAD_DIR.glob(f"{video_id}.*"):
        try:
            media_file.unlink()
        except Exception:
            pass

    # Remove generated output JSON files
    for suffix in ("_transcript.json", "_quiz.json", "_highlights.json", "_rag.json", "_visual.json"):
        out_file = OUTPUT_DIR / f"{video_id}{suffix}"
        if out_file.exists():
            try:
                out_file.unlink()
            except Exception:
                pass

    # Remove extracted frames directory
    frames_dir = FRAMES_DIR / video_id
    if frames_dir.exists() and frames_dir.is_dir():
        try:
            shutil.rmtree(frames_dir)
        except Exception:
            pass

    return {"status": "deleted", "video_id": video_id}
