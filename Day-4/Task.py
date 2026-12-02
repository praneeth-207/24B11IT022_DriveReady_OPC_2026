import os
import csv
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langchain.tools import tool
from langchain.agents import create_agent

# --- Setup -------------------------------------------------------------
# pip install langchain langchain-groq python-dotenv
# .env file (same folder or a folder above):  GROQ_API_KEY=your_key
load_dotenv()

if not os.environ.get("GROQ_API_KEY"):
    raise SystemExit("Please set GROQ_API_KEY in your .env file.")

# gpt-oss-120b calls tools more reliably than gpt-oss-20b, which sometimes
# produces a broken tool name like "get_price<|channel|>commentary"
llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0.2, max_retries=3)

# --- Bookings file (replaces the Google Sheet) -------------------------
# Every confirmed booking is saved as a new row in bookings.csv,
# next to this script. Open it in Excel or any text editor to check.
CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bookings.csv")
HEADER = ["name", "event", "qty", "date", "location", "total"]

if not os.path.exists(CSV_PATH):
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(HEADER)
print("Bookings file ready:", CSV_PATH)

# --- Data ----------------------------------------------------------------
# Sample packages and prices in rupees (made up for this project)
PACKAGES = {
    "wedding shoot": 60000,
    "pre-wedding shoot": 25000,
    "birthday shoot": 8000,
    "baby shoot": 6000,
    "corporate event": 15000,
    "product shoot": 5000,
    "drone shots": 4000,
}
HOURS = {
    "monday": "10 am to 7 pm", "tuesday": "10 am to 7 pm", "wednesday": "10 am to 7 pm",
    "thursday": "10 am to 7 pm", "friday": "10 am to 7 pm", "saturday": "10 am to 7 pm",
    "sunday": "11 am to 5 pm",
}


class Booking(BaseModel):
    """A shoot booking taken from a customer's chat message."""
    name: str = Field(description="Customer's first name")
    event: Literal[
        "wedding shoot", "pre-wedding shoot", "birthday shoot", "baby shoot",
        "corporate event", "product shoot", "drone shots",
    ] = Field(description="Package")
    qty: int = Field(description="How many shoots", ge=1)
    date: str = Field(description="Shoot date as the customer said it")
    location: str = Field(description="Where the shoot will happen, as the customer said it")


# --- Tools ---------------------------------------------------------------
@tool
def get_price(package: str, qty: int = 1) -> str:
    """Get the total price in rupees for a quantity of one package.

    Args:
        package: Package name, e.g. "wedding shoot", "baby shoot" or "drone shots"
        qty: How many shoots the customer wants
    """
    price = PACKAGES.get(package.lower().strip())
    if price is None:
        return f"'{package}' is not offered. We have: {', '.join(PACKAGES)}."
    return f"{qty} x {package} = Rs {price * qty}"


@tool
def is_open(day: str) -> str:
    """Check the studio's opening hours for a day of the week, e.g. "sunday"."""
    hours = HOURS.get(day.lower().strip())
    return f"Open {hours} on {day}." if hours else f"'{day}' is not a day of the week."


@tool
def log_booking(name: str, event: str, qty: int, date: str, location: str) -> str:
    """Save a confirmed shoot booking to the bookings file.
    Use only when the customer has given their name, package, quantity, date and location."""
    try:
        booking = Booking(name=name, event=event.lower().strip(), qty=qty,
                          date=date, location=location)
    except Exception as e:
        return f"Could not save the booking: {e}. Ask the customer to correct it."
    total = PACKAGES[booking.event] * booking.qty
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([booking.name, booking.event, booking.qty,
                                booking.date, booking.location, total])
    return (f"Saved: {booking.qty} x {booking.event} for {booking.name} "
            f"on {booking.date} at {booking.location}, Rs {total}.")


# --- Agent -----------------------------------------------------------------
SYSTEM = """ROLE:   You are the friendly booking assistant for a photography and videography studio.
FACTS:  Bookings need 7 days' notice. Photos are delivered as an online gallery.
RULES:  Always use get_price for prices and is_open for timings; never guess them.
        Never promise a delivery date or confirm that a date is free.
        Before log_booking, make sure you have name, package, quantity, date and location; ask if missing.
        Do not ask for the year or for an event name: take the date as the customer said it
        and use the package they chose as the event. Do not ask for special requests.
        After saving, read the booking back with the total.
FORMAT: Under 60 words, friendly, English or Telugu matching the customer."""

agent = create_agent(model=llm, tools=[get_price, is_open, log_booking], system_prompt=SYSTEM)

history = []


def chat(text: str) -> str:
    global history
    for attempt in range(3):  # retry, because a tool call can fail at random
        try:
            result = agent.invoke({"messages": history + [{"role": "user", "content": text}]})
            history = result["messages"]  # keep the whole run as memory
            return history[-1].content
        except Exception as e:
            print(f"Agent error (attempt {attempt + 1}/3):", e)
    return "Sorry, I'm a little busy. Please try again in a minute."


print(chat("Are you open on Sunday? How much are 2 baby shoots?"))
print(chat("I'm Ravi. Please book 2 baby shoots for 24 Dec at my home in Rajahmundry."))  # check bookings.csv!

print("\n--- Full run: question -> tool calls -> tool results -> answers ---")
for m in history:
    m.pretty_print()