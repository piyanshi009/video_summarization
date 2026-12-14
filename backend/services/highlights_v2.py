import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Optional
from fastapi import HTTPException
from .summerizer import generate_content
from .firestore_store import (
    get_video_record,
    load_cached_json_artifact,
    save_cached_json_artifact,
    update_video_record,
)
from .media_storage import (
    download_file_from_cloud,
    upload_file_to_cloud,
)

# Project directories (same as main.py)
PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = PROJECT_DIR / "outputs"
HIGHLIGHTS_DIR = OUTPUT_DIR / "highlights"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HIGHLIGHTS_DIR.mkdir(parents=True, exist_ok=True)


def _resolve_ffmpeg_path() -> str:
    env_path = os.getenv("FFMPEG_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    which_path = shutil.which("ffmpeg")
    if which_path:
        return which_path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    return (
        r"C:\Users\DELL\Downloads\ffmpeg-9.0-essentials_build"
        r"\ffmpeg-9.0-essentials_build\bin\ffmpeg.exe"
    )


FFMPEG_PATH = _resolve_ffmpeg_path()

def _extract_json(raw: str) -> str:
    """Extract JSON from AI response, handling optional markdown fences."""
    raw = raw.strip()
    if not raw:
        raise ValueError("AI returned an empty response")
    # Find code fence optionally specifying json
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    # Otherwise assume raw is JSON
    return raw

def _load_transcript(video_id: str, user_id: Optional[str] = None) -> dict:
    data = load_cached_json_artifact(OUTPUT_DIR, f"{video_id}_transcript.json", user_id, video_id, "transcript")
    if not data:
        raise HTTPException(status_code=404, detail="Transcript not found for video_id")
    return data

def _save_highlights(video_id: str, highlights: list, version: str = "v2", user_id: Optional[str] = None) -> dict:
    data = {"video_id": video_id, "highlights": highlights, "algorithm_version": version}
    save_cached_json_artifact(OUTPUT_DIR, f"{video_id}_highlights.json", user_id, video_id, "highlights", data)
    if user_id:
        try:
            update_video_record(user_id, video_id, {"highlights_count": len(highlights)})
        except Exception:
            pass
    return data

def _load_highlights(video_id: str, user_id: Optional[str] = None) -> dict | None:
    return load_cached_json_artifact(OUTPUT_DIR, f"{video_id}_highlights.json", user_id, video_id, "highlights")

def _format_transcript_text(segments: list) -> str:
    """Create a single string from transcript segments for the AI prompt."""
    return "\n".join(f"[{seg['start']}s - {seg['end']}s] {seg['text']}" for seg in segments)

def _extract_excerpt(transcript_segments: list, start: float, end: float) -> str:
    """Return the concatenated transcript text that falls within the given time range."""
    excerpt_parts = []
    for seg in transcript_segments:
        seg_start = float(seg.get("start", 0))
        seg_end = float(seg.get("end", 0))
        if seg_end < start:
            continue
        if seg_start > end:
            break
        # Overlap with requested range
        overlap_text = seg.get("text", "")
        excerpt_parts.append(overlap_text)
    return " ".join(excerpt_parts).strip()

def _compute_importance_score(highlight: dict) -> tuple[int, str, str]:
    """Simple heuristic to score importance.
    Returns (score, level, reason)."""
    # Base score 0
    score = 0
    reasons = []
    title = highlight.get("title", "").lower()
    desc = highlight.get("description", "").lower()
    # Keywords indicating high importance
    high_keywords = ["important", "key", "critical", "must", "note", "remember", "significant"]
    medium_keywords = ["example", "demo", "illustrate", "show"]
    # Concept importance (25%)
    if any(k in title for k in high_keywords) or any(k in desc for k in high_keywords):
        score += 25
        reasons.append("contains high‑importance keywords")
    # Learning value (25%) – longer descriptions tend to be richer
    if len(desc.split()) > 20:
        score += 15
        reasons.append("detailed explanation")
    elif len(desc.split()) > 10:
        score += 8
        reasons.append("moderate explanation")
    # Information density (20%) – short but packed
    if highlight.get("duration", 0) <= 30 and len(desc.split()) > 15:
        score += 10
        reasons.append("dense short segment")
    # Uniqueness (15%) – we will handle later; placeholder 0 here
    # Standalone clarity (10%) – presence of a clear title
    if len(title) > 3:
        score += 5
        reasons.append("clear title")
    # Example / practical value (5%)
    if any(k in title for k in medium_keywords) or any(k in desc for k in medium_keywords):
        score += 5
        reasons.append("contains practical example")
    # Clamp to 100
    score = min(score, 100)
    # Determine level
    if score >= 75:
        level = "high"
    elif score >= 45:
        level = "medium"
    else:
        level = "low"
    reason = ", ".join(reasons) if reasons else "no specific cues"
    return score, level, reason

def _remove_redundant(highlights: list) -> list:
    """Remove highlights that overlap heavily (within 5 seconds) and keep the higher‑scored one."""
    # Sort by start_time
    sorted_h = sorted(highlights, key=lambda h: h["start_time"])
    result = []
    for h in sorted_h:
        overlap = False
        for kept in result:
            if abs(h["start_time"] - kept["start_time"]) <= 5 and h["category"] == kept["category"]:
                # Choose the one with higher importance_score
                if h["importance_score"] > kept["importance_score"]:
                    result.remove(kept)
                    result.append(h)
                overlap = True
                break
        if not overlap:
            result.append(h)
    return result

def _select_adaptive(highlights: list, video_duration: float) -> list:
    """Select a subset of highlights based on video length guidelines."""
    if video_duration < 180:  # <3 min
        max_h = 3
    elif video_duration < 600:  # <10 min
        max_h = 5
    elif video_duration < 1800:  # <30 min
        max_h = 8
    else:
        max_h = max(8, int(video_duration / 300))  # roughly 1 per 5 minutes
    # Keep chronological order after ranking
    sorted_by_score = sorted(highlights, key=lambda h: h["importance_score"], reverse=True)
    selected = sorted_by_score[:max_h]
    # Finally sort chronologically for playback experience
    selected.sort(key=lambda h: h["start_time"])
    return selected

def generate_highlights(video_id: str, force: bool = False, user_id: Optional[str] = None) -> dict:
    """Generate intelligent highlights.
    If highlights already exist and force=False, return cached data.
    """
    if not force:
        existing = _load_highlights(video_id, user_id=user_id)
        if existing:
            return existing
    transcript = _load_transcript(video_id, user_id=user_id)
    segments = transcript.get("segments", [])
    if not segments:
        raise HTTPException(status_code=400, detail="Transcript is empty")
    transcript_text = _format_transcript_text(segments)
    # Build AI prompt – ask for richer fields
    prompt = (
        "You are an AI that extracts valuable video highlights from a transcript. "
        "Return a JSON array named `highlights`. Each highlight must contain the fields: "
        "`title` (short, meaningful), `description` (brief explanation), "
        "`category` (Key Concept, Important Explanation, Example, Key Insight, Conclusion), "
        "`start_time` (numeric seconds), `end_time` (numeric seconds). "
        "Do NOT add extra fields. Use only timestamps that exist in the transcript. "
        "If a segment spans multiple transcript entries, you may merge them but keep exact timestamps. "
        "Provide ONLY valid JSON (no markdown).\n\n"
        f"Transcript:\n{transcript_text}\n\n"
        "Provide the JSON now."
    )
    try:
        raw_response = generate_content(prompt)
        json_str = _extract_json(raw_response)
        data = json.loads(json_str)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI highlights processing failed: {e}")
    # Accept either dict with key 'highlights' or raw list
    highlights_raw = data.get("highlights") if isinstance(data, dict) else data
    if not isinstance(highlights_raw, list):
        raise HTTPException(status_code=500, detail="AI did not return a highlights list")
    # Enrich, validate and score each highlight
    enriched = []
    for raw in highlights_raw:
        try:
            required = ["title", "description", "category", "start_time", "end_time"]
            if any(k not in raw for k in required):
                raise ValueError("missing required key")
            start = float(raw["start_time"])
            end = float(raw["end_time"])
            if start >= end:
                raise ValueError("start_time must be < end_time")
            duration = round(end - start, 2)
            excerpt = _extract_excerpt(segments, start, end)
            # Compute importance
            imp_score, level, reason = _compute_importance_score({
                "title": raw["title"],
                "description": raw["description"],
                "duration": duration,
                "category": raw["category"]
            })
            enriched.append({
                "id": str(uuid.uuid4()),
                "title": raw["title"],
                "description": raw["description"],
                "category": raw["category"],
                "start_time": start,
                "end_time": end,
                "duration": duration,
                "transcript_excerpt": excerpt,
                "importance_score": imp_score,
                "importance": level,
                "importance_reason": reason,
            })
        except Exception:
            # Skip malformed entries
            continue
    if not enriched:
        raise HTTPException(status_code=500, detail="No valid highlights produced")
    # Remove redundancy
    non_redundant = _remove_redundant(enriched)
    # Determine video duration from transcript (last segment end)
    video_duration = max(float(seg.get("end", 0)) for seg in segments)
    # Adaptive selection
    final_highlights = _select_adaptive(non_redundant, video_duration)
    return _save_highlights(video_id, final_highlights, user_id=user_id)


def _find_source_video(video_id: str) -> Optional[Path]:
    """Locate the original uploaded video file (excluding temporary .wav)."""
    for candidate in UPLOAD_DIR.glob(f"{video_id}.*"):
        if candidate.is_file() and candidate.suffix.lower() != ".wav":
            return candidate
    return None


def _ensure_source_video(video_id: str, user_id: Optional[str] = None) -> Optional[Path]:
    """Locate source video locally, or download from shared cloud storage if available."""
    local_src = _find_source_video(video_id)
    if local_src and local_src.exists():
        return local_src

    if user_id:
        record = get_video_record(user_id=user_id, video_id=video_id) or {}
        cloud_key = record.get("media_storage_path")
        candidates = [cloud_key] if cloud_key else [
            f"users/{user_id}/videos/{video_id}/source{ext}"
            for ext in (".mp4", ".mov", ".mkv", ".webm")
        ]
        for key in candidates:
            if not key:
                continue
            ext = Path(key).suffix or ".mp4"
            target_path = UPLOAD_DIR / f"{video_id}{ext}"
            if download_file_from_cloud(key, target_path):
                return target_path

    return None


def extract_highlight_clip(
    video_id: str,
    highlight_id: str,
    start_time: float,
    end_time: float,
    user_id: Optional[str] = None,
) -> Path:
    """
    Extract a browser-playable MP4 clip for a highlight using FFmpeg and cache it
    under outputs/highlights/{video_id}/{highlight_id}.mp4 (and sync with cloud storage).
    """
    clip_dir = HIGHLIGHTS_DIR / video_id
    clip_dir.mkdir(parents=True, exist_ok=True)
    clip_path = clip_dir / f"{highlight_id}.mp4"
    cloud_clip_key = f"users/{user_id}/videos/{video_id}/highlights/{highlight_id}.mp4" if user_id else None

    if clip_path.exists() and clip_path.stat().st_size > 0:
        return clip_path

    # Try fetching pre-extracted clip from cloud object storage first
    if cloud_clip_key and download_file_from_cloud(cloud_clip_key, clip_path):
        if clip_path.exists() and clip_path.stat().st_size > 0:
            return clip_path

    source_video = _ensure_source_video(video_id, user_id=user_id)
    if not source_video or not source_video.exists():
        raise HTTPException(
            status_code=404,
            detail="Original video file is not available in local or cloud storage to extract this highlight clip.",
        )

    start_sec = max(0.0, float(start_time))
    duration_sec = max(0.5, float(end_time) - start_sec)

    # Re-encode to H.264/AAC with +faststart for reliable HTML5 <video> playback & seeking
    cmd = [
        str(FFMPEG_PATH),
        "-y",
        "-ss",
        f"{start_sec:.2f}",
        "-i",
        str(source_video),
        "-t",
        f"{duration_sec:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "26",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(clip_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if result.returncode != 0 or not clip_path.exists() or clip_path.stat().st_size == 0:
        # Fallback to stream copy if libx264/aac is unavailable
        fallback_cmd = [
            str(FFMPEG_PATH),
            "-y",
            "-ss",
            f"{start_sec:.2f}",
            "-i",
            str(source_video),
            "-t",
            f"{duration_sec:.2f}",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(clip_path),
        ]
        fb_res = subprocess.run(fallback_cmd, capture_output=True, text=True, timeout=180)
        if fb_res.returncode != 0 or not clip_path.exists() or clip_path.stat().st_size == 0:
            raise HTTPException(
                status_code=500,
                detail=f"FFmpeg highlight clip extraction failed: {result.stderr[-300:] or fb_res.stderr[-300:]}",
            )

    if cloud_clip_key:
        upload_file_to_cloud(clip_path, cloud_clip_key, content_type="video/mp4")

    return clip_path
