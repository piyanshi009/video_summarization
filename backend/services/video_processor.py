import gc
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Set

from faster_whisper import WhisperModel

from .firestore_store import (
    get_video_record,
    load_cached_json_artifact,
    save_cached_json_artifact,
    update_video_record,
)
from .media_storage import (
    download_file_from_cloud,
    get_storage_provider,
    upload_file_to_cloud,
)
from .rag_service import index_video_transcript
from .summerizer import generate_summary

PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = PROJECT_DIR / "outputs"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def resolve_ffmpeg_path() -> str:
    """Resolve FFmpeg binary from env, system PATH, imageio-ffmpeg, or local Windows fallback."""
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


FFMPEG_PATH = resolve_ffmpeg_path()
IS_RENDER = bool(os.getenv("RENDER"))

# Render free tier has 512 MB RAM: default to 'tiny' + 1 thread on Render, 'base' locally
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL") or ("tiny" if IS_RENDER else "base")
WHISPER_BEAM_SIZE = int(os.getenv("WHISPER_BEAM_SIZE", "1"))
WHISPER_CPU_THREADS = int(os.getenv("WHISPER_CPU_THREADS") or ("1" if IS_RENDER else "2"))
FFMPEG_TIMEOUT_SEC = int(os.getenv("FFMPEG_TIMEOUT_SEC", "300"))

STAGE_PROGRESS = {
    "uploaded": 5,
    "queued": 10,
    "extracting_audio": 25,
    "transcribing": 50,
    "summarizing": 75,
    "generating_artifacts": 90,
    "completed": 100,
    "failed": 0,
}

ACTIVE_STATUSES = {
    "uploaded",
    "queued",
    "extracting_audio",
    "transcribing",
    "summarizing",
    "generating_artifacts",
}

_whisper_model: Optional[WhisperModel] = None
_whisper_lock = threading.Lock()

# Single-worker executor prevents concurrent Whisper OOM on Render free-tier (512 MB RAM)
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lumio-worker")
_active_jobs: Set[str] = set()
_jobs_lock = threading.Lock()


def get_whisper_model() -> WhisperModel:
    """Lazy-load and reuse a single Faster-Whisper model instance."""
    global _whisper_model
    if _whisper_model is None:
        with _whisper_lock:
            if _whisper_model is None:
                _whisper_model = WhisperModel(
                    WHISPER_MODEL_SIZE,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=WHISPER_CPU_THREADS,
                )
    return _whisper_model


def release_whisper_model() -> None:
    """Free Whisper weights after transcription on low-memory Render containers."""
    global _whisper_model
    with _whisper_lock:
        if _whisper_model is not None:
            _whisper_model = None
            gc.collect()


def find_uploaded_video_path(video_id: str) -> Optional[Path]:
    """Locate the uploaded media file (excluding temporary .wav) for video_id."""
    for p in UPLOAD_DIR.glob(f"{video_id}.*"):
        if p.suffix.lower() != ".wav" and p.is_file():
            return p
    return None


