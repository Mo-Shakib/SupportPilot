"""Deterministic checks that take precedence over the model's classification."""

import re
from decimal import Decimal

from .state import AgentState, Decision

ORDER = re.compile(r"\bORD-\d+\b", re.I)
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){15}\d(?!\d)")
PHONE = re.compile(r"(?<!\w)\+?\d(?:[ ().-]*\d){9,14}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
PASSWORD = re.compile(r"\b(?:my )?password\s*(?:is\s+|[:=]\s*)\S+", re.I)
MONEY = re.compile(
    r"(?:\$|\bUSD)\s*(\d[\d,]*(?:\.\d{1,2})?)|\b(\d[\d,]*(?:\.\d{1,2})?)\s*(?:USD|dollars?)\b",
    re.I,
)
REFUND = re.compile(r"\b(?:refund(?:ed|s|ing)?|money back|reimburse\w*)\b", re.I)
REQUEST = re.compile(
    r"\b(?:refund (?:me|the|my|\$)|(?:want|need|request|like) (?:a |the )?(?:full |\$[\d,.]+ )?refund"
    r"|money back|(?:want|need) (?:all )?\$[\d,.]+ (?:back|refunded))\b",
    re.I,
)
CRASH = re.compile(r"\b(?:bugs?|crash\w*|freez\w*|froze|app (?:closes|quits))\b", re.I)
DELETION = re.compile(
    r"\b(?:delet\w*|eras\w*|remov\w*|clos(?:e|ing))\b.{0,50}\b(?:account|data|records|personal information)\b"
    r"|\b(?:account|data|records)\b.{0,40}\b(?:delet\w*|eras\w*|removal)\b",
    re.I | re.S,
)


def redact(text: str) -> str:
    for pattern, marker in [
        (PASSWORD, "[PASSWORD]"),
        (EMAIL, "[EMAIL]"),
        (CARD, "[CARD]"),
        (PHONE, "[PHONE]"),
    ]:
        text = pattern.sub(marker, text)
    return text


def amounts(text: str) -> set[Decimal]:
    return {Decimal((a or b).replace(",", "")) for a, b in MONEY.findall(text)}


def check_draft(reply: str, orders: list[dict], source: str) -> str | None:
    if redact(reply) != reply:
        return "Sensitive data in draft"
    if re.search(r"guaranteed|we will refund you today", reply, re.I):
        return "Unsupported promise"
    if REFUND.search(reply) and max(amounts(reply), default=0) > 50:
        return "Refund over $50 in draft"
    if re.search(r"https?://|www\.", reply, re.I):
        return "No verified tracking link"
    verified = {order.get("order_number") for order in orders}
    if any(number.upper() not in verified for number in ORDER.findall(reply)):
        return "Unverified order number"
    for when in re.findall(r"\b(?:today|tomorrow|in \d+ (?:minutes?|hours?|days?))\b", reply, re.I):
        if when.lower() not in source.lower():
            return "Unverified time promise"
    return None


def decide(state: AgentState) -> tuple[Decision, str]:
    text = f"{state['subject']} {state['body']}"
    if state.get("blocked"):
        return "escalate", state["blocked"]
    if state["confidence"] < 0.60:
        return "escalate", "Insufficient confidence"
    if CRASH.search(text):
        return "escalate", "Software issue requires technical support"
    if DELETION.search(text):
        return "escalate", "Privacy request requires human verification"
    maximum = max(amounts(text) | amounts(state.get("draft_reply", "")), default=0)
    request = state.get("tool_results", {}).get("refund")
    if request:
        maximum = max(maximum, Decimal(request["amount"]))
    if request or REFUND.search(text):
        if maximum > 50:
            return "escalate", "Refund over $50"
        return "needs_review", "Refunds require human review"
    if state["sentiment"] == "angry":
        return "needs_review", "Angry customer"
    if state["confidence"] < 0.85:
        return "needs_review", "Confidence below 0.85"
    if maximum > 50 or state["category"] not in {"shipping", "account", "orders"}:
        return "needs_review", "Outside automatic resolution policy"
    return "auto_resolve", "High-confidence routine request"
