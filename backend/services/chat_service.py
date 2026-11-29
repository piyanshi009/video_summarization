import os
import time
from pathlib import Path
from typing import Tuple

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError, NotFoundError, APIConnectionError, APIStatusError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=True)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
XAI_BASE_URL = "https://api.x.ai/v1"

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
FALLBACK_GROQ_MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"]
DEFAULT_XAI_MODEL = "grok-3-mini"


def _resolve_provider_config() -> Tuple[str, str, str, str]:
    """
    Resolve active chat provider credentials from .env without logging secrets.
    Supports Groq (GROQ_API_KEY) and xAI Grok (XAI_API_KEY / GROK_API_KEY).
    Returns (provider_name, api_key, base_url, model_name).
    """
    load_dotenv(PROJECT_ROOT / ".env", override=True)

    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    xai_key = (os.getenv("XAI_API_KEY") or os.getenv("GROK_API_KEY") or "").strip()

    if groq_key:
        model = (os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL).strip()
        return ("Groq", groq_key, GROQ_BASE_URL, model)

    if xai_key:
        model = (os.getenv("XAI_MODEL") or os.getenv("GROK_MODEL") or DEFAULT_XAI_MODEL).strip()
        return ("Grok (xAI)", xai_key, XAI_BASE_URL, model)

    raise RuntimeError(
        "AI chat API key is missing. Set GROQ_API_KEY (or XAI_API_KEY / GROK_API_KEY) in your project-root .env file."
    )


def generate_chat_response(prompt: str) -> str:
    """
    Generate an Ask the Video response using the configured Groq / xAI Grok API.
    Handles missing keys, invalid/unavailable models, rate limits (429), and transient 5xx errors.
    """
    provider_name, api_key, base_url, configured_model = _resolve_provider_config()
    client = OpenAI(api_key=api_key, base_url=base_url)

    candidate_models = [configured_model]
    if provider_name == "Groq":
        for m in FALLBACK_GROQ_MODELS:
            if m not in candidate_models:
                candidate_models.append(m)

    last_error = None
    max_retries = 3

    for model_name in candidate_models:
        backoff = 1
        for attempt in range(1, max_retries + 1):
            try:
                completion = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are Lumio AI, a precise, helpful video learning assistant. "
                                "Answer strictly from the provided video context and cite timestamps when available."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.3,
                    max_tokens=2048,
                )

                content = completion.choices[0].message.content if completion.choices else None
                if not content or not content.strip():
                    raise RuntimeError(f"{provider_name} returned an empty response.")
                return content.strip()

            except NotFoundError as e:
                # Configured model is not available on this key; try next fallback model
                last_error = e
                print(f"[{provider_name}] Model '{model_name}' not found/accessible, trying fallback...")
                break

            except RateLimitError as e:
                last_error = e
                if attempt == max_retries:
                    raise RuntimeError(
                        f"{provider_name} rate limit exceeded. Please wait a moment and try again."
                    ) from e
                time.sleep(backoff)
                backoff *= 2

            except (APIConnectionError, APIStatusError) as e:
                last_error = e
                status_code = getattr(e, "status_code", None)
                if status_code == 401:
                    raise RuntimeError(
                        f"{provider_name} authentication failed. Please check your API key in .env."
                    ) from e
                is_transient = status_code is None or status_code >= 500 or status_code == 429
                if not is_transient or attempt == max_retries:
                    raise RuntimeError(
                        f"{provider_name} service error ({status_code or 'network'}): {getattr(e, 'message', str(e))}"
                    ) from e
                time.sleep(backoff)
                backoff *= 2

            except Exception as e:
                raise RuntimeError(f"{provider_name} chat error: {e}") from e

    raise RuntimeError(
        f"{provider_name} could not complete the request with any available model: {last_error}"
    )
