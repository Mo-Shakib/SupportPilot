"""Gemini Developer API. Keep credentials in headers and validate all model output."""

import json
import math
from typing import TypeVar

import httpx
from pydantic import BaseModel

from ..agent.guardrails import redact
from ..config import ModelSettings

T = TypeVar("T", bound=BaseModel)
API = "https://generativelanguage.googleapis.com/v1beta/models"


class ModelError(ValueError):
    pass


def _post(settings: ModelSettings, method: str, body: dict) -> dict:
    if not settings.gemini_api_key:
        raise ModelError("GEMINI_API_KEY is required")
    response = httpx.post(
        f"{API}/{method}",
        headers={"x-goog-api-key": settings.gemini_api_key.get_secret_value()},
        json=body,
        timeout=40,
    )
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError:
        raise ModelError("Invalid Gemini response") from None
    if not isinstance(data, dict):
        raise ModelError("Invalid Gemini response")
    return data


def complete(
    settings: ModelSettings, schema: type[T], instructions: str, payload: dict
) -> tuple[T, int]:
    data = _post(
        settings,
        f"{settings.gemini_model}:generateContent",
        {
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(payload)}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema.model_json_schema(),
                "maxOutputTokens": 1024,
            },
        },
    )
    try:
        candidate = data["candidates"][0]
        if candidate["finishReason"] != "STOP":
            raise ModelError("Incomplete Gemini response")
        parts = candidate["content"]["parts"]
        answer = "".join(part["text"] for part in parts if not part.get("thought"))
        tokens = int(data.get("usageMetadata", {}).get("totalTokenCount", 0))
        return schema.model_validate_json(answer), tokens
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise ModelError("Invalid or blocked Gemini response") from None


def embed(settings: ModelSettings, texts: list[str]) -> list[list[float]]:
    """One independent 768-dimensional vector per input, matching pgvector."""
    data = _post(
        settings,
        f"{settings.embedding_name}:batchEmbedContents",
        {
            "requests": [
                {
                    "model": f"models/{settings.embedding_name}",
                    "content": {"parts": [{"text": redact(text)}]},
                    "outputDimensionality": 768,
                }
                for text in texts
            ]
        },
    )
    try:
        vectors = [entry["values"] for entry in data["embeddings"]]
        if len(vectors) != len(texts) or any(
            len(v) != 768 or not all(math.isfinite(x) for x in v) or not any(v) for v in vectors
        ):
            raise ModelError("Invalid Gemini vectors")
        return vectors
    except (KeyError, TypeError, ValueError):
        raise ModelError("Invalid Gemini vectors") from None
