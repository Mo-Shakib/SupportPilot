"""One atomic Upstash reservation per new cloud run across all API replicas."""

from datetime import UTC, datetime

import httpx
from fastapi import HTTPException

from ..config import ModelSettings

DAILY_LIMIT = 100


def reserve_run(settings: ModelSettings) -> None:
    if settings.llm_provider == "ollama":
        return
    url = settings.upstash_redis_rest_url.rstrip("/")
    token = settings.upstash_redis_rest_token
    if (
        not url.startswith("https://")
        or not token
        or (settings.llm_provider == "groq" and not settings.groq_api_key)
        or (settings.embedding_name == "gemini-embedding-2" and not settings.gemini_api_key)
    ):
        raise HTTPException(503, "Cloud model or quota is not configured")

    key = f"supportpilot:agent:{datetime.now(UTC).date()}"
    try:
        response = httpx.post(
            f"{url}/multi-exec",
            headers={"Authorization": f"Bearer {token.get_secret_value()}"},
            json=[["INCR", key], ["EXPIRE", key, 172800]],
            timeout=5,
        )
        response.raise_for_status()
        increment, expiry = response.json()
        count = increment["result"]
        if type(count) is not int or count < 1 or expiry["result"] != 1:
            raise ValueError("Invalid quota result")
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        # A broken counter must never grant unlimited cloud inference.
        raise HTTPException(503, "Demo quota temporarily unavailable") from None
    if count > DAILY_LIMIT:
        raise HTTPException(429, "demo limit reached")
