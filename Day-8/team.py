"""Day-8 team: shared state, supervisor and graph wiring."""
import json
import logging
from typing import Literal

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from agents import decline, marketing, operations, owner_approval, reception
from tools import STUDIO_NAME, llm

log = logging.getLogger("team")

class TeamState(TypedDict, total=False):
    message: str
    reply: str
    booking: dict
    approved: bool
    receipt: str
    post: str
    done: list
    next: str


class Decision(BaseModel):
    next: Literal["marketing", "reception", "FINISH"]
    reason: str = Field(description="One short reason")


SUPERVISOR_PROMPT = f"""You manage the {STUDIO_NAME} team. Choose who works next.
- marketing: the OWNER wants a caption, promo post or announcement (messages starting "Owner:").
- reception: a CLIENT asks about packages, prices, dates, policies, or wants to book a shoot.
- FINISH: the request has already been handled.
Each worker acts at most once per request."""

decider = llm.with_structured_output(Decision)


def supervisor(state: TeamState) -> dict:
    done = state.get("done", [])
    # Cheap, deterministic rules first (zero tokens) ...
    if "approved" in state:
        nxt, why = "FINISH", "booking handled"
    elif "marketing" in done:
        nxt, why = "FINISH", "post drafted"
    elif "reception" in done and state.get("booking"):
        nxt, why = "operations", "complete booking needs owner approval"
    elif "reception" in done:
        nxt, why = "FINISH", "client answered"
    else:  # ... LLM only when real judgement is needed
        d = decider.invoke([("system", SUPERVISOR_PROMPT),
                            ("human", json.dumps({"message": state["message"], "done": done}))])
        nxt, why = d.next, d.reason
    log.info("supervisor -> %s (%s)", nxt, why)
    return {"next": nxt}


def route(state: TeamState) -> str:
    return state["next"]


def after_approval(state: TeamState) -> str:
    return "operations" if state.get("approved") else "decline"


builder = StateGraph(TeamState)
for name, fn in [("supervisor", supervisor), ("reception", reception), ("marketing", marketing),
                 ("owner_approval", owner_approval), ("operations", operations), ("decline", decline)]:
    builder.add_node(name, fn)

builder.add_edge(START, "supervisor")
builder.add_conditional_edges("supervisor", route, {
    "reception": "reception",
    "marketing": "marketing",
    "operations": "owner_approval",   # operations can ONLY be reached through approval
    "FINISH": END,
})
builder.add_conditional_edges("owner_approval", after_approval,
                              {"operations": "operations", "decline": "decline"})
for name in ["reception", "marketing", "operations", "decline"]:
    builder.add_edge(name, "supervisor")

graph = builder.compile(checkpointer=InMemorySaver())
