import re
from decimal import Decimal

from . import guardrails, prompts
from .state import AgentState, DraftSelection
from .tools import TicketTools


class AgentNodes:
    """A fresh set of nodes and tool trace for one ticket."""

    def __init__(self, tools: TicketTools):
        self.tools = tools

    def triage(self, state: AgentState) -> dict:
        classification, tokens = prompts.classify(state["subject"], state["body"])
        result = classification.model_dump()
        self.tools.steps.append({"step": "triage", **result, "tokens": tokens})
        return {**result, "tokens_used": tokens}

    def retrieve_kb(self, state: AgentState) -> dict:
        query = f"{state['subject']} {state['body']}"
        # Identifiers and prices belong in verifiable lookups, not semantic search.
        if guardrails.REFUND.search(state["subject"]):
            query = state["subject"]
        topic = guardrails.MONEY.sub("", guardrails.ORDER.sub("", query))
        query = f"{state['category']} {topic.strip()}"
        return {"kb_results": self.tools.search_knowledge_base(query)}

    def call_tools(self, state: AgentState) -> dict:
        text = f"{state['subject']} {state['body']}"
        numbers = dict.fromkeys(n.upper() for n in guardrails.ORDER.findall(text))
        results = {}
        orders = [self.tools.get_order_status(number) for number in numbers]
        if orders:
            results["orders"] = orders
        billing = state["category"] == "billing" or re.search(
            r"\b(?:billing|charges?|charged|payments?|invoice|refund\w*)\b", text, re.I
        )
        if billing and state["customer_id"] is not None:
            results["customer"] = self.tools.get_customer(state["customer_id"])

        # A mention of an old refund or a policy question is not a request for a new one.
        amounts = guardrails.amounts(text)
        if guardrails.REQUEST.search(text) and len(orders) == 1 and "error" not in orders[0]:
            order = orders[0]
            total = Decimal(order["total"])
            if not amounts and re.search(r"\bfull refund\b", text, re.I):
                amounts = {total}
            amount = next(iter(amounts)) if len(amounts) == 1 else None
            if order["status"] != "refunded" and amount is not None and 0 < amount <= total:
                results["refund"] = self.tools.create_refund_request(
                    state["ticket_id"],
                    amount,
                    f"Customer requested a refund on {order['order_number']}",
                )
        return {"tool_results": results}

    def draft(self, state: AgentState) -> dict:
        evidence = {}
        for index, article in enumerate(state["kb_results"], start=1):
            paragraphs = article["body"].strip().split("\n\n")
            evidence[index] = {
                "title": article["title"],
                "paragraphs": dict(enumerate(paragraphs, 1)),
            }
        orders = state["tool_results"].get("orders", [])
        if not evidence or any("error" in order for order in orders):
            return {"draft_reply": "", "blocked": "Missing knowledge or unverifiable order"}

        selection, tokens = prompts.complete(
            DraftSelection,
            prompts.DRAFT,
            {
                "subject": state["subject"],
                "body": state["body"],
                "articles": evidence,
                "verified": state["tool_results"],
            },
        )
        usage = {"tokens_used": state["tokens_used"] + tokens}
        article = evidence.get(selection.article)
        self.tools.steps.append({"step": "draft", **selection.model_dump(), "tokens": tokens})
        if not article or selection.paragraph not in article["paragraphs"]:
            return {**usage, "draft_reply": "", "blocked": "No supported answer selected"}

        # The model selects evidence. Only verbatim steps and verified facts reach the reply.
        lines = ["Thanks for contacting ShopNova."]
        for order in orders:
            lines.append(f"Order {order['order_number']} is marked {order['status']}.")
        if "refund" in state["tool_results"]:
            lines.append("Your refund request is pending review.")
        paragraph = article["paragraphs"][selection.paragraph]
        for number, sentence in enumerate(re.split(r"(?<=[.!?])\s+", paragraph), start=1):
            lines.append(f"{number}. {sentence}")
        if state["kb_results"][selection.article - 1]["category"] != state["category"]:
            usage["confidence"] = min(state["confidence"], 0.84)
        lines.append(f"Source: {article['title']}")
        return {**usage, "draft_reply": "\n".join(lines), "citation": article["title"]}

    def guardrail(self, state: AgentState) -> dict:
        source = next(
            (a["body"] for a in state["kb_results"] if a["title"] == state.get("citation")), ""
        )
        reason = state.get("blocked") or guardrails.check_draft(
            state["draft_reply"], state["tool_results"].get("orders", []), source
        )
        self.tools.steps.append({"step": "guardrail", "blocked": reason})
        if reason:
            return {"blocked": reason, "draft_reply": "", "citation": None}
        return {"blocked": None}

    def decide(self, state: AgentState) -> dict:
        decision, reason = guardrails.decide(state)
        if decision == "escalate":
            self.tools.escalate_to_human(state["ticket_id"], reason)
        return {"decision": decision, "reasoning": reason}
