import json
import uuid
import random
import re
from pathlib import Path
from typing import Optional
from fastapi import HTTPException
from .summerizer import generate_content
from .firestore_store import (
    load_cached_json_artifact,
    save_cached_json_artifact,
    mark_study_task_completed,
)

# Project directories (same as in main.py)
PROJECT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def _extract_json(raw: str) -> str:
    """Extract JSON from an AI response, handling optional markdown fences."""
    raw = raw.strip()
    if not raw:
        raise ValueError("AI returned an empty response")
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return raw

def _clean_text(text: str) -> str:
    """Remove surrounding markdown formatting and bullet/number prefixes."""
    if not text:
        return ""
    cleaned = str(text).strip()
    # Strip markdown headers (e.g. ###, ##)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned)
    # Strip question number prefixes like "1. ", "Q1: ", "**Question 1:**"
    cleaned = re.sub(r"^(?:\*{1,3})?\s*(?:Question|Q)?\s*\d*[:.)-]?\s*(?:\*{1,3})?\s*", "", cleaned, flags=re.IGNORECASE)
    # Strip phase/instruction lines at start if present
    cleaned = re.sub(r"^(?:Phase|Part|Section)\s*\d+[:.-]?\s*.*?(?:\n+|$)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(?:Instructions?|Directions?)[:.-]?\s*.*?(?:\n+|$)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^\*\*(.*)\*\*$", r"\1", cleaned)
    return cleaned.strip("*_~`# \t\r\n")

def _load_quiz(video_id: str, user_id: Optional[str] = None) -> dict | None:
    return load_cached_json_artifact(OUTPUT_DIR, f"{video_id}_quiz.json", user_id, video_id, "quiz")

def _save_quiz(video_id: str, questions: list, user_id: Optional[str] = None) -> dict:
    data = {"video_id": video_id, "questions": questions}
    save_cached_json_artifact(OUTPUT_DIR, f"{video_id}_quiz.json", user_id, video_id, "quiz", data)
    if user_id:
        mark_study_task_completed(user_id, video_id, "quiz")
    return data

def _load_transcript(video_id: str, user_id: Optional[str] = None) -> dict:
    data = load_cached_json_artifact(OUTPUT_DIR, f"{video_id}_transcript.json", user_id, video_id, "transcript")
    if not data:
        raise HTTPException(status_code=404, detail="Transcript not found for video_id")
    return data

def _format_transcript_text(segments: list) -> str:
    """Create a single string from transcript segments for the AI prompt."""
    return "\n".join(f"[{seg.get('start', 0)}s - {seg.get('end', 0)}s] {seg.get('text', '')}" for seg in segments)

