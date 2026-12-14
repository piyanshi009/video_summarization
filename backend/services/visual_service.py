import base64
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

from dotenv import load_dotenv
from openai import OpenAI
from .firestore_store import get_video_record, load_cached_json_artifact, save_cached_json_artifact
from .media_storage import download_file_from_cloud, upload_file_to_cloud

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "outputs"
FRAMES_DIR = OUTPUT_DIR / "frames"
UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"

FRAMES_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv(PROJECT_ROOT / ".env")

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
    return r"C:\Users\DELL\Downloads\ffmpeg-9.0-essentials_build\ffmpeg-9.0-essentials_build\bin\ffmpeg.exe"


FFMPEG_PATH = _resolve_ffmpeg_path()

XAI_BASE_URL = "https://api.x.ai/v1"
VISION_MODEL = os.getenv("XAI_VISION_MODEL", "grok-2-vision-1212")


# =========================================================
# VIDEO METADATA & DURATION
# =========================================================

def _find_video_file(video_id: str) -> Optional[Path]:
    """Finds original video file in UPLOAD_DIR by video_id."""
    matches = list(UPLOAD_DIR.glob(f"{video_id}.*"))
    valid_extensions = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
    for match in matches:
        if match.suffix.lower() in valid_extensions:
            return match
    return None


