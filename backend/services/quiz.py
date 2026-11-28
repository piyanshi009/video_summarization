import json
import uuid
import random
import re
from pathlib import Path
from fastapi import HTTPException
from .summerizer import generate_content

# Project directories (same as in main.py)
PROJECT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def _extract_json(raw: str) -> str:
    """Extract JSON from a Gemini response, handling optional markdown fences."""
    raw = raw.strip()
    if not raw:
        raise ValueError("Gemini returned an empty response")
    # Look for ```json ... ``` or ``` ... ```
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return raw

def _load_quiz(video_id: str) -> dict | None:
    quiz_path = OUTPUT_DIR / f"{video_id}_quiz.json"
    if quiz_path.exists():
        with quiz_path.open() as f:
            return json.load(f)
    return None

def _save_quiz(video_id: str, questions: list) -> dict:
    quiz_path = OUTPUT_DIR / f"{video_id}_quiz.json"
    data = {"video_id": video_id, "questions": questions}
    with quiz_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data

def _load_transcript(video_id: str) -> dict:
    transcript_path = OUTPUT_DIR / f"{video_id}_transcript.json"
    if not transcript_path.exists():
        raise HTTPException(status_code=404, detail="Transcript not found for video_id")
    with transcript_path.open() as f:
        return json.load(f)

def _format_transcript_text(segments: list) -> str:
    """Create a single string from transcript segments for the Gemini prompt."""
    return "\n".join(f"[{seg['start']}s - {seg['end']}s] {seg['text']}" for seg in segments)

def _validate_and_normalize_questions(raw_questions: list) -> list:
    """Validate each question dict and ensure four unique options.
    Returns a list of normalized question dicts ready for storage.
    """
    normalized = []
    for raw in raw_questions:
        # ensure required keys exist
        required = ["question", "options", "correct_answer", "explanation", "difficulty", "topic"]
        if not all(k in raw for k in required):
            continue
        options = raw["options"]
        if not isinstance(options, list) or len(options) != 4:
            continue
        # ensure options are unique strings
        if len(set(map(str, options))) != 4:
            continue
        # correct_answer must be int 0-3
        try:
            ca = int(raw["correct_answer"])
        except Exception:
            continue
        if ca < 0 or ca > 3:
            continue
        # Randomise option order while keeping correct answer index accurate
        paired = list(enumerate(options))
        random.shuffle(paired)
        new_options = [opt for _, opt in paired]
        # find new index of the original correct answer
        new_correct = next(i for i, (orig_idx, _) in enumerate(paired) if orig_idx == ca)
        # Build normalized question
        normalized.append({
            "id": str(uuid.uuid4()),
            "question": raw["question"].strip(),
            "options": [{"text": opt, "isCorrect": i == new_correct} for i, opt in enumerate(new_options)],
            "correct_answer": new_correct,
            "explanation": raw["explanation"].strip(),
            "difficulty": raw["difficulty"].strip().capitalize(),
            "topic": raw["topic"].strip(),
        })
    return normalized

def generate_quiz(video_id: str, force: bool = False) -> dict:
    """Generate an MCQ quiz for the given video.
    If a quiz already exists and force is False, the cached version is returned.
    """
    if not force:
        existing = _load_quiz(video_id)
        if existing:
            return existing
    # Load transcript
    transcript = _load_transcript(video_id)
    segments = transcript.get("segments", [])
    if not segments:
        raise HTTPException(status_code=400, detail="Transcript is empty")
    transcript_text = _format_transcript_text(segments)
    # Build prompt – ask Gemini for structured JSON
    prompt = (
        "You are an AI that creates high‑quality multiple‑choice quiz questions from a video transcript. "
        "Generate a JSON object with a key `questions` that maps to an array of question objects. "
        "Each question object must contain exactly the following fields:\n"
        "- `question`: a concise question string (no answer or explanation).\n"
        "- `options`: an array of **four** unique answer strings.\n"
        "- `correct_answer`: the **0‑based** index of the correct option (integer 0‑3).\n"
        "- `explanation`: a short explanation why the correct answer is right.\n"
        "- `difficulty`: one of `Easy`, `Medium`, `Hard` (choose based on content complexity).\n"
        "- `topic`: a short label describing the subject of the question.\n"
        "Do NOT include any markdown, headings, or additional fields. Return ONLY valid JSON.\n\n"
        f"Transcript:\n{transcript_text}\n\n"
        "Create between 5 and 10 questions appropriate for the length of the transcript. "
        "If the transcript is short, generate fewer questions, but never less than 3. "
        "Make sure questions cover a mix of concepts, facts, and application scenarios.\n"
        "Provide the JSON now."
    )
    try:
        raw_response = generate_content(prompt)
        json_str = _extract_json(raw_response)
        data = json.loads(json_str)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate quiz: {e}")
    # Accept either {"questions": [...] } or raw list
    questions_raw = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(questions_raw, list) or not questions_raw:
        raise HTTPException(status_code=500, detail="Gemini did not return a valid questions list")
    # Validate and normalise
    questions = _validate_and_normalize_questions(questions_raw)
    if not questions:
        raise HTTPException(status_code=500, detail="No valid quiz questions could be parsed")
    return _save_quiz(video_id, questions)
