import re
from typing import List, Dict, Any
from dataclasses import dataclass, asdict

@dataclass
class TranscriptChunk:
    chunk_id: str
    video_id: str
    start_timestamp: float
    end_timestamp: float
    text: str
    segment_indices: List[int]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def chunk_transcript(
    segments: List[Dict[str, Any]],
    video_id: str,
    target_words: int = 120,
    overlap_words: int = 30,
    max_duration_sec: float = 90.0,
) -> List[Dict[str, Any]]:
    """
    Divide a list of transcript segments into coherent, overlapping chunks.
    Preserves original timestamps, avoids arbitrary word splitting, and
    retains chunk metadata.
    """
    if not segments:
        return []

    # Clean and filter segments
    valid_segments = []
    for i, seg in enumerate(segments):
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        valid_segments.append({
            "index": i,
            "start": float(seg.get("start", 0.0)),
            "end": float(seg.get("end", 0.0)),
            "text": text,
            "word_count": len(text.split()),
        })

    if not valid_segments:
        return []

    chunks: List[TranscriptChunk] = []
    chunk_counter = 0

    i = 0
    total_segments = len(valid_segments)

    while i < total_segments:
        current_chunk_segments = []
        current_words = 0
        chunk_start_time = valid_segments[i]["start"]
        chunk_end_time = valid_segments[i]["end"]

        j = i
        while j < total_segments:
            seg = valid_segments[j]
            seg_words = seg["word_count"]
            seg_duration = seg["end"] - chunk_start_time

            # Add segment
            current_chunk_segments.append(seg)
            current_words += seg_words
            chunk_end_time = max(chunk_end_time, seg["end"])

            # Check if target word limit or duration limit reached
            if current_words >= target_words or seg_duration >= max_duration_sec:
                break
            j += 1

        # Combine text of current chunk
        chunk_text = " ".join(s["text"] for s in current_chunk_segments).strip()
        chunk_indices = [s["index"] for s in current_chunk_segments]

        chunk_counter += 1
        chunk_id = f"{video_id}_chunk_{chunk_counter:04d}"

        chunks.append(
            TranscriptChunk(
                chunk_id=chunk_id,
                video_id=video_id,
                start_timestamp=round(chunk_start_time, 2),
                end_timestamp=round(chunk_end_time, 2),
                text=chunk_text,
                segment_indices=chunk_indices,
            )
        )

        # Calculate overlap for the next window
        # Move forward from i, but keep overlap_words from the end of current_chunk_segments
        if j >= total_segments - 1:
            # Reached the end
            break

        # Find how many segments to step forward while keeping overlap
        accumulated_from_end = 0
        step_to = j + 1  # default to next segment after current window

        for k in range(len(current_chunk_segments) - 1, -1, -1):
            accumulated_from_end += current_chunk_segments[k]["word_count"]
            if accumulated_from_end >= overlap_words:
                step_to = current_chunk_segments[k]["index"]
                break

        # Ensure forward progression to avoid infinite loops
        if step_to <= i:
            step_to = i + 1

        # Locate next index in valid_segments corresponding to step_to
        next_i = None
        for idx, s in enumerate(valid_segments):
            if s["index"] >= step_to:
                next_i = idx
                break

        if next_i is None or next_i <= i:
            i += 1
        else:
            i = next_i

    return [c.to_dict() for c in chunks]
