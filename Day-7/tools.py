"""Day-7 tools: configuration, LLM, studio price list, CSV storage."""
import csv
import os
from typing import Literal

from dotenv import find_dotenv, load_dotenv
from groq import Groq
from langchain_groq import ChatGroq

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
