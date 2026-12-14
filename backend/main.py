import json
import os
import shutil
import uuid
from pathlib import Path
from mimetypes import guess_type

import subprocess
from fastapi import FastAPI, UploadFile, File, HTTPException, Body, Depends, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.services.auth_service import get_current_user
from backend.services.firestore_store import (
    load_artifact,
    load_cached_json_artifact,
    mark_study_task_completed,
    merge_artifact,
    update_video_record,
)
from backend.services.video_store import (
    register_video,
    list_user_videos,
    verify_video_ownership,
    delete_user_video,
)
from backend.services.media_storage import (
    download_file_from_cloud,
    get_storage_provider,
)
from backend.services.video_processor import (
    ACTIVE_STATUSES,
    STAGE_PROGRESS,
    enqueue_video_processing,
    find_uploaded_video_path,
    is_job_active,
)
from backend.services.summerizer import generate_content
from backend.services.chat_service import generate_chat_response
from backend.services.quiz import generate_quiz, _load_quiz
from backend.services.rag_service import (
    index_video_transcript,
    retrieve_relevant_chunks,
    format_rag_context,
    load_rag_index,
)
from backend.services.visual_service import (
    analyze_video_visuals,
    get_relevant_visual_context,
    FRAMES_DIR,
)


# =========================================================
# APP CONFIGURATION
# =========================================================