def _validate_and_normalize_questions(raw_questions: list) -> list:
    """Validate each question dict, ensure separate question objects with clean options and correct answers.
    Returns a list of normalized question dicts ready for storage and UI consumption.
    """
    normalized = []
    for raw in raw_questions:
        if not isinstance(raw, dict):
            continue

        raw_q = raw.get("question") or raw.get("question_text") or raw.get("prompt") or ""
        q_text = _clean_text(raw_q)
        if not q_text or len(q_text) < 5:
            continue

        # Skip if question text is an instruction or phase header
        if re.match(r"^(?:phase|instructions?|part|quiz overview|multiple choice|true or false)\b", q_text, re.IGNORECASE) and len(q_text) < 40:
            continue

        raw_options = raw.get("options") or raw.get("choices") or []
        if not isinstance(raw_options, list) or len(raw_options) < 2:
            continue

        # Clean options
        options = []
        for opt in raw_options:
            if isinstance(opt, str):
                cleaned_opt = _clean_text(re.sub(r"^[A-D][.)]\s*", "", opt, flags=re.IGNORECASE))
                if cleaned_opt:
                    options.append(cleaned_opt)
            elif isinstance(opt, dict):
                cleaned_opt = _clean_text(opt.get("text") or opt.get("option") or "")
                if cleaned_opt:
                    options.append(cleaned_opt)

        if len(options) < 2:
            continue

        # Determine correct answer index
        raw_ca = raw.get("correct_answer")
        if raw_ca is None:
            raw_ca = raw.get("answer") or raw.get("correct")

        ca_idx = 0
        if isinstance(raw_ca, int):
            ca_idx = raw_ca
        elif isinstance(raw_ca, str):
            trimmed_ca = raw_ca.strip()
            # If letter like "A", "B", "C", "D"
            if len(trimmed_ca) == 1 and trimmed_ca.upper() in "ABCD":
                ca_idx = ord(trimmed_ca.upper()) - ord("A")
            elif trimmed_ca.isdigit():
                ca_idx = int(trimmed_ca)
            else:
                # Match by text
                matched = False
                for i, opt in enumerate(options):
                    if opt.lower() == trimmed_ca.lower():
                        ca_idx = i
                        matched = True
                        break
                if not matched:
                    ca_idx = 0

        # Clamp ca_idx
        if ca_idx < 0 or ca_idx >= len(options):
            ca_idx = 0

        explanation = _clean_text(raw.get("explanation") or raw.get("rationale") or "")
        difficulty = str(raw.get("difficulty", "Medium")).strip().capitalize()
        if difficulty not in ("Easy", "Medium", "Hard"):
            difficulty = "Medium"
        topic = _clean_text(raw.get("topic") or "General") or "General"

        formatted_options = [
            {
                "label": chr(65 + i),
                "text": opt,
                "isCorrect": (i == ca_idx)
            }
            for i, opt in enumerate(options)
        ]

        normalized.append({
            "id": str(uuid.uuid4()),
            "question": q_text,
            "options": formatted_options,
            "correct_answer": ca_idx,
            "explanation": explanation,
            "difficulty": difficulty,
            "topic": topic,
        })

    return normalized

def generate_quiz(video_id: str, force: bool = False, transcript_text: str = None, user_id: Optional[str] = None) -> dict:
    """Generate an MCQ quiz for the given video.
    If a quiz already exists and force is False, the cached version is returned.
    """
    if not force:
        existing = _load_quiz(video_id, user_id=user_id)
        if existing:
            return existing

    # Determine transcript text
    if not transcript_text or not transcript_text.strip():
        transcript = _load_transcript(video_id, user_id=user_id)
        segments = transcript.get("segments", [])
        if segments:
            transcript_text = _format_transcript_text(segments)
        elif transcript.get("transcript"):
            transcript_text = transcript.get("transcript")
        elif transcript.get("full_text"):
            transcript_text = transcript.get("full_text")

    if not transcript_text or not transcript_text.strip():
        raise HTTPException(status_code=400, detail="Transcript is empty")

    prompt = (
        "You are an AI that creates high-quality multiple-choice quiz questions from a video transcript.\n\n"
        "Generate a JSON object with a key `questions` that contains an array of question objects.\n"
        "Each question object MUST contain exactly these fields:\n"
        "- `question`: concise, standalone question string. Do NOT include instructions, phase numbers, markdown headers, or answers inside this field.\n"
        "- `options`: array of 4 unique answer strings (or 2 for True/False questions).\n"
        "- `correct_answer`: 0-based integer index of the correct option (0, 1, 2, or 3).\n"
        "- `explanation`: concise explanation of why the correct option is right.\n"
        "- `difficulty`: 'Easy', 'Medium', or 'Hard'.\n"
        "- `topic`: short topic label.\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        "1. Every question must be a separate object.\n"
        "2. Do NOT merge multiple questions into one.\n"
        "3. Do NOT include markdown code fences or conversational text.\n"
        "4. Return ONLY valid JSON adhering strictly to the format: {\"questions\": [...]}.\n\n"
        f"Transcript:\n{transcript_text[:25000]}\n\n"
        "Generate 5 to 8 questions now:"
    )

    try:
        raw_response = generate_content(prompt)
        json_str = _extract_json(raw_response)
        data = json.loads(json_str)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate quiz: {e}")

    questions_raw = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(questions_raw, list) or not questions_raw:
        raise HTTPException(status_code=500, detail="AI did not return a valid questions list")

    questions = _validate_and_normalize_questions(questions_raw)
    if not questions:
        raise HTTPException(status_code=500, detail="No valid quiz questions could be parsed")

    return _save_quiz(video_id, questions, user_id=user_id)
