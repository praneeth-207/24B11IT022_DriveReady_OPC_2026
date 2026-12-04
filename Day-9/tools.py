"""Day-9 tools: LLM, studio data, FAQ store, Google Sheets + CSV, Gmail, agent tools."""
import csv
import logging
import os
import re
import smtplib
from email.message import EmailMessage
from typing import Literal

import chromadb
import gspread
from dotenv import find_dotenv, load_dotenv
from groq import Groq
from langchain_core.tools import tool
from langchain_groq import ChatGroq

load_dotenv(find_dotenv())

STUDIO_NAME = "Lens & Light Studio"  # change to your own studio name
HERE = os.path.dirname(os.path.abspath(__file__))
BOOKINGS_CSV = os.path.join(HERE, "data", "bookings.csv")
CHROMA_DIR = os.path.join(HERE, "data", "chroma")

log = logging.getLogger("team")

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

PACKAGES = {
    "Wedding Photography": {
        "fee": 45000,
        "info": "Wedding Photography - Rs. 45,000: 2 photographers, full-day coverage (up to 10 hrs), "
                "500+ edited photos, online gallery, 1 premium 30-page album."},
    "Wedding Cinematic Film": {
        "fee": 60000,
        "info": "Wedding Cinematic Film - Rs. 60,000: 2 videographers, 4K cinematic highlight film "
                "(4-6 min), full ceremony edit, drone shots, delivered in 30 days."},
    "Pre-Wedding Shoot": {
        "fee": 25000,
        "info": "Pre-Wedding Shoot - Rs. 25,000: half-day outdoor shoot at 1 location, 2 outfit changes, "
                "100 edited photos, 1-min teaser reel."},
    "Event Videography": {
        "fee": 18000,
        "info": "Event Videography - Rs. 18,000: birthday / engagement / corporate event, up to 5 hrs, "
                "1 videographer, 3-5 min highlight video."},
    "Portrait & Family Shoot": {
        "fee": 5000,
        "info": "Portrait & Family Shoot - Rs. 5,000: 1-hr studio or outdoor session, 30 edited photos, "
                "delivered in 7 days. Also covers maternity and newborn sessions."},
    "Product & Commercial Shoot": {
        "fee": 12000,
        "info": "Product & Commercial Shoot - Rs. 12,000: up to 15 products, white-background and "
                "lifestyle shots, 2-day delivery, 15-sec product reel add-on at Rs. 3,000."},
}

ADVANCE_PERCENT = 30

STUDIO_FAQS = {
    "hours": "Studio is open Monday to Saturday, 10:00 AM to 8:00 PM. Sundays by appointment, and "
             "all weddings and events are covered on any day of the week.",
    "advance": "A 30% advance locks your date. The balance is due on the day of the shoot.",
    "cancellation": "Free rescheduling up to 7 days before the shoot. Advance is non-refundable "
                    "within 7 days of the event but can be adjusted to a new date once.",
    "delivery": "Photos are delivered in 15-21 days, cinematic films in 30 days, and portraits in 7 days. "
                "Sneak-peek photos are shared within 48 hours of an event.",
    "travel": "No extra charge within the city. Outstation shoots: travel and stay are charged at actuals.",
    "payment": "We accept UPI, bank transfer, cards and cash.",
    "equipment": "We shoot with full-frame mirrorless cameras, 4K video, gimbals and a drone "
                 "(subject to local permissions).",
    "raw": "RAW files and unedited footage are not shared by default. Extra edited photos can be "
           "added at Rs. 100 per photo.",
}

faq_collection = None
try:
    os.makedirs(CHROMA_DIR, exist_ok=True)
    faq_collection = chromadb.PersistentClient(path=CHROMA_DIR).get_or_create_collection("studio_faq")
    faq_collection.upsert(ids=list(STUDIO_FAQS.keys()), documents=list(STUDIO_FAQS.values()))
except Exception:
    faq_collection = None

FIELDS = ["booking_id", "client_name", "service", "event_date", "event_time",
          "location", "fee", "advance"]