app = FastAPI(title="AI Video Summarizer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://video-summarization-gules.vercel.app",
        "https://video-summarization-lk5a.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_DIR = Path(__file__).resolve().parent.parent

UPLOAD_DIR = PROJECT_DIR / "data" / "uploads"
OUTPUT_DIR = PROJECT_DIR / "outputs"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/")
@app.get("/health")
async def health_check():
    """Health check endpoint for Render and frontend Settings status."""
    return {
        "status": "ok",
        "service": "Lumio AI Backend",
        "media_storage": get_storage_provider(),
    }


@app.get("/videos")
async def get_my_videos(current_user: dict = Depends(get_current_user)):
    """List only videos owned by the authenticated user from Firestore."""
    videos = await run_in_threadpool(list_user_videos, current_user["uid"])
    return {"videos": videos}


@app.delete("/videos/{video_id}")
async def remove_my_video(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Delete a video and all associated artifacts owned by the authenticated user."""
    return await run_in_threadpool(delete_user_video, video_id, current_user["uid"])


@app.get("/transcript/{video_id}")
async def get_transcript(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)

    data = await run_in_threadpool(
        load_cached_json_artifact,
        OUTPUT_DIR,
        f"{video_id}_transcript.json",
        uid,
        video_id,
        "transcript",
    )

    if not data:
        raise HTTPException(
            status_code=404,
            detail="Transcript not found for this video"
        )

    return data
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "500"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MB streamed chunks


# =========================================================
# VIDEO UPLOAD (FAST STREAMING SAVE + BACKGROUND QUEUE)
# =========================================================

@app.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_video(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    allowed_extensions = {".mp4", ".mov", ".mkv", ".webm"}

    original_filename = file.filename or "video.mp4"
    extension = Path(original_filename).suffix.lower()

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Unsupported video format. Please upload MP4, MOV, MKV, or WebM.",
        )

    video_id = str(uuid.uuid4())
    video_path = UPLOAD_DIR / f"{video_id}{extension}"
    uid = current_user["uid"]
    saved = False

    try:
        total_bytes = 0
        with open(video_path, "wb") as buffer:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds maximum supported size of {MAX_UPLOAD_MB} MB.",
                    )
                buffer.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded video file is empty.")

        saved = True

        # Register immediately in Firestore as queued so upload returns fast
        record = await run_in_threadpool(
            register_video,
            video_id=video_id,
            user_id=uid,
            filename=original_filename,
            language="en",
            summary=None,
            summary_error=None,
            status_value="queued",
            duration=0.0,
            transcript_status="pending",
            processing_stage="Queued for background processing…",
            progress=STAGE_PROGRESS["queued"],
        )

        # Enqueue background FFmpeg + Whisper + Summary + RAG pipeline
        enqueue_video_processing(video_id=video_id, user_id=uid)

        return {
            "video_id": video_id,
            "user_id": uid,
            "filename": original_filename,
            "upload_date": record["upload_date"],
            "duration": record["duration"],
            "status": record["status"],
            "processing_stage": record["processing_stage"],
            "progress": record["progress"],
            "transcript_status": record["transcript_status"],
            "language": record["language"],
            "summary": None,
            "summary_generated": False,
            "summary_error": None,
            "study_tasks_completed": record.get("study_tasks_completed", {}),
        }

    except HTTPException:
        if not saved and video_path.exists():
            try:
                video_path.unlink()
            except Exception:
                pass
        raise

    except Exception as e:
        if not saved and video_path.exists():
            try:
                video_path.unlink()
            except Exception:
                pass
        print("Upload error:", str(e))
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        await file.close()


@app.get("/videos/{video_id}/status")
async def get_video_status(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Return real-time Firestore processing status and recover interrupted jobs if media exists."""
    uid = current_user["uid"]
    record = await run_in_threadpool(verify_video_ownership, video_id, uid)

    current_status = record.get("status", "completed")
    if current_status in ACTIVE_STATUSES and not is_job_active(video_id):
        # Recover interrupted job if media or transcript still exists on this host
        media_exists = find_uploaded_video_path(video_id) is not None
        transcript_exists = (OUTPUT_DIR / f"{video_id}_transcript.json").exists()
        if media_exists or transcript_exists:
            enqueue_video_processing(video_id=video_id, user_id=uid)
        else:
            await run_in_threadpool(
                update_video_record,
                uid,
                video_id,
                {
                    "status": "failed",
                    "processing_stage": "Interrupted before completion",
                    "progress": 0,
                    "error_message": "Processing was interrupted by a server restart. Please retry or re-upload.",
                },
            )
            record = await run_in_threadpool(verify_video_ownership, video_id, uid)

    return {
        "video_id": video_id,
        "user_id": uid,
        "filename": record.get("filename", ""),
        "status": record.get("status", "completed"),
        "processing_stage": record.get("processing_stage", "Completed"),
        "progress": record.get("progress", 100 if record.get("status") == "completed" else 0),
        "error_message": record.get("error_message"),
        "processing_duration": record.get("processing_duration"),
        "upload_date": record.get("upload_date"),
        "updated_at": record.get("updated_at"),
        "duration": record.get("duration", 0.0),
        "language": record.get("language", "en"),
        "transcript_status": record.get("transcript_status", "completed"),
        "summary": record.get("summary"),
        "summary_generated": bool(record.get("summary_generated")),
        "summary_error": record.get("summary_error"),
        "study_tasks_completed": record.get("study_tasks_completed", {}),
    }


@app.post("/videos/{video_id}/retry")
async def retry_video_job(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Safely retry a failed or interrupted video processing job without duplicating completed stages."""
    uid = current_user["uid"]
    record = await run_in_threadpool(verify_video_ownership, video_id, uid)

    if record.get("status") == "completed":
        return {
            "video_id": video_id,
            "status": "completed",
            "processing_stage": "Completed",
            "progress": 100,
        }

    if is_job_active(video_id):
        return {
            "video_id": video_id,
            "status": record.get("status", "queued"),
            "processing_stage": record.get("processing_stage", "Already processing…"),
            "progress": record.get("progress", 10),
        }

    await run_in_threadpool(
        update_video_record,
        uid,
        video_id,
        {
            "status": "queued",
            "processing_stage": "Queued for retry…",
            "progress": STAGE_PROGRESS["queued"],
            "error_message": None,
        },
    )
    enqueue_video_processing(video_id=video_id, user_id=uid)

    return {
        "video_id": video_id,
        "status": "queued",
        "processing_stage": "Queued for retry…",
        "progress": STAGE_PROGRESS["queued"],
    }


# =========================================================
# STUDY MATERIAL GENERATION
# =========================================================

@app.get("/study/{video_id}")
async def get_study_material(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Fetch saved Study Space materials (notes, flashcards, revision, quiz) from Firestore."""
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)

    study_doc = await run_in_threadpool(load_artifact, uid, video_id, "study") or {}
    study = {k: v for k, v in study_doc.items() if k != "updated_at"}

    # Merge saved structured quiz if not already in study doc
    if "quiz" not in study:
        existing_quiz = await run_in_threadpool(_load_quiz, video_id, uid)
        if existing_quiz:
            study["quiz"] = json.dumps(existing_quiz, ensure_ascii=False)

    return {
        "video_id": video_id,
        "study": study,
    }


@app.post("/study/generate")
async def generate_study_material(
    request: dict = Body(...),
    current_user: dict = Depends(get_current_user),
):

    video_id = request.get("video_id")
    task = request.get("task")
    transcript = request.get("transcript", "")
    uid = current_user["uid"]

    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id is required"
        )

    await run_in_threadpool(verify_video_ownership, video_id, uid)

    if not task:
        raise HTTPException(
            status_code=400,
            detail="task is required"
        )

    if not transcript:
        # Attempt to load from local cache or Firestore transcript artifact
        t_data = await run_in_threadpool(
            load_cached_json_artifact,
            OUTPUT_DIR,
            f"{video_id}_transcript.json",
            uid,
            video_id,
            "transcript",
        )
        if isinstance(t_data, dict):
            if "segments" in t_data and isinstance(t_data["segments"], list):
                transcript = " ".join(seg.get("text", "") for seg in t_data["segments"]).strip()
            elif "transcript" in t_data:
                if isinstance(t_data["transcript"], list):
                    transcript = " ".join(seg.get("text", "") for seg in t_data["transcript"]).strip()
                elif isinstance(t_data["transcript"], str):
                    transcript = t_data["transcript"]

    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="transcript is required"
        )

    # Dedicated structured handling for AI Quiz
    if task == "quiz":
        try:
            quiz_result = await run_in_threadpool(
                generate_quiz,
                video_id=video_id,
                force=True,
                transcript_text=transcript,
                user_id=uid,
            )
            quiz_json = json.dumps(quiz_result, ensure_ascii=False)
            await run_in_threadpool(merge_artifact, uid, video_id, "study", {"quiz": quiz_json})
            return {
                "video_id": video_id,
                "task": task,
                "content": quiz_json
            }
        except Exception as e:
            print("Quiz generation error:", e)
            raise HTTPException(
                status_code=500,
                detail=f"Quiz generation failed: {str(e)}"
            )

    # Task-specific prompts for high quality notes, flashcards, and revision sheet
    if task == "flashcards":
        prompt = f"""You are an educational AI assistant.
Based on the following video transcript, generate between 6 and 10 interactive flashcards for student learning.

FORMAT REQUIREMENT:
Format each flashcard strictly as follows:
1. **Question:** [Clear, standalone question testing a core concept or term]
**Answer:** [Clear, direct, and informative answer]

2. **Question:** [Next question]
**Answer:** [Next answer]

RULES:
- Do not combine questions and answers.
- Do not output preambles or conversational text.
- Base questions entirely on the provided transcript.

Transcript:
{transcript[:25000]}
"""
    elif task == "notes":
        prompt = f"""You are an educational AI assistant.
Based on the following video transcript, generate comprehensive, beautifully structured Study Notes.

Structure:
# Study Notes
## Overview & Learning Objectives
## Core Concepts & Key Terms (bold keywords with definitions)
## Detailed Topic Explanations (organized with clear bullet points and sub-headings)
## Key Takeaways & Summary

Transcript:
{transcript[:25000]}
"""
    elif task == "revision":
        prompt = f"""You are an educational AI assistant.
Based on the following video transcript, generate an exam-ready Quick Revision Sheet.

Structure:
# Quick Revision Sheet
## High-Yield Concepts at a Glance (bulleted summary)
## Key Definitions & Terminology
## Common Pitfalls & Key Distinctions
## Quick Self-Check Questions & Answers

Transcript:
{transcript[:25000]}
"""
    else:
        prompt = f"""You are an educational AI assistant.
Based on the following video transcript, generate {task}.

Make the output:
- Accurate
- Clear
- Well structured
- Useful for students
- Based only on the provided transcript

Transcript:
{transcript[:25000]}
"""

    try:
        content = await run_in_threadpool(generate_content, prompt)
        await run_in_threadpool(merge_artifact, uid, video_id, "study", {task: content})
        await run_in_threadpool(mark_study_task_completed, uid, video_id, task)

        return {
            "video_id": video_id,
            "task": task,
            "content": content
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Study material generation failed: {str(e)}"
        )