def _update_stage(
    user_id: str,
    video_id: str,
    status_value: str,
    stage_label: str,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    payload: Dict[str, Any] = {
        "status": status_value,
        "processing_stage": stage_label,
        "progress": STAGE_PROGRESS.get(status_value, 0),
    }
    if extra:
        payload.update(extra)
    update_video_record(user_id=user_id, video_id=video_id, updates=payload)


def process_video_job(video_id: str, user_id: str) -> None:
    """
    Execute the multi-stage video processing pipeline in the background.
    Idempotent: skips already-completed stages if transcript/summary artifacts exist.
    """
    start_time = time.monotonic()
    audio_path = UPLOAD_DIR / f"{video_id}.wav"

    try:
        record = get_video_record(user_id=user_id, video_id=video_id)
        if not record:
            return

        if record.get("status") == "completed":
            return

        video_path = find_uploaded_video_path(video_id)
        media_storage_path = record.get("media_storage_path")

        # Ensure source video is uploaded to shared cloud storage if available locally
        if video_path and video_path.exists() and not media_storage_path:
            ext_lower = video_path.suffix.lower()
            mime_map = {
                ".mp4": "video/mp4",
                ".mov": "video/quicktime",
                ".mkv": "video/x-matroska",
                ".webm": "video/webm",
            }
            cloud_key = f"users/{user_id}/videos/{video_id}/source{ext_lower}"
            uploaded_key = upload_file_to_cloud(
                video_path,
                cloud_key,
                content_type=mime_map.get(ext_lower, "application/octet-stream"),
            )
            if uploaded_key:
                media_storage_path = uploaded_key
                update_video_record(
                    user_id,
                    video_id,
                    {
                        "media_storage_path": uploaded_key,
                        "storage_provider": get_storage_provider(),
                    },
                )
        elif (not video_path or not video_path.exists()) and media_storage_path:
            ext = Path(media_storage_path).suffix or ".mp4"
            target_local = UPLOAD_DIR / f"{video_id}{ext}"
            if download_file_from_cloud(media_storage_path, target_local):
                video_path = target_local

        # Check if transcript already exists (for safe resume/retry of summarizing/RAG)
        existing_transcript = load_cached_json_artifact(
            OUTPUT_DIR,
            f"{video_id}_transcript.json",
            user_id,
            video_id,
            "transcript",
        )

        transcript = []
        language = record.get("language") or "en"

        if existing_transcript and isinstance(existing_transcript.get("segments"), list):
            transcript = existing_transcript["segments"]
            language = existing_transcript.get("language") or language
        else:
            if not video_path or not video_path.exists():
                raise FileNotFoundError(
                    "Uploaded video file is no longer available on the server. Please re-upload the video."
                )

            # Stage 1: Extract audio with FFmpeg
            _update_stage(user_id, video_id, "extracting_audio", "Extracting audio stream with FFmpeg…")
            command = [
                str(FFMPEG_PATH),
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "16000",
                "-ac",
                "1",
                str(audio_path),
            ]
            res = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=FFMPEG_TIMEOUT_SEC,
            )
            if res.returncode != 0:
                raise RuntimeError(f"FFmpeg audio extraction failed: {res.stderr[-400:]}")

            # Stage 2: Transcribe with Faster-Whisper (VAD + optimized beam size)
            _update_stage(user_id, video_id, "transcribing", "Transcribing speech with Faster-Whisper…")
            whisper = get_whisper_model()
            segments, info = whisper.transcribe(
                str(audio_path),
                beam_size=WHISPER_BEAM_SIZE,
                vad_filter=True,
            )

            transcript = [
                {
                    "start": round(float(seg.start), 2),
                    "end": round(float(seg.end), 2),
                    "text": seg.text.strip(),
                }
                for seg in segments
                if seg.text and seg.text.strip()
            ]
            language = getattr(info, "language", "en") or "en"

            # Remove temporary audio immediately after transcription
            if audio_path.exists():
                try:
                    audio_path.unlink()
                except Exception:
                    pass

            if IS_RENDER:
                release_whisper_model()

            # Persist transcript immediately so later stage failures never require re-transcribing
            duration_sec = round(float(transcript[-1]["end"]), 2) if transcript else 0.0
            transcript_data = {
                "video_id": video_id,
                "language": language,
                "segments": transcript,
                "summary": None,
                "summary_error": None,
            }
            save_cached_json_artifact(
                OUTPUT_DIR,
                f"{video_id}_transcript.json",
                user_id,
                video_id,
                "transcript",
                transcript_data,
            )
            update_video_record(
                user_id,
                video_id,
                {
                    "language": language,
                    "duration": duration_sec,
                    "transcript_status": "completed" if transcript else "empty",
                },
            )

        # Stage 3: AI Summarization
        transcript_text = " ".join(item.get("text", "") for item in transcript).strip()
        summary = record.get("summary")
        summary_error = None

        if not (summary and str(summary).strip()):
            _update_stage(user_id, video_id, "summarizing", "Generating structured AI summary…")
            try:
                if transcript_text:
                    summary = generate_summary(transcript_text)
                else:
                    summary_error = "No spoken speech detected in video."
            except Exception as sum_err:
                summary_error = str(sum_err)
                print(f"[Worker] Summary generation error for {video_id}: {sum_err}")

            updated_transcript_data = {
                "video_id": video_id,
                "language": language,
                "segments": transcript,
                "summary": summary,
                "summary_error": summary_error,
            }
            save_cached_json_artifact(
                OUTPUT_DIR,
                f"{video_id}_transcript.json",
                user_id,
                video_id,
                "transcript",
                updated_transcript_data,
            )

        # Stage 4: RAG chunking & embedding index
        _update_stage(user_id, video_id, "generating_artifacts", "Building semantic RAG index…")
        try:
            if transcript:
                index_video_transcript(
                    video_id=video_id,
                    transcript_segments=transcript,
                    user_id=user_id,
                )
        except Exception as rag_err:
            print(f"[Worker] Non-fatal RAG warning for {video_id}: {rag_err}")

        # Stage 5: Mark completed
        elapsed = round(time.monotonic() - start_time, 2)
        duration_sec = round(float(transcript[-1]["end"]), 2) if transcript else float(record.get("duration") or 0.0)
        _update_stage(
            user_id,
            video_id,
            "completed",
            "Completed",
            extra={
                "language": language,
                "duration": duration_sec,
                "transcript_status": "completed" if transcript else "empty",
                "summary": summary,
                "summary_generated": bool(summary and summary.strip()),
                "summary_error": summary_error,
                "error_message": None,
                "processing_duration": elapsed,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
    except subprocess.TimeoutExpired:
        elapsed = round(time.monotonic() - start_time, 2)
        _update_stage(
            user_id,
            video_id,
            "failed",
            "Failed during audio extraction",
            extra={
                "error_message": f"Audio extraction timed out after {FFMPEG_TIMEOUT_SEC}s.",
                "processing_duration": elapsed,
            },
        )
    except Exception as exc:
        elapsed = round(time.monotonic() - start_time, 2)
        print(f"[Worker] Processing failed for {video_id}: {exc}")
        _update_stage(
            user_id,
            video_id,
            "failed",
            "Processing failed",
            extra={
                "error_message": str(exc),
                "processing_duration": elapsed,
            },
        )
    finally:
        if audio_path.exists():
            try:
                audio_path.unlink()
            except Exception:
                pass
        with _jobs_lock:
            _active_jobs.discard(video_id)


def enqueue_video_processing(video_id: str, user_id: str) -> bool:
    """
    Queue a video for background processing if not already queued/running.
    Returns True if newly enqueued, False if already active.
    """
    with _jobs_lock:
        if video_id in _active_jobs:
            return False
        _active_jobs.add(video_id)

    _executor.submit(process_video_job, video_id, user_id)
    return True


def is_job_active(video_id: str) -> bool:
    with _jobs_lock:
        return video_id in _active_jobs
