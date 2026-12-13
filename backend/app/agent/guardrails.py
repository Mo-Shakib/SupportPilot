"""Deterministic checks that take precedence over the model's classification."""

import re
from decimal import Decimal

from .state import AgentState, Decision

ORDER = re.compile(r"\bORD-\d+\b", re.I)
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){14,18}\d(?!\d)")
PHONE = re.compile(r"(?<!\w)(?:\+?\d|\(\d)(?:[ ().-]*\d){9,14}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
PASSWORD = re.compile(
    r"\b(?:my |your )?(?:temporary |new )?(?:password|passcode|pwd)\s*(?:is\s+|[:=]\s*)\S+", re.I
)
TIME = re.compile(
    r"\b(?:today|tonight|tomorrow|next (?:week|month|business day)|"
    r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|"
    r"\d{1,2}(?::\d{2}\s*(?:am|pm)?|\s*(?:am|pm))|"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?) \d{1,2}(?:st|nd|rd|th)?|"
    r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}|"
    r"(?:\d+(?:[-–]\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|an?) "
    r"(?:business )?(?:minutes?|hours?|days?|weeks?|months?|hrs?|mins?))\b",
    re.I,
)
LINK = re.compile(r"(?:https?://|www\.)[^\s<>]+|\b(?:[\w-]+\.)+[a-z]{2,}/[^\s<>]*", re.I)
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
    if redact(reply) != reply or re.search(r"\[(?:EMAIL|CARD|PHONE|PASSWORD)\]", reply):
        return "Sensitive data in draft"
    if REFUND.search(reply) and max(amounts(reply), default=0) > 50:
        return "Refund over $50 in draft"

    verified = [order for order in orders if order.get("order_number") and "error" not in order]
    numbers = {order["order_number"].upper() for order in verified}
    if any(number.upper() not in numbers for number in ORDER.findall(reply)):
        return "Unverified order number"
    urls = {order.get("tracking_url") for order in verified}
    if any(link.rstrip(".,;!?)") not in urls for link in LINK.findall(reply)):
        return "No verified tracking link"

    # Confirmation must cover the entire claim. A pending request proves no payout.
    confirmed = {o["confirmed_promise"] for o in verified if o.get("confirmed_promise")}
    supported_times = {value.strip().lower() for value in TIME.findall(source)}
    for sentence in re.split(r"(?<=[.!?])\s+|\n", reply):
        if sentence.strip() in confirmed:
            continue
        if re.search(r"\bguaranteed\b|we(?:\s+will|'ll)\s+refund\s+you\s+today", sentence, re.I):
            return "Unsupported promise"
        if any(value.strip().lower() not in supported_times for value in TIME.findall(sentence)):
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
