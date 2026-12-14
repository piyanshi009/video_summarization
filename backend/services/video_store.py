import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from .firestore_store import (
    delete_video_record,
    get_video_record,
    list_videos_for_user,
    load_artifact,
    save_video_record,
    update_video_record,
)
from .media_storage import delete_prefix_from_cloud

PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = PROJECT_DIR / "outputs"
FRAMES_DIR = OUTPUT_DIR / "frames"
LEGACY_METADATA_FILE = DATA_DIR / "videos_metadata.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)


def register_video(
    video_id: str,
    user_id: str,
    filename: str,
    language: str = "en",
    summary: Optional[str] = None,
    summary_error: Optional[str] = None,
    status_value: str = "completed",
    duration: float = 0.0,
    transcript_status: str = "completed",
    study_tasks_completed: Optional[Dict[str, bool]] = None,
    highlights_count: int = 0,
    processing_stage: Optional[str] = None,
    progress: Optional[int] = None,
    error_message: Optional[str] = None,
    processing_duration: Optional[float] = None,
) -> Dict[str, Any]:
    """Create or update an ownership-bound video metadata record in Firestore."""
    now_iso = datetime.now(timezone.utc).isoformat()
    record = {
        "video_id": video_id,
        "user_id": user_id,
        "filename": filename,
        "title": filename,
        "name": filename,
        "language": language,
        "duration": round(float(duration or 0.0), 2),
        "upload_date": now_iso,
        "created_at": now_iso,
        "updated_at": now_iso,
        "status": status_value,
        "processing_stage": processing_stage or ("Completed" if status_value == "completed" else status_value),
        "progress": progress if progress is not None else (100 if status_value == "completed" else 0),
        "error_message": error_message,
        "processing_duration": processing_duration,
        "transcript_status": transcript_status,
        "summary": summary,
        "summary_generated": bool(summary and summary.strip()),
        "summary_error": summary_error,
        "study_tasks_completed": study_tasks_completed or {},
        "highlights_count": highlights_count,
    }
    return save_video_record(user_id=user_id, video_id=video_id, record=record)


def _infer_duration_from_transcript(video_id: str, user_id: Optional[str] = None) -> float:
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

    if user_id:
        t_data = load_artifact(user_id, video_id, "transcript")
        if isinstance(t_data, dict):
            segs = t_data.get("segments", [])
            if segs:
                return round(float(segs[-1].get("end", 0.0)), 2)
    return 0.0


def list_user_videos(user_id: str) -> List[Dict[str, Any]]:
    """Return all video records owned by the authenticated user from Firestore."""
    videos = list_videos_for_user(user_id)
    for item in videos:
        item.setdefault("title", item.get("filename", ""))
        item.setdefault("name", item.get("filename", ""))
        item.setdefault("transcript_status", "completed")
        item.setdefault("study_tasks_completed", {})
        if "duration" not in item or item["duration"] is None:
            item["duration"] = _infer_duration_from_transcript(item["video_id"], user_id=user_id)
    return videos


def verify_video_ownership(video_id: str, user_id: str) -> Dict[str, Any]:
    """
    Verify that video_id exists under users/{user_id}/videos/{video_id} in Firestore.
    Raises 404 if not found under the authenticated user's collection, or 403 on mismatch.
    """
    record = get_video_record(user_id=user_id, video_id=video_id)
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


def update_video_metadata(user_id: str, video_id: str, updates: Dict[str, Any]) -> None:
    """Update metadata fields on a user's Firestore video document."""
    update_video_record(user_id=user_id, video_id=video_id, updates=updates)


def _remove_from_legacy_json(video_id: str) -> None:
    """Best-effort cleanup of legacy local JSON file if present on disk."""
    if not LEGACY_METADATA_FILE.exists():
        return
    try:
        with open(LEGACY_METADATA_FILE, "r", encoding="utf-8") as f:
            store = json.load(f)
        if isinstance(store, dict) and video_id in store:
            store.pop(video_id, None)
            tmp_path = LEGACY_METADATA_FILE.with_suffix(".tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(store, f, indent=2, ensure_ascii=False)
            tmp_path.replace(LEGACY_METADATA_FILE)
    except Exception:
        pass


def delete_user_video(video_id: str, user_id: str) -> Dict[str, str]:
    """
    Verify ownership in Firestore and delete the video, its Firestore metadata & artifacts,
    and all associated local media/output files.
    """
    verify_video_ownership(video_id, user_id)

    # 1. Remove Firestore subcollection artifacts and video metadata document
    delete_video_record(user_id=user_id, video_id=video_id)

    # 1b. Remove cloud media objects (source video, highlight clips, frames)
    delete_prefix_from_cloud(f"users/{user_id}/videos/{video_id}/")

    # 2. Remove local uploaded media files (if present on this host)
    for media_file in UPLOAD_DIR.glob(f"{video_id}.*"):
        try:
            media_file.unlink()
        except Exception:
            pass

    # 3. Remove local generated output JSON files
    for suffix in ("_transcript.json", "_quiz.json", "_highlights.json", "_rag.json", "_visual.json"):
        out_file = OUTPUT_DIR / f"{video_id}{suffix}"
        if out_file.exists():
            try:
                out_file.unlink()
            except Exception:
                pass

    # 4. Remove extracted frames and highlight clips directories
    for subdir in (FRAMES_DIR / video_id, OUTPUT_DIR / "highlights" / video_id):
        if subdir.exists() and subdir.is_dir():
            try:
                shutil.rmtree(subdir)
            except Exception:
                pass

    # 5. Clean legacy JSON cache if present
    _remove_from_legacy_json(video_id)

    return {"status": "deleted", "video_id": video_id}
