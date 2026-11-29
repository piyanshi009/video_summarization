
import json
import os
import shutil
import uuid
from pathlib import Path
from mimetypes import guess_type

import subprocess
from fastapi import FastAPI, UploadFile, File, HTTPException, Body
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from faster_whisper import WhisperModel

from backend.services.summerizer import generate_summary, generate_content
from backend.services.quiz import generate_quiz, _load_quiz


# =========================================================
# APP CONFIGURATION
# =========================================================

app = FastAPI(title="AI Video Summarizer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_DIR = Path(__file__).resolve().parent.parent

UPLOAD_DIR = PROJECT_DIR / "data" / "uploads"
OUTPUT_DIR = PROJECT_DIR / "outputs"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/transcript/{video_id}")
async def get_transcript(video_id: str):
    transcript_file = OUTPUT_DIR / f"{video_id}_transcript.json"

    if not transcript_file.exists():
        raise HTTPException(
            status_code=404,
            detail="Transcript not found for this video"
        )

    try:
        with open(transcript_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        return data

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load transcript: {str(e)}"
        )
FFMPEG_PATH = (
    os.getenv("FFMPEG_PATH")
    or shutil.which("ffmpeg")
    or r"C:\Users\DELL\Downloads\ffmpeg-9.0-essentials_build"
       r"\ffmpeg-9.0-essentials_build\bin\ffmpeg.exe"
)

# Load Whisper model
model = WhisperModel(
    "base",
    device="cpu",
    compute_type="int8"
)


# =========================================================
# VIDEO UPLOAD + TRANSCRIPTION + SUMMARY
# =========================================================

@app.post("/upload")
async def upload_video(file: UploadFile = File(...)):

    allowed_extensions = {
        ".mp4",
        ".mov",
        ".mkv",
        ".webm"
    }

    original_filename = file.filename or "video.mp4"
    extension = Path(original_filename).suffix.lower()

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Unsupported video format"
        )

    video_id = str(uuid.uuid4())

    video_path = UPLOAD_DIR / f"{video_id}{extension}"
    audio_path = UPLOAD_DIR / f"{video_id}.wav"

    try:

        # 1. Save uploaded video
        with open(video_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # 2. Extract audio using FFmpeg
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
            str(audio_path)
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg failed: {result.stderr}"
            )

        # 3. Transcribe audio using Whisper
        segments, info = model.transcribe(
            str(audio_path),
            beam_size=5
        )

        transcript = []

        for segment in segments:
            transcript.append({
                "start": segment.start,
                "end": segment.end,
                "text": segment.text.strip()
            })

        transcript_text = " ".join(
            item["text"] for item in transcript
        )

        # 4. Generate summary
        summary = None
        summary_error = None

        try:
            summary = generate_summary(transcript_text)

        except Exception as e:
            summary_error = str(e)
            print("Summary generation error:", e)

        # 5. Save transcript
        transcript_data = {
            "video_id": video_id,
            "language": info.language,
            "segments": transcript,
            "summary": summary,
            "summary_error": summary_error
        }

        transcript_file = (
            OUTPUT_DIR / f"{video_id}_transcript.json"
        )

        with open(
            transcript_file,
            "w",
            encoding="utf-8"
        ) as f:
            json.dump(
                transcript_data,
                f,
                indent=2,
                ensure_ascii=False
            )

        return {
            "video_id": video_id,
            "language": info.language,
            "transcript": transcript,
            "summary": summary,
            "summary_error": summary_error
        }

    except HTTPException:
        raise

    except Exception as e:
        print("Upload error:", str(e))

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        # Remove temporary extracted audio
        if audio_path.exists():
            try:
                audio_path.unlink()
            except Exception:
                pass


# =========================================================
# STUDY MATERIAL GENERATION
# =========================================================

@app.post("/study/generate")
async def generate_study_material(request: dict = Body(...)):

    video_id = request.get("video_id")
    task = request.get("task")
    transcript = request.get("transcript", "")

    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id is required"
        )

    if not task:
        raise HTTPException(
            status_code=400,
            detail="task is required"
        )

    if not transcript:
        # Attempt to load from saved transcript if missing
        transcript_file = OUTPUT_DIR / f"{video_id}_transcript.json"
        if transcript_file.exists():
            try:
                with open(transcript_file, "r", encoding="utf-8") as f:
                    t_data = json.load(f)
                    if isinstance(t_data, dict):
                        if "segments" in t_data and isinstance(t_data["segments"], list):
                            transcript = " ".join(seg.get("text", "") for seg in t_data["segments"]).strip()
                        elif "transcript" in t_data:
                            if isinstance(t_data["transcript"], list):
                                transcript = " ".join(seg.get("text", "") for seg in t_data["transcript"]).strip()
                            elif isinstance(t_data["transcript"], str):
                                transcript = t_data["transcript"]
            except Exception:
                pass

    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="transcript is required"
        )

    # Dedicated structured handling for AI Quiz
    if task == "quiz":
        try:
            quiz_result = generate_quiz(video_id=video_id, force=True, transcript_text=transcript)
            return {
                "video_id": video_id,
                "task": task,
                "content": json.dumps(quiz_result, ensure_ascii=False)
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
        content = generate_content(prompt)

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
async def get_quiz(video_id: str):
    existing = _load_quiz(video_id)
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
    _load_highlights
)


@app.get("/highlights/{video_id}")
async def get_highlights(video_id: str):

    existing = _load_highlights(video_id)

    if not existing:
        return {
            "video_id": video_id,
            "highlights": []
        }

    return existing


@app.post("/highlights/generate")
async def post_generate_highlights(
    request: dict = Body(...)
):

    print(
        f"POST /highlights/generate received: {request}"
    )

    video_id = request.get("video_id")
    force = request.get("force", False)

    if not video_id:
        raise HTTPException(
            status_code=400,
            detail="video_id required in request body"
        )

    try:
        data = generate_highlights(
            video_id,
            force=bool(force)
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


# =========================================================
# AI CHAT
# =========================================================

@app.post("/chat")
async def chat(request: dict = Body(...)):

    video_id = request.get("video_id")
    message = request.get("message")
    transcript = request.get("transcript", "")

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message is required"
        )

    # If transcript is empty in request, load it from disk using video_id
    if not transcript and video_id:
        transcript_file = OUTPUT_DIR / f"{video_id}_transcript.json"
        if transcript_file.exists():
            try:
                with open(transcript_file, "r", encoding="utf-8") as f:
                    t_data = json.load(f)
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
            except Exception as e:
                print(f"Error reading transcript for chat: {e}")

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
        response = generate_content(prompt)

        return {
            "video_id": video_id,
            "message": message,
            "response": response,
            "reply": response
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Chat failed: {str(e)}"
        )


# =========================================================
# VIDEO STREAMING / PLAYBACK
# =========================================================

@app.get("/video/{video_id}")
async def get_video(video_id: str):

    # Find the original uploaded video
    matches = list(
        UPLOAD_DIR.glob(f"{video_id}.*")
    )

    if not matches:
        raise HTTPException(
            status_code=404,
            detail="Video not found"
        )

    video_path = matches[0]

    # Determine video MIME type
    mime_type, _ = guess_type(video_path.name)

    return FileResponse(
        path=video_path,
        media_type=mime_type or "application/octet-stream",
        filename=video_path.name
    )


