"""Groq chat completions for the two structured agent steps."""

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel

from ..agent.state import ModelError
from ..config import ModelSettings

T = TypeVar("T", bound=BaseModel)
API = "https://api.groq.com/openai/v1/chat/completions"


def complete(
    settings: ModelSettings, schema: type[T], instructions: str, payload: dict
) -> tuple[T, int]:
    if not settings.groq_api_key:
        raise ModelError("GROQ_API_KEY is required")
    # Both agent schemas are flat and require every property. Groq strict mode
    # also requires closed objects, including for the draft paragraph selection.
    definition = schema.model_json_schema()
    definition["additionalProperties"] = False
    response = httpx.post(
        API,
        headers={"Authorization": f"Bearer {settings.groq_api_key.get_secret_value()}"},
        json={
            "model": settings.groq_model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "strict": True, "schema": definition},
            },
            "max_completion_tokens": 2048,
            "temperature": 0,
        },
        timeout=40,
    )
    response.raise_for_status()
    try:
        data = response.json()
        choice = data["choices"][0]
        if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
            raise ModelError("Incomplete Groq response")
        answer = schema.model_validate_json(choice["message"]["content"])
        tokens = int(data.get("usage", {}).get("total_tokens", 0))
        return answer, tokens
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise ModelError("Invalid or blocked Groq response") from None
