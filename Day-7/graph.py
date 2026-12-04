"""Day-7 graph: state, roles (nodes), approval checkpoint and wiring."""
import random
from datetime import date

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from tools import ADVANCE_PERCENT, PACKAGE_FEES, SERVICES, llm, save_booking

class Booking(BaseModel):
    client_name: str = Field(description="Client's full name")
    service: SERVICES = Field(description="Service the client wants")
    event_date: str = Field(description="Shoot / event date as YYYY-MM-DD")
    event_time: str = Field(description="Start time, e.g. 10:00 AM")
    location: str = Field(description="Venue or city of the shoot")


class StudioState(TypedDict, total=False):
    message: str
    booking: dict
    approved: bool
    reply: str


extractor = llm.with_structured_output(Booking)

def reception(state: StudioState) -> dict:
    """Role 1 - Intake: turn a free-text request into a typed booking + price."""
    booking = extractor.invoke([
        ("system", f"Extract the booking request. Today's date is {date.today().isoformat()}. "
                   "Convert relative dates like 'tomorrow' or 'next Friday' to YYYY-MM-DD."),
        ("human", state["message"]),
    ]).model_dump()
    booking["fee"] = PACKAGE_FEES[booking["service"]]
    booking["advance"] = booking["fee"] * ADVANCE_PERCENT // 100
    return {"booking": booking}


def owner_approval(state: StudioState) -> dict:
    """Role 2 - Human in the loop: graph PAUSES here until the owner answers."""
    decision = interrupt({
        "question": "Approve this studio booking?",
        "booking": state["booking"],
    })
    return {"approved": str(decision).strip().lower() in ("yes", "y")}


def operations(state: StudioState) -> dict:
    """Role 3 - Runs ONLY after approval: assign ID, save the booking."""
    b = state["booking"]
    booking_id = f"LL-{random.randint(1000, 9999)}"
    save_booking({**b, "booking_id": booking_id})
    return {"reply": (
        f"Booking Confirmed! ID: {booking_id}. {b['client_name']} - {b['service']} on "
        f"{b['event_date']} at {b['event_time']}, {b['location']}. "
        f"Package: Rs. {b['fee']} (advance Rs. {b['advance']} to lock the date).")}


def decline(state: StudioState) -> dict:
    name = state.get("booking", {}).get("client_name", "there")
    return {"reply": f"Hi {name}, we could not confirm that slot. Our team will call you "
                     "shortly to suggest another date. Nothing has been booked."}


def after_approval(state: StudioState) -> str:
    return "operations" if state.get("approved") else "decline"

builder = StateGraph(StudioState)
builder.add_node("reception", reception)
builder.add_node("owner_approval", owner_approval)
builder.add_node("operations", operations)
builder.add_node("decline", decline)

builder.add_edge(START, "reception")
builder.add_edge("reception", "owner_approval")
builder.add_conditional_edges("owner_approval", after_approval,
                              {"operations": "operations", "decline": "decline"})
builder.add_edge("operations", END)
builder.add_edge("decline", END)

graph = builder.compile(checkpointer=InMemorySaver())  # checkpointer keeps the paused state
