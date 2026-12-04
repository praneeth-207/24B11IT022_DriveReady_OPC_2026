"""Day-9 agents: same roles as Day 8; operations also emails the receipt."""
import logging
import os
import random
from datetime import date
from typing import Optional

from langchain.agents import create_agent
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from tools import (ADVANCE_PERCENT, PACKAGES, SERVICES, STUDIO_NAME, check_availability,
                   get_package_details, llm, save_booking, search_studio_faq, send_email)

log = logging.getLogger("team")

class Booking(BaseModel):
    client_name: str = Field(description="Client's full name")
    service: SERVICES = Field(description="Service the client wants")
    event_date: str = Field(description="Shoot / event date as YYYY-MM-DD")
    event_time: str = Field(description="Start time, e.g. 10:00 AM")
    location: str = Field(description="Venue or city of the shoot")


class BookingCheck(BaseModel):
    complete: bool = Field(description="True only if client name, service, date, time AND location are all given")
    booking: Optional[Booking] = Field(default=None, description="Fill only when complete is true")


RECEPTION_PROMPT = f"""You are Reception & Client Support for {STUDIO_NAME}, a photography and videography studio.
Use get_package_details, check_availability and search_studio_faq; never guess prices, dates or policies.
Today's date is {{today}}.
If the client wants to book, make sure you have: name, service, date, time and location. Ask for anything missing.
When the request is complete, quote the package price and say the studio owner will confirm it. Under 60 words."""

reception_agent = create_agent(
    model=llm,
    tools=[get_package_details, check_availability, search_studio_faq],
    system_prompt=RECEPTION_PROMPT.replace("{today}", date.today().isoformat()),
)
checker = llm.with_structured_output(BookingCheck)


def reception(state: dict) -> dict:
    result = reception_agent.invoke({"messages": [{"role": "user", "content": state["message"]}]})
    update = {"reply": result["messages"][-1].content,
              "done": state.get("done", []) + ["reception"]}
    check = checker.invoke([
        ("system", f"Today's date is {date.today().isoformat()}. Convert relative dates to YYYY-MM-DD."),
        ("human", state["message"]),
    ])
    if check.complete and check.booking:
        b = check.booking.model_dump()
        b["fee"] = PACKAGES[b["service"]]["fee"]
        b["advance"] = b["fee"] * ADVANCE_PERCENT // 100
        update["booking"] = b
    log.info("reception: booking=%s", update.get("booking"))
    return update


def marketing(state: dict) -> dict:
    post = llm.invoke([
        ("system",
         f"You write short, warm social-media captions and announcements for {STUDIO_NAME}, a photography "
         "and videography studio (Instagram/WhatsApp style, 1-2 relevant hashtags). Under 45 words. "
         "Never invent discounts, prices, dates or client names that the owner did not give."),
        ("human", state["message"]),
    ]).content
    log.info("marketing: draft post written")
    return {"post": post, "reply": "Draft post for owner review:\n" + post,
            "done": state.get("done", []) + ["marketing"]}


def owner_approval(state: dict) -> dict:
    decision = interrupt({"question": "Approve this studio booking?", "booking": state["booking"]})
    approved = str(decision).strip().lower() in ("yes", "y")
    log.info("owner_approval: approved=%s", approved)
    return {"approved": approved}


def operations(state: dict) -> dict:
    b = state["booking"]
    booking_id = f"LL-{random.randint(1000, 9999)}"
    save_booking({**b, "booking_id": booking_id})
    receipt = (
        f"BOOKING RECEIPT - {STUDIO_NAME}\n"
        f"Booking ID: {booking_id}\n"
        f"Client: {b['client_name']} - {b['service']}\n"
        f"Shoot: {b['event_date']} at {b['event_time']}, {b['location']}\n"
        f"Package: Rs. {b['fee']:,} | Advance to lock date: Rs. {b['advance']:,}"
    )
    owner_email = os.environ.get("OWNER_EMAIL")
    if owner_email:
        send_email(owner_email, f"New booking {booking_id}: {b['client_name']} - {b['service']}", receipt)
    log.info("operations: saved %s, package Rs %s", booking_id, b["fee"])
    return {"receipt": receipt, "reply": f"Booking Confirmed, {b['client_name']}!\n{receipt}",
            "done": state.get("done", []) + ["operations"]}


def decline(state: dict) -> dict:
    log.info("decline: owner said no")
    return {"reply": "We could not confirm that slot right now. Our team will call you shortly "
                     "to suggest another date. Nothing has been booked."}