@app.get("/quiz/{video_id}")
async def get_quiz(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)
    existing = await run_in_threadpool(_load_quiz, video_id, uid)
    if not existing:
        return {
            "video_id": video_id,
            "questions": []
        }
    return existing


# =========================================================
# HIGHLIGHTS
# =========================================================

from backend.services.highlights_v2 import (
    generate_highlights,
    _load_highlights,
    extract_highlight_clip,
)


@app.get("/highlights/{video_id}")
async def get_highlights(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)

    existing = await run_in_threadpool(_load_highlights, video_id, uid)

    if not existing:
        return {
            "video_id": video_id,
            "highlights": []
        }

    return existing


@app.post("/highlights/generate")
async def post_generate_highlights(
    request: dict = Body(...),
    current_user: dict = Depends(get_current_user),
):

    print(
        f"POST /highlights/generate received: {request}"
    )

    video_id = request.get("video_id")
    force = request.get("force", False)
    uid = current_user["uid"]

    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id required in request body"
        )

    await run_in_threadpool(verify_video_ownership, video_id, uid)

    try:
        data = await run_in_threadpool(
            generate_highlights,
            video_id,
            force=bool(force),
            user_id=uid,
        )

        return data

    except HTTPException:
        raise

    except Exception as e:
        print("Highlights generation error:", e)

        raise HTTPException(
            status_code=500,
            detail=f"Highlights generation failed: {str(e)}"
        )


