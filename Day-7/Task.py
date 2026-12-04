"""
OPC Day-7: Multi-agent hand-off + Human-in-the-Loop owner approval
Photography & Videography Studio Bot

Run (from the Day-7 folder, inside your virtual environment):
    pip install langchain langchain-groq langgraph python-dotenv pydantic groq
    python Task.py

Needs GROQ_API_KEY in a .env file (this folder, or the parent OPC folder).
"""

import csv
import os
import random
import uuid
from datetime import date
from typing import Literal

from dotenv import find_dotenv, load_dotenv
from groq import Groq
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

# ----------------------------------------------------------------------------
# 1. Configuration + LLM
# ----------------------------------------------------------------------------
load_dotenv(find_dotenv())  # finds .env here or in a parent folder (e.g. OPC/)

STUDIO_NAME = "Lens & Light Studio"  # change to your own studio name
BOOKINGS_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bookings.csv")

api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    raise SystemExit("GROQ_API_KEY not found. Add it to your .env file.")

available_models = [m.id for m in Groq(api_key=api_key).models.list().data]
chosen_model = next(
    (m for m in ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile",
                 "llama-3.1-8b-instant"] if m in available_models),
    available_models[0],
)
llm = ChatGroq(groq_api_key=api_key, model_name=chosen_model, temperature=0.0)

# ----------------------------------------------------------------------------
# 2. Studio data (packages the studio sells)
# ----------------------------------------------------------------------------
SERVICES = Literal[
    "Wedding Photography",
    "Wedding Cinematic Film",
    "Pre-Wedding Shoot",
    "Event Videography",
    "Portrait & Family Shoot",
    "Product & Commercial Shoot",
]

PACKAGE_FEES = {  # total package price in Rs.
    "Wedding Photography": 45000,
    "Wedding Cinematic Film": 60000,
    "Pre-Wedding Shoot": 25000,
    "Event Videography": 18000,
    "Portrait & Family Shoot": 5000,
    "Product & Commercial Shoot": 12000,
}

ADVANCE_PERCENT = 30  # advance needed to lock the date


# ----------------------------------------------------------------------------
# 3. Storage
# ----------------------------------------------------------------------------
def save_booking(booking: dict, path: str = BOOKINGS_CSV) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    is_new = not os.path.exists(path)
    fields = ["booking_id", "client_name", "service", "event_date", "event_time",
              "location", "fee", "advance"]
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if is_new:
            writer.writeheader()
        writer.writerow(booking)


# ----------------------------------------------------------------------------
# 4. State + structured output
# ----------------------------------------------------------------------------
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


# ----------------------------------------------------------------------------
# 5. Nodes (each node = one role)
# ----------------------------------------------------------------------------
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


# ----------------------------------------------------------------------------
# 6. Graph - note: NO edge goes from reception straight to operations
# ----------------------------------------------------------------------------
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


# ----------------------------------------------------------------------------
# 7. Terminal app
# ----------------------------------------------------------------------------
def main() -> None:
    print(f"{STUDIO_NAME} booking desk (model: {chosen_model}). Type 'quit' to stop.")
    while True:
        msg = input("\nClient: ").strip()
        if msg.lower() == "quit":
            break
        if not msg:
            continue
        config = {"configurable": {"thread_id": str(uuid.uuid4())}}
        try:
            result = graph.invoke({"message": msg}, config)
            if "__interrupt__" in result:
                b = result["__interrupt__"][0].value["booking"]
                print("\n[OWNER APPROVAL REQUIRED]")
                print(f"Client:   {b['client_name']}")
                print(f"Service:  {b['service']}")
                print(f"Date:     {b['event_date']} at {b['event_time']}")
                print(f"Location: {b['location']}")
                print(f"Package:  Rs. {b['fee']}  (advance Rs. {b['advance']})")
                answer = input("\nApprove booking? (yes / no): ").strip()
                result = graph.invoke(Command(resume=answer), config)
            print(f"\n{STUDIO_NAME} Bot:", result["reply"])
        except Exception as e:
            print(f"\n{STUDIO_NAME} Bot: Sorry, I could not process that. Please include your name, "
                  "service, date, time and location.")
            print(f"   (debug: {type(e).__name__}: {e})")


if __name__ == "__main__":
    main()
