from .chat_service import generate_chat_response


def generate_summary(transcript: str) -> str:
    """Generate an AI summary using the centralized Groq/Grok API client."""
    if not transcript or not transcript.strip():
        raise ValueError("Transcript is empty.")

    prompt = (
        "Summarize the following video transcript accurately.\n"
        "Use these headings: Overview, Key Points, and Conclusion.\n"
        "Do not invent facts or information absent from the transcript.\n\n"
        + transcript[:25000]
    )

    summary = generate_chat_response(prompt)
    if not summary:
        raise RuntimeError("AI returned an empty summary.")
    return summary.strip()


def generate_content(prompt: str) -> str:
    """Generate structured or general AI content using the centralized Groq/Grok API client."""
    if not prompt or not prompt.strip():
        raise ValueError("Prompt is empty.")

    result = generate_chat_response(prompt)
    if not result:
        raise RuntimeError("AI returned an empty response.")
    return result.strip()