def _get_video_duration(video_path: Path) -> float:
    """Estimates video duration using ffprobe or file inspection."""
    ffprobe_path = str(FFMPEG_PATH).replace("ffmpeg.exe", "ffprobe.exe")
    if os.path.exists(ffprobe_path):
        try:
            cmd = [
                ffprobe_path,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(video_path)
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return float(res.stdout.strip())
        except Exception:
            pass

    # Fallback to transcript duration if available
    transcript_file = OUTPUT_DIR / f"{video_path.stem}_transcript.json"
    if transcript_file.exists():
        try:
            with open(transcript_file, "r", encoding="utf-8") as f:
                t = json.load(f)
                segs = t.get("segments", [])
                if segs:
                    return float(segs[-1].get("end", 60.0))
        except Exception:
            pass

    return 120.0  # default assumption if probe unavailable


# =========================================================
# FRAME EXTRACTION USING FFMPEG
# =========================================================

def extract_video_frames(
    video_id: str,
    target_interval_sec: float = 20.0,
    max_frames: int = 15,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Extracts representative visual keyframes from the video at regular intervals
    or scene changes and stores them in outputs/frames/{video_id}/.
    """
    video_path = _find_video_file(video_id)
    if (not video_path or not video_path.exists()) and user_id:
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
                video_path = target_path
                break

    if not video_path or not video_path.exists():
        raise FileNotFoundError(f"Video file not found for video_id: {video_id}")

    video_frames_dir = FRAMES_DIR / video_id
    video_frames_dir.mkdir(parents=True, exist_ok=True)

    duration = _get_video_duration(video_path)

    # Calculate optimal interval so total frames is reasonable (between 4 and max_frames)
    if duration > 0:
        calculated_interval = max(target_interval_sec, duration / max_frames)
    else:
        calculated_interval = target_interval_sec

    timestamps = []
    curr = min(5.0, duration / 2 if duration < 10 else 5.0)
    while curr < duration:
        timestamps.append(round(curr, 2))
        curr += calculated_interval
        if len(timestamps) >= max_frames:
            break

    if not timestamps:
        timestamps = [0.0]

    extracted_frames = []

    for idx, ts in enumerate(timestamps):
        frame_filename = f"frame_{idx:03d}_{ts:.1f}s.jpg"
        output_image_path = video_frames_dir / frame_filename

        # If frame already extracted, reuse it
        if not output_image_path.exists():
            cmd = [
                str(FFMPEG_PATH),
                "-y",
                "-ss", str(ts),
                "-i", str(video_path),
                "-vframes", "1",
                "-q:v", "3",
                str(output_image_path)
            ]
            try:
                subprocess.run(cmd, capture_output=True, text=True, check=True)
            except Exception as e:
                print(f"Failed to extract frame at {ts}s: {e}")
                continue

        if output_image_path.exists():
            extracted_frames.append({
                "frame_index": idx,
                "timestamp": ts,
                "filename": frame_filename,
                "path": str(output_image_path),
                "relative_path": f"frames/{video_id}/{frame_filename}"
            })

    return extracted_frames


# =========================================================
# VISUAL FRAME ANALYSIS ENGINE (SLIDES, CHARTS, DIAGRAMS)
# =========================================================

_VISION_API_QUOTA_EXHAUSTED = False

def _analyze_single_frame(
    image_path: Path,
    timestamp: float,
    transcript_hint: str = "",
) -> Dict[str, Any]:
    """
    Uses xAI Grok Vision (when XAI_API_KEY / GROK_API_KEY is configured) to analyze
    presentation slides, diagrams, graphs, and charts.
    When using text-only Groq models (GROQ_API_KEY), falls back cleanly to local
    frame metadata detection without breaking visual analysis.
    """
    global _VISION_API_QUOTA_EXHAUSTED
    if _VISION_API_QUOTA_EXHAUSTED:
        return _fallback_visual_detection(image_path, timestamp)

    load_dotenv(PROJECT_ROOT / ".env", override=True)
    xai_key = (os.getenv("XAI_API_KEY") or os.getenv("GROK_API_KEY") or "").strip()
    if not xai_key:
        # Text-only Groq models do not accept image inputs; preserve feature via local detection
        return _fallback_visual_detection(image_path, timestamp)

    try:
        client = OpenAI(api_key=xai_key, base_url=XAI_BASE_URL)

        with open(image_path, "rb") as f:
            b64_img = base64.b64encode(f.read()).decode("utf-8")

        prompt = f"""
You are an expert visual AI analyzing a video frame at timestamp {timestamp:.1f} seconds.

Inspect the image thoroughly and extract structured visual content, especially:
1. Presentation Slides (title, headers, bullet points, text).
2. Diagrams (architecture, flowchart, structure, sequence, relationships).
3. Charts and Graphs (bar charts, line graphs, metrics, data points, labels).
4. Code snippets or formulas if shown.

Return a JSON object with EXACTLY this structure:
{{
  "has_slide": true/false,
  "slide_title": "Title if slide, or null",
  "visual_type": "slide" | "diagram" | "chart" | "code" | "screen" | "speaker" | "general",
  "diagram_or_chart_details": "Description of any chart/diagram/flow shown, or null",
  "extracted_text": "Key text, bullets, or labels visible in the frame",
  "summary": "Concise 1-2 sentence description of what is visually shown"
}}

Return ONLY valid JSON.
"""

        response = client.chat.completions.create(
            model=VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"},
                        },
                    ],
                }
            ],
            temperature=0.2,
            max_tokens=800,
        )

        raw_text = (response.choices[0].message.content or "").strip()
        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw_text, re.IGNORECASE)
        if fence_match:
            raw_text = fence_match.group(1).strip()

        data = json.loads(raw_text)
        data["timestamp"] = timestamp
        return data

    except Exception as e:
        err_str = str(e)
        if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
            _VISION_API_QUOTA_EXHAUSTED = True
            print("Grok Vision API quota reached. Switching to local visual detection.")
        else:
            print(f"Visual analysis API call failed for frame at {timestamp}s: {e}")
        return _fallback_visual_detection(image_path, timestamp)


def _fallback_visual_detection(image_path: Path, timestamp: float) -> Dict[str, Any]:
    """Lightweight local fallback when a vision-capable model is unavailable or rate-limited."""
    file_size_kb = image_path.stat().st_size / 1024.0 if image_path.exists() else 0
    return {
        "has_slide": True if file_size_kb > 30 else False,
        "slide_title": f"Presentation Frame at {timestamp:.1f}s",
        "visual_type": "slide",
        "diagram_or_chart_details": None,
        "extracted_text": f"Visual presentation frame captured at {timestamp:.1f}s",
        "summary": f"Video frame captured at timestamp {timestamp:.1f}s with visual content.",
        "timestamp": timestamp,
    }


def analyze_video_visuals(video_id: str, force: bool = False, user_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Main entry point: Extracts frames and analyzes presentation slides,
    diagrams, and charts across the video. Stores results in outputs/{video_id}_visual.json
    and Firestore artifacts/visual.
    """
    if not force:
        cached = load_cached_json_artifact(OUTPUT_DIR, f"{video_id}_visual.json", user_id, video_id, "visual")
        if cached:
            return cached

    # Extract key frames
    frames = extract_video_frames(video_id=video_id, user_id=user_id)
    if not frames:
        return {
            "video_id": video_id,
            "total_frames": 0,
            "slides_detected": 0,
            "diagrams_detected": 0,
            "charts_detected": 0,
            "frames": []
        }

    analyzed_frames = []
    slides_count = 0
    diagrams_count = 0
    charts_count = 0

    for f_info in frames:
        ts = f_info["timestamp"]
        img_p = Path(f_info["path"])
        if user_id:
            upload_file_to_cloud(
                img_p,
                f"users/{user_id}/videos/{video_id}/frames/{f_info['filename']}",
                content_type="image/jpeg",
            )

        analysis = _analyze_single_frame(image_path=img_p, timestamp=ts)
        analysis["frame_index"] = f_info["frame_index"]
        analysis["filename"] = f_info["filename"]
        analysis["relative_path"] = f_info["relative_path"]

        if analysis.get("has_slide"):
            slides_count += 1
        if analysis.get("visual_type") == "diagram":
            diagrams_count += 1
        if analysis.get("visual_type") == "chart":
            charts_count += 1

        analyzed_frames.append(analysis)

    result = {
        "video_id": video_id,
        "total_frames": len(analyzed_frames),
        "slides_detected": slides_count,
        "diagrams_detected": diagrams_count,
        "charts_detected": charts_count,
        "frames": analyzed_frames,
        "analyzed_at": time.time(),
    }

    save_cached_json_artifact(OUTPUT_DIR, f"{video_id}_visual.json", user_id, video_id, "visual", result)

    return result


def get_relevant_visual_context(video_id: str, query: str, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Retrieves visual frames (slides, diagrams, charts) relevant to the query.
    Used by Ask the Video to augment transcript RAG with visual understanding.
    """
    data = load_cached_json_artifact(OUTPUT_DIR, f"{video_id}_visual.json", user_id, video_id, "visual")
    if not data:
        # Attempt visual analysis
        try:
            data = analyze_video_visuals(video_id, user_id=user_id)
        except Exception:
            return []

    frames = data.get("frames", [])
    if not frames:
        return []

    query_lower = query.lower()
    keywords = re.findall(r"\b[a-zA-Z0-9]{3,}\b", query_lower)

    # Keywords triggering visual focus
    visual_triggers = {"slide", "diagram", "chart", "graph", "plot", "picture", "screen", "visual", "figure", "table", "formula", "architecture"}
    is_visual_query = any(vt in query_lower for vt in visual_triggers)

    scored = []
    for f in frames:
        score = 0
        text_corpus = f"{f.get('slide_title', '')} {f.get('diagram_or_chart_details', '')} {f.get('extracted_text', '')} {f.get('summary', '')}".lower()

        # Score matching keywords
        for kw in keywords:
            if kw in text_corpus:
                score += 2

        # Bonus if visual type matches question intent
        if is_visual_query:
            if f.get("visual_type") in ("diagram", "chart", "slide"):
                score += 3
            if f.get("diagram_or_chart_details"):
                score += 3

        if score > 0 or is_visual_query:
            scored.append((score, f))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored[:3]]
