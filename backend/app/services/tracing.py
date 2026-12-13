"""Optional, metadata-only OTLP export for completed agent runs."""

import logging
from secrets import token_hex

import httpx

from ..config import ModelSettings
from ..schemas import AgentResult

logger = logging.getLogger(__name__)


def trace_run(
    settings: ModelSettings, result: AgentResult, timings: list[tuple[str, int, int]]
) -> None:
    secret = settings.langfuse_secret_key
    public = settings.langfuse_public_key
    url = settings.langfuse_base_url.rstrip("/")
    if not (public and secret and timings and url.startswith("https://")):
        return
    trace_id, parent = token_hex(16), token_hex(8)
    root = {
        "traceId": trace_id,
        "spanId": parent,
        "name": "supportpilot.run",
        "startTimeUnixNano": str(timings[0][1]),
        "endTimeUnixNano": str(timings[-1][2]),
        "attributes": [
            {"key": "supportpilot.provider", "value": {"stringValue": settings.llm_provider}},
            {"key": "supportpilot.decision", "value": {"stringValue": result.decision}},
            {"key": "supportpilot.tokens", "value": {"intValue": str(result.tokens_used)}},
        ],
    }
    # Only node names and timestamps leave the process. Exclude tool inputs and replies.
    children = [
        {
            "traceId": trace_id,
            "parentSpanId": parent,
            "spanId": token_hex(8),
            "name": name,
            "startTimeUnixNano": str(start),
            "endTimeUnixNano": str(end),
        }
        for name, start, end in timings
    ]
    scope = {"scope": {"name": "supportpilot"}, "spans": [root, *children]}
    try:
        httpx.post(
            f"{url}/api/public/otel/v1/traces",
            auth=(public, secret.get_secret_value()),
            json={"resourceSpans": [{"scopeSpans": [scope]}]},
            timeout=3,
        ).raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        logger.warning("Langfuse trace export failed")
