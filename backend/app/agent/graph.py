from functools import wraps
from time import time_ns

from langgraph.graph import END, START, StateGraph

from .guardrails import redact
from .nodes import AgentNodes
from .state import AgentState
from .tools import TicketTools


def run_graph(tools: TicketTools) -> AgentState:
    nodes = AgentNodes(tools)
    graph = StateGraph(AgentState)

    def timed(node):
        @wraps(node)
        def invoke(state):
            start = time_ns()
            result = node(state)
            tools.timings.append((node.__name__, start, time_ns()))
            return result

        return invoke

    previous = START
    for node in (
        nodes.triage,
        nodes.retrieve_kb,
        nodes.call_tools,
        nodes.draft,
        nodes.guardrail,
        nodes.decide,
    ):
        graph.add_node(node.__name__, timed(node))
        graph.add_edge(previous, node.__name__)
        previous = node.__name__
    graph.add_edge(previous, END)
    ticket = tools.ticket
    return graph.compile().invoke(
        {
            "ticket_id": ticket.id,
            "customer_id": ticket.customer_id,
            "subject": redact(ticket.subject),
            "body": redact(ticket.body),
        }
    )