def _find_file(name: str) -> str:
    """Look for a file next to this script first, then in the parent OPC folder."""
    for folder in (HERE, os.path.dirname(HERE)):
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    return os.path.join(HERE, name)


sheet = None
try:
    sheet = gspread.service_account(filename=_find_file("credentials.json")) \
        .open_by_key(os.environ["SHEET_ID"]).sheet1
    if not sheet.get_all_values():  # empty sheet -> write the header row once
        sheet.append_row(FIELDS)
except Exception:
    log.warning("Google Sheets unavailable at startup; CSV only")


def save_booking_csv(booking: dict, path: str = BOOKINGS_CSV) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    is_new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(booking)


def save_booking(booking: dict) -> None:
    """Sheets is the main record; the CSV is always written as backup (and feeds check_availability)."""
    save_booking_csv(booking)
    try:
        if sheet is None:
            raise RuntimeError("Sheet not initialised")
        sheet.append_row([booking[k] for k in FIELDS])
        log.info("sheets: row added for %s", booking["client_name"])
    except Exception:
        log.exception("Sheets failed; booking is safe in the CSV backup")


def booked_dates(path: str = BOOKINGS_CSV) -> dict:
    result: dict = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                result.setdefault(row["event_date"], []).append(row["service"])
    return result


def send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = os.environ["GMAIL_ADDRESS"]
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
            server.send_message(msg)
        log.info("gmail: sent '%s'", subject)
    except Exception:
        log.exception("Email failed")

PACKAGE_KEYWORDS = {  # words a client might use for each package
    "Wedding Photography": ["wedding", "photo", "photograph", "album"],
    "Wedding Cinematic Film": ["wedding", "film", "video", "cinematic", "drone"],
    "Pre-Wedding Shoot": ["prewedding", "outdoor", "teaser", "couple"],
    "Event Videography": ["event", "birthday", "engagement", "corporate", "party", "video"],
    "Portrait & Family Shoot": ["portrait", "family", "maternity", "newborn", "kids"],
    "Product & Commercial Shoot": ["product", "commercial", "ecommerce", "catalog", "brand"],
}


def match_packages(text: str) -> list:
    """Return the best-matching package name(s) for free text like 'wedding video'."""
    text = text.lower().replace("pre-wedding", "prewedding").replace("pre wedding", "prewedding")
    tokens = re.findall(r"[a-z]+", text)
    scores = {name: sum(any(t.startswith(k) for t in tokens) for k in kws)
              for name, kws in PACKAGE_KEYWORDS.items()}
    best = max(scores.values())
    return [n for n, s in scores.items() if s == best] if best > 0 else []


@tool
def get_package_details(service_name: str) -> str:
    """Get price and inclusions of a studio package (wedding photo/film, pre-wedding, event video,
    portrait, product shoot)."""
    matches = match_packages(service_name)
    if matches:
        return " | ".join(PACKAGES[n]["info"] for n in matches) + \
            f" Advance to lock the date: {ADVANCE_PERCENT}%."
    return "Packages: " + "; ".join(f"{n} Rs. {p['fee']:,}" for n, p in PACKAGES.items())


@tool
def check_availability(event_date: str) -> str:
    """Check whether a date (YYYY-MM-DD) already has confirmed bookings at the studio."""
    taken = booked_dates().get(event_date.strip())
    if not taken:
        return f"{event_date} is open - no confirmed bookings yet."
    return f"{event_date} already has {len(taken)} confirmed booking(s): {', '.join(taken)}. " \
           "A second crew can be arranged for one more event."


@tool
def search_studio_faq(question: str) -> str:
    """Search studio policies: hours, advance, cancellation, delivery time, travel, payment, equipment."""
    if faq_collection is not None:
        try:
            return "\n".join(faq_collection.query(query_texts=[question], n_results=3)["documents"][0])
        except Exception:
            pass
    words = set(question.lower().split())
    scored = sorted(((sum(w in (k + " " + t).lower() for w in words), t)
                     for k, t in STUDIO_FAQS.items()), reverse=True)
    return "\n".join(t for _, t in scored[:3])
