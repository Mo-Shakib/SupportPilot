from langgraph.graph import END, START, StateGraph

from .guardrails import redact
from .nodes import AgentNodes
from .state import AgentState
from .tools import TicketTools


def run_graph(tools: TicketTools) -> AgentState:
    nodes = AgentNodes(tools)
    graph = StateGraph(AgentState)
    previous = START
    for node in (
        nodes.triage,
        nodes.retrieve_kb,
        nodes.call_tools,
        nodes.draft,
        nodes.guardrail,
        nodes.decide,
    ):
        graph.add_node(node.__name__, node)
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
