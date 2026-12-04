"""
OPC Day-9: Capstone - Photography & Videography Studio on Telegram + Google Sheets + Gmail

Same Day-8 workforce (supervisor, reception, marketing, owner_approval, operations, decline).
Only the "adapters" are new:
    Telegram  -> front door for clients AND the owner (Approve / Decline buttons)
    Sheets    -> confirmed bookings (local CSV is always written too, as backup + availability data)
    Gmail     -> receipt emailed to the owner

Run (from the Day-9 folder, inside your virtual environment):
    pip install langchain langchain-groq langgraph chromadb python-dotenv pydantic groq \
                python-telegram-bot gspread
    python Task.py

.env (this folder, or the parent OPC folder):
    GROQ_API_KEY=...            TELEGRAM_BOT_TOKEN=...      OWNER_CHAT_ID=...   (send /myid to the bot)
    SHEET_ID=...                GMAIL_ADDRESS=...           GMAIL_APP_PASSWORD=...   OWNER_EMAIL=...
Also place Google service-account key as credentials.json next to this file (or in OPC/).
"""

import asyncio
import csv
import json
import logging
import os
import random
import re
import smtplib
import uuid
from datetime import date
from email.message import EmailMessage
from typing import Literal, Optional

import chromadb
import gspread
from dotenv import find_dotenv, load_dotenv
from groq import Groq
from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes,
                          MessageHandler, filters)
from typing_extensions import TypedDict

# ----------------------------------------------------------------------------
# 1. Configuration + LLM
# ----------------------------------------------------------------------------
load_dotenv(find_dotenv())

STUDIO_NAME = "Lens & Light Studio"  # change to your own studio name
HERE = os.path.dirname(os.path.abspath(__file__))
BOOKINGS_CSV = os.path.join(HERE, "data", "bookings.csv")
CHROMA_DIR = os.path.join(HERE, "data", "chroma")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(os.path.join(HERE, "team.log"), encoding="utf-8"),
                              logging.StreamHandler()])
logging.getLogger("httpx").setLevel(logging.WARNING)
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

# ----------------------------------------------------------------------------
# 2. Studio data
# ----------------------------------------------------------------------------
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

# ----------------------------------------------------------------------------
# 3. Adapters: Google Sheets, CSV backup, Gmail
# ----------------------------------------------------------------------------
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


# ----------------------------------------------------------------------------
# 4. Tools
# ----------------------------------------------------------------------------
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


# ----------------------------------------------------------------------------
# 5. Agents (nodes)
# ----------------------------------------------------------------------------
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


# ----------------------------------------------------------------------------
# 6. Supervisor + graph (identical logic to Day 8)
# ----------------------------------------------------------------------------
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
    if "approved" in state:
        nxt, why = "FINISH", "booking handled"
    elif "marketing" in done:
        nxt, why = "FINISH", "post drafted"
    elif "reception" in done and state.get("booking"):
        nxt, why = "operations", "complete booking needs owner approval"
    elif "reception" in done:
        nxt, why = "FINISH", "client answered"
    else:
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
    "operations": "owner_approval",
    "FINISH": END,
})
builder.add_conditional_edges("owner_approval", after_approval,
                              {"operations": "operations", "decline": "decline"})
for name in ["reception", "marketing", "operations", "decline"]:
    builder.add_edge(name, "supervisor")

graph = builder.compile(checkpointer=InMemorySaver())


# ----------------------------------------------------------------------------
# 7. Telegram bot (the new front door)
# ----------------------------------------------------------------------------
OWNER_CHAT_ID = int(os.environ.get("OWNER_CHAT_ID") or 0)
pending: dict = {}  # thread_id -> client's chat id, waiting for the owner's button press


def run_team(payload, tid: str):
    config = {"configurable": {"thread_id": tid}, "recursion_limit": 15}
    return graph.invoke(payload, config)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        f"Hi! I'm the {STUDIO_NAME} assistant. Ask about our wedding, pre-wedding, event video, "
        "portrait or product shoot packages, check a date, or book a shoot.")


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Your chat id is {update.effective_chat.id}")


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    is_owner = OWNER_CHAT_ID != 0 and chat_id == OWNER_CHAT_ID
    text = update.message.text.strip()
    if text.lower().startswith("owner:"):  # spoof defence: strip the prefix from everyone ...
        text = text[6:].strip()
    if is_owner:                           # ... and re-add it only for the real owner
        text = "Owner: " + text
    tid = str(uuid.uuid4())
    log.info("telegram: new request from %s", "owner" if is_owner else "client")
    try:
        result = await asyncio.to_thread(run_team, {"message": text, "done": []}, tid)
    except GraphRecursionError:
        await update.message.reply_text("That took longer than expected. Our team will contact you personally.")
        return
    except Exception:
        log.exception("team error")
        await update.message.reply_text("Sorry, something went wrong. Please try again in a minute.")
        return

    if "__interrupt__" in result and OWNER_CHAT_ID:
        b = result["__interrupt__"][0].value["booking"]
        pending[tid] = chat_id
        buttons = InlineKeyboardMarkup([[
            InlineKeyboardButton("Approve", callback_data=f"yes|{tid}"),
            InlineKeyboardButton("Decline", callback_data=f"no|{tid}"),
        ]])
        await context.bot.send_message(
            OWNER_CHAT_ID,
            f"New booking request\n{b['client_name']} - {b['service']}\n"
            f"{b['event_date']} at {b['event_time']}, {b['location']}\n"
            f"Package Rs. {b['fee']:,} (advance Rs. {b['advance']:,})",
            reply_markup=buttons)
    await update.message.reply_text(result.get("reply", "Thanks! Our team will get back to you."))


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if query.from_user.id != OWNER_CHAT_ID:  # only the owner may approve
        return
    answer, tid = query.data.split("|")
    client = pending.pop(tid, None)
    if client is None:
        await query.edit_message_text("Already handled.")
        return
    result = await asyncio.to_thread(run_team, Command(resume=answer), tid)
    await query.edit_message_text(query.message.text + ("\n\nApproved" if answer == "yes" else "\n\nDeclined"))
    await context.bot.send_message(client, result["reply"])


def main() -> None:
    app = (Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"])
           .connect_timeout(30).read_timeout(30).write_timeout(30).build())
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    print(f"{STUDIO_NAME} bot running (model: {chosen_model}). Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES, bootstrap_retries=3)


if __name__ == "__main__":
    main()