@app.get("/highlights/{video_id}/clip/{highlight_id}")
async def get_highlight_clip(
    video_id: str,
    highlight_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Extract (if needed) and stream an individual FFmpeg highlight MP4 clip."""
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)

    existing = await run_in_threadpool(_load_highlights, video_id, uid)
    highlights = existing.get("highlights", []) if isinstance(existing, dict) else []
    target = next((h for h in highlights if h.get("id") == highlight_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Highlight not found")

    clip_path = await run_in_threadpool(
        extract_highlight_clip,
        video_id,
        highlight_id,
        float(target.get("start_time", 0)),
        float(target.get("end_time", 0)),
        uid,
    )

    return FileResponse(
        path=clip_path,
        media_type="video/mp4",
        filename=f"{highlight_id}.mp4",
    )


# =========================================================
# AI CHAT
# =========================================================

@app.post("/chat")
async def chat(
    request: dict = Body(...),
    current_user: dict = Depends(get_current_user),
):

    video_id = request.get("video_id")
    message = request.get("message")
    transcript = request.get("transcript", "")
    uid = current_user["uid"]

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message is required"
        )

    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id is required"
        )

    await run_in_threadpool(verify_video_ownership, video_id, uid)

    # If transcript is empty in request, load from local cache or Firestore
    if not transcript and video_id:
        t_data = await run_in_threadpool(
            load_cached_json_artifact,
            OUTPUT_DIR,
            f"{video_id}_transcript.json",
            uid,
            video_id,
            "transcript",
        )
        if isinstance(t_data, dict):
            if "segments" in t_data and isinstance(t_data["segments"], list):
                transcript = " ".join(seg.get("text", "") for seg in t_data["segments"]).strip()
            elif "transcript" in t_data:
                if isinstance(t_data["transcript"], list):
                    transcript = " ".join(seg.get("text", "") for seg in t_data["transcript"]).strip()
                elif isinstance(t_data["transcript"], str):
                    transcript = t_data["transcript"]
            elif "full_text" in t_data and isinstance(t_data["full_text"], str):
                transcript = t_data["full_text"]

    # RAG: Retrieve the most semantically relevant transcript chunks
    retrieved_chunks = []
    visual_context = []

    if video_id:
        try:
            retrieved_chunks = await run_in_threadpool(
                retrieve_relevant_chunks,
                video_id=video_id,
                query=message,
                top_k=4,
                user_id=uid,
            )
        except Exception as rag_err:
            print(f"RAG retrieval warning for {video_id}: {rag_err}")

        # Visual Frame Analysis: Retrieve matching presentation slides/diagrams/charts
        try:
            visual_context = await run_in_threadpool(
                get_relevant_visual_context,
                video_id=video_id,
                query=message,
                user_id=uid,
            )
        except Exception as vis_err:
            print(f"Visual context retrieval warning for {video_id}: {vis_err}")

    # Construct RAG context-aware prompt if relevant chunks are retrieved
    if retrieved_chunks:
        rag_passages_text = format_rag_context(retrieved_chunks)
        visual_block = ""
        if visual_context:
            v_descriptions = []
            for vf in visual_context:
                ts = vf.get("timestamp", 0)
                title = vf.get("slide_title") or vf.get("visual_type") or "Visual Element"
                desc = vf.get("diagram_or_chart_details") or vf.get("summary") or vf.get("extracted_text") or ""
                v_descriptions.append(f"[{ts:.1f}s - {title}]: {desc}")
            visual_block = "\n\nRelevant Visual Presentation Elements (Slides/Diagrams/Charts):\n" + "\n".join(v_descriptions)

        prompt = f"""You are Lumio AI, an intelligent multimodal video learning assistant with transcript RAG and visual frame analysis.

Answer the user's question accurately, concisely, and helpfully using ONLY the retrieved relevant video passages and visual elements below.
Always cite relevant timestamp references (e.g. [1:23] or [84s - 110s]) whenever referencing information.
If the retrieved passages do not contain enough information to answer the question, clearly state that the video content does not mention or cover that information.

Retrieved Video Passages:
{rag_passages_text}
{visual_block}

User Question:
{message}
"""
    else:
        # Fallback to standard transcript context if RAG has no chunks yet
        transcript_context = transcript[:25000] if transcript else (
            "No transcript is available for this video yet. Inform the user that the video has not been transcribed yet."
        )

        prompt = f"""You are Lumio AI, an intelligent video learning assistant.

Answer the user's question accurately and clearly using the video transcript below.
If the answer is not present in the transcript, clearly state that the video content does not mention or cover that information, while still being helpful and concise.

Video Transcript:
{transcript_context}

User question:
{message}
"""

    try:
        response = await run_in_threadpool(generate_chat_response, prompt)

        return {
            "video_id": video_id,
            "message": message,
            "response": response,
            "reply": response,
            "rag_enabled": bool(retrieved_chunks),
            "sources": [
                {
                    "chunk_id": c["chunk_id"],
                    "start_timestamp": c["start_timestamp"],
                    "end_timestamp": c["end_timestamp"],
                    "score": c.get("score", 0.0),
                    "text": c["text"]
                }
                for c in retrieved_chunks
            ],
            "visual_sources": [
                {
                    "timestamp": vf.get("timestamp"),
                    "slide_title": vf.get("slide_title"),
                    "visual_type": vf.get("visual_type"),
                    "summary": vf.get("summary")
                }
                for vf in visual_context
            ]
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Chat failed: {str(e)}"
        )


# =========================================================
# RAG ENDPOINTS
# =========================================================

@app.get("/rag/{video_id}")
async def get_rag_info(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    await run_in_threadpool(verify_video_ownership, video_id, current_user["uid"])
    idx = await run_in_threadpool(load_rag_index, video_id)
    if not idx:
        return {
            "video_id": video_id,
            "indexed": False,
            "total_chunks": 0,
            "chunks": []
        }
    return {
        "video_id": video_id,
        "indexed": True,
        "embedding_model": idx.get("embedding_model"),
        "total_chunks": idx.get("total_chunks", len(idx.get("chunks", []))),
        "created_at": idx.get("created_at"),
        "chunks": [
            {
                "chunk_id": c["chunk_id"],
                "start_timestamp": c["start_timestamp"],
                "end_timestamp": c["end_timestamp"],
                "text": c["text"]
            }
            for c in idx.get("chunks", [])
        ]
    }


@app.post("/rag/{video_id}/rebuild")
async def rebuild_rag_index(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)
    try:
        idx = await run_in_threadpool(index_video_transcript, video_id=video_id, force=True, user_id=uid)
        return {
            "video_id": video_id,
            "status": "success",
            "total_chunks": idx.get("total_chunks", 0),
            "embedding_model": idx.get("embedding_model")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to rebuild RAG index: {str(e)}")


# =========================================================
# VISUAL FRAME ANALYSIS ENDPOINTS
# =========================================================

@app.get("/visual/{video_id}")
async def get_visual_analysis(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)
    cached = await run_in_threadpool(
        load_cached_json_artifact,
        OUTPUT_DIR,
        f"{video_id}_visual.json",
        uid,
        video_id,
        "visual",
    )
    if cached:
        return cached

    try:
        return await run_in_threadpool(analyze_video_visuals, video_id=video_id, user_id=uid)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Visual frame analysis failed: {str(e)}")


@app.post("/visual/{video_id}/analyze")
async def trigger_visual_analysis(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)
    try:
        data = await run_in_threadpool(analyze_video_visuals, video_id=video_id, force=True, user_id=uid)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Visual analysis failed: {str(e)}")


@app.get("/frames/{video_id}/{filename}")
async def get_frame_image(
    video_id: str,
    filename: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    await run_in_threadpool(verify_video_ownership, video_id, uid)
    frame_path = FRAMES_DIR / video_id / filename
    if not frame_path.exists():
        await run_in_threadpool(
            download_file_from_cloud,
            f"users/{uid}/videos/{video_id}/frames/{filename}",
            frame_path,
        )
    if not frame_path.exists():
        raise HTTPException(status_code=404, detail="Frame not found")
    return FileResponse(frame_path, media_type="image/jpeg")


# =========================================================
# VIDEO STREAMING / PLAYBACK
# =========================================================

@app.get("/video/{video_id}")
async def get_video(
    video_id: str,
    current_user: dict = Depends(get_current_user),
):
    uid = current_user["uid"]
    record = await run_in_threadpool(verify_video_ownership, video_id, uid)

    # Find the original uploaded video (exclude temporary .wav audio)
    matches = [
        p for p in UPLOAD_DIR.glob(f"{video_id}.*")
        if p.is_file() and p.suffix.lower() != ".wav"
    ]

    if not matches:
        cloud_key = record.get("media_storage_path")
        candidates = [cloud_key] if cloud_key else [
            f"users/{uid}/videos/{video_id}/source{ext}"
            for ext in (".mp4", ".mov", ".mkv", ".webm")
        ]
        for key in candidates:
            if not key:
                continue
            ext = Path(key).suffix or ".mp4"
            target_path = UPLOAD_DIR / f"{video_id}{ext}"
            if await run_in_threadpool(download_file_from_cloud, key, target_path):
                matches = [target_path]
                break

    if not matches:
        raise HTTPException(
            status_code=404,
            detail="Original video file not found in local or cloud storage"
        )

    video_path = matches[0]

    ext_mime_map = {
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
        ".webm": "video/webm",
    }
    mime_type, _ = guess_type(video_path.name)
    resolved_mime = ext_mime_map.get(video_path.suffix.lower()) or mime_type or "video/mp4"

    return FileResponse(
        path=video_path,
        media_type=resolved_mime,
        filename=video_path.name
    )


