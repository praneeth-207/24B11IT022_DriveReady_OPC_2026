import os
import csv
from datetime import datetime
from typing import Literal
from uuid import uuid4

from typing_extensions import TypedDict
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError
import chromadb
from langchain_groq import ChatGroq
from langchain.tools import tool
from langchain.agents import create_agent
from langgraph.graph import StateGraph, START, END

# --- Setup -------------------------------------------------------------
# pip install langchain langchain-groq chromadb python-dotenv
# .env file (same folder or a folder above):  GROQ_API_KEY=your_key
load_dotenv()

if not os.environ.get("GROQ_API_KEY"):
    raise SystemExit("Please set GROQ_API_KEY in your .env file.")

# gpt-oss-120b calls tools more reliably than gpt-oss-20b
llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0.2, max_retries=3)

# --- Data files ------------------------------------------------------------
# Three CSV files are created next to this script:
#   bookings.csv   - confirmed shoot bookings
#   customers.csv  - customer details from enquiries
#   feedback.csv   - customer feedback and ratings
FOLDER = os.path.dirname(os.path.abspath(__file__))
BOOKINGS_CSV = os.path.join(FOLDER, "bookings.csv")
CUSTOMERS_CSV = os.path.join(FOLDER, "customers.csv")
FEEDBACK_CSV = os.path.join(FOLDER, "feedback.csv")

FILES = {
    BOOKINGS_CSV: ["name", "event", "qty", "date", "location", "total"],
    CUSTOMERS_CSV: ["request_id", "created_at", "customer_name", "phone",
                    "event", "requirement", "preferred_date", "status"],
    FEEDBACK_CSV: ["created_at", "customer_name", "rating", "comment"],
}

for path, header in FILES.items():
    if not os.path.exists(path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(header)


def append_row(path, row):
    with open(path, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(row)


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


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

EventType = Literal[
    "wedding shoot", "pre-wedding shoot", "birthday shoot", "baby shoot",
    "corporate event", "product shoot", "drone shots",
]


class Booking(BaseModel):
    """A shoot booking taken from a customer's chat message."""
    name: str = Field(description="Customer's first name")
    event: EventType = Field(description="Package")
    qty: int = Field(description="How many shoots", ge=1)
    date: str = Field(description="Shoot date as the customer said it")
    location: str = Field(description="Where the shoot will happen, as the customer said it")


class CustomerEnquiry(BaseModel):
    """A customer's details and what they are looking for."""
    customer_name: str = Field(min_length=2)
    phone: str = Field(pattern=r"^[0-9+\-\s()]{8,16}$")
    event: EventType
    requirement: str = Field(min_length=5)
    preferred_date: str = "Not specified"


class Feedback(BaseModel):
    """A customer's feedback about the studio."""
    customer_name: str = Field(min_length=2)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=3)


# --- Tools (Days 4 and 5) --------------------------------------------------------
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
    except ValidationError as e:
        return f"Could not save the booking: {e}. Ask the customer to correct it."
    total = PACKAGES[booking.event] * booking.qty
    append_row(BOOKINGS_CSV, [booking.name, booking.event, booking.qty,
                              booking.date, booking.location, total])
    return (f"Saved: {booking.qty} x {booking.event} for {booking.name} "
            f"on {booking.date} at {booking.location}, Rs {total}.")


@tool
def log_customer_enquiry(
    customer_name: str,
    phone: str,
    event: str,
    requirement: str,
    customer_confirmed: bool,
    preferred_date: str = "Not specified",
) -> str:
    """Save a customer's details and enquiry to the customers file.

    Use only after collecting the customer's name, phone number, package and
    requirement, and after the customer has explicitly confirmed the details.
    """
    if not customer_confirmed:
        return "Not saved. Ask the customer to confirm the enquiry details first."

    try:
        enquiry = CustomerEnquiry(
            customer_name=customer_name.strip(),
            phone=phone.strip(),
            event=event.lower().strip(),
            requirement=requirement.strip(),
            preferred_date=preferred_date.strip(),
        )
    except ValidationError as e:
        return f"Validation failed. Ask the customer to correct the details: {e}"

    request_id = "ST-" + uuid4().hex[:8].upper()
    status = "Pending studio confirmation"
    append_row(CUSTOMERS_CSV, [request_id, now_text(), enquiry.customer_name, enquiry.phone,
                               enquiry.event, enquiry.requirement, enquiry.preferred_date, status])
    return (f"Enquiry {request_id} saved. Status: {status}. "
            "This is not a confirmed booking.")


@tool
def log_feedback(customer_name: str, rating: int, comment: str) -> str:
    """Save a customer's feedback to the feedback file.

    Use when a customer shares feedback about the studio. You need their name,
    a rating from 1 to 5 and a short comment; ask if any is missing.
    """
    try:
        feedback = Feedback(customer_name=customer_name.strip(), rating=rating,
                            comment=comment.strip())
    except ValidationError as e:
        return f"Could not save feedback: {e}. Ask the customer to correct it."

    append_row(FEEDBACK_CSV, [now_text(), feedback.customer_name, feedback.rating, feedback.comment])
    return f"Feedback saved: {feedback.rating}/5 from {feedback.customer_name}."


# --- Knowledge base in ChromaDB (Day 5) ---------------------------------------
# Sample knowledge for this project. Each entry is one chunk.
STUDIO_KNOWLEDGE = {
    "packages": "The studio offers wedding shoots, pre-wedding shoots, birthday shoots, baby shoots, corporate events, product shoots and drone shots. Use get_price for actual prices.",
    "booking_notice": "Bookings need at least 7 days' notice. Use log_booking to save a confirmed booking.",
    "how_to_book": "To book, the customer gives their name, the package, how many shoots, the date and the location.",
    "enquiry": "To save an enquiry, collect the customer's name, phone number, package and requirement, and get the customer's confirmation first.",
    "feedback": "Customers can share feedback with a rating from 1 to 5 and a comment. Feedback is saved for the owner to review.",
    "delivery": "Photos are delivered as an online gallery. Delivery dates must be confirmed with the owner and are never promised in chat.",
    "wedding": "Wedding shoots cover the ceremonies and events of the wedding day. Coverage hours and team size must be confirmed with the owner.",
    "pre_wedding": "Pre-wedding shoots are planned around a location and theme chosen with the customer. Details are confirmed with the owner.",
    "baby_shoot": "Baby shoots are best planned when the baby is rested and fed. Parents can bring favourite props or outfits. Safety of the baby comes first.",
    "birthday": "Birthday shoots can cover the cake cutting, decorations and guests. Duration and add-ons are confirmed with the owner.",
    "corporate": "Corporate event shoots cover conferences, launches and team events. Requirements are confirmed with the owner.",
    "product": "Product shoots are for catalogues, online stores and advertising. The number of products is confirmed with the owner.",
    "drone": "Drone shots add aerial views of outdoor locations. They depend on weather and local flying permissions.",
    "outfits": "For photo shoots, plain or coordinated outfits usually look better than busy patterns. Comfortable clothing helps customers relax.",
    "weather": "Outdoor shoots depend on the weather. Rescheduling is confirmed with the owner.",
    "payment": "Payment terms and advance amounts must be confirmed with the owner.",
    "cancellation": "Cancellation and rescheduling terms must be confirmed with the owner.",
    "albums": "Printed albums and video editing add-ons are not listed. Ask the owner whether they are available.",
}

chunk_ids = list(STUDIO_KNOWLEDGE.keys())
chunks = list(STUDIO_KNOWLEDGE.values())

# In-memory database. The first run downloads a small embedding model,
# so the first query can take a little while.
chroma_client = chromadb.Client()
studio_db = chroma_client.get_or_create_collection(name="studio_knowledge")
studio_db.upsert(ids=chunk_ids, documents=chunks)

print("Knowledge stored:", studio_db.count())


@tool
def search_studio_knowledge(question: str) -> str:
    """Search the studio's knowledge about packages, booking, delivery,
    preparation tips and policies."""
    results = studio_db.query(query_texts=[question], n_results=3)

    documents = results["documents"][0]
    distances = results["distances"][0]

    if not documents:
        return "No relevant information found. Please check with the owner."

    return "\n".join(
        f"Information: {doc} (distance: {distance:.3f})"
        for doc, distance in zip(documents, distances)
    )


# =============================================================================
# DAY 6: a LangGraph workflow that routes each message to a specialist agent
# =============================================================================

# --- State: the data that moves through the graph -------------------------------
class StudioState(TypedDict):
    message: str
    intent: Literal["booking", "feedback", "faq", "other"]
    reply: str


# --- Classifier: decides what the customer wants --------------------------------
class StudioIntent(BaseModel):
    intent: Literal["booking", "feedback", "faq", "other"] = Field(
        description=(
            "booking = prices, packages, opening hours, booking a shoot, or leaving "
            "contact details for an enquiry. "
            "Examples: How much is a baby shoot? I want to book a wedding shoot. "
            "feedback = a review, rating, compliment or complaint about a past shoot. "
            "Examples: 5 stars, the photos were lovely. I was not happy with the delay. "
            "faq = general questions about how shoots work, preparation, outfits, "
            "delivery, payment, weather or studio policies. "
            "Examples: What should I wear? How will I get my photos? "
            "other = greetings or unrelated messages."
        )
    )


classifier = llm.with_structured_output(StudioIntent)

# --- Specialist agents ----------------------------------------------------------
FAQ_PROMPT = """
You are the information assistant for a photography and videography studio.

Use search_studio_knowledge for information about shoots, preparation,
delivery, payment and studio policies.
Use get_price for prices and is_open for opening hours.

Never guess prices, policies or availability.
If the knowledge is unavailable, say "I'll check with the owner."
Never promise a delivery date. Do not save bookings, enquiries or feedback.
Keep answers clear and under 60 words.
"""

BOOKING_PROMPT = """
You are the booking assistant for a photography and videography studio.

Help customers with packages, prices, opening hours, bookings and enquiries.
Use get_price for prices and is_open for timings; never guess them.
Use search_studio_knowledge for information about shoots and policies.
Bookings need 7 days' notice. Never promise a delivery date or confirm that a date is free.

To save an enquiry (log_customer_enquiry) you need the customer's name, phone number
and package. The requirement is whatever the customer said they want, so do not ask for
extra details.
To save a booking (log_booking) you need name, package, quantity, date and location.
Ask only for what is missing.

If the customer gives the details and clearly asks you to save or book in the same
message, that counts as their confirmation: save it (customer_confirmed=True), then tell
them. Otherwise read the details back and ask for confirmation first.
A saved enquiry is pending studio confirmation and is not a confirmed booking.
Keep answers under 60 words.
"""

FEEDBACK_PROMPT = """
You are the feedback assistant for a photography and videography studio.

You need the customer's name, a rating from 1 to 5 and a comment.
If all three are given, call log_feedback straight away, then thank the customer.
If something is missing, ask for it.
For a complaint, apologise politely and say the owner will review it.
Do not promise refunds, discounts or other actions.
Keep answers under 40 words.
"""

faq_agent = create_agent(
    model=llm,
    tools=[search_studio_knowledge, get_price, is_open],
    system_prompt=FAQ_PROMPT
)

booking_agent = create_agent(
    model=llm,
    tools=[get_price, is_open, search_studio_knowledge, log_booking, log_customer_enquiry],
    system_prompt=BOOKING_PROMPT
)

feedback_agent = create_agent(
    model=llm,
    tools=[log_feedback],
    system_prompt=FEEDBACK_PROMPT
)


def ask_agent(agent, message: str) -> str:
    for attempt in range(3):  # retry, because a tool call can fail at random
        try:
            result = agent.invoke({
                "messages": [{"role": "user", "content": message}]
            })
            return result["messages"][-1].content
        except Exception as e:
            print(f"Agent error (attempt {attempt + 1}/3):", e)
    return "Sorry, I'm a little busy. Please try again in a minute."


OTHER_REPLY = (
    "Welcome! I can help with shoot packages and prices, bookings, "
    "feedback, and questions about our photography and videography services."
)


# --- Way 1: routing with plain Python if/elif -------------------------------------
def handle_with_python_router(message: str) -> str:
    intent = classifier.invoke(message).intent

    if intent == "booking":
        return ask_agent(booking_agent, message)
    elif intent == "feedback":
        return ask_agent(feedback_agent, message)
    elif intent == "faq":
        return ask_agent(faq_agent, message)
    else:
        return OTHER_REPLY


# --- Way 2: routing with a LangGraph StateGraph -------------------------------------
# Each node takes the state and returns only the parts it changes.
def classify_node(state: StudioState) -> dict:
    result = classifier.invoke(state["message"])
    return {"intent": result.intent}


def booking_node(state: StudioState) -> dict:
    return {"reply": ask_agent(booking_agent, state["message"])}


def feedback_node(state: StudioState) -> dict:
    return {"reply": ask_agent(feedback_agent, state["message"])}


def faq_node(state: StudioState) -> dict:
    return {"reply": ask_agent(faq_agent, state["message"])}


def other_node(state: StudioState) -> dict:
    return {"reply": OTHER_REPLY}


def route_next(state: StudioState) -> str:
    # The returned text picks which node runs next
    return state["intent"]


builder = StateGraph(StudioState)

builder.add_node("classify", classify_node)
builder.add_node("booking", booking_node)
builder.add_node("feedback", feedback_node)
builder.add_node("faq", faq_node)
builder.add_node("other", other_node)

builder.add_edge(START, "classify")

builder.add_conditional_edges(
    "classify",
    route_next,
    {
        "booking": "booking",
        "feedback": "feedback",
        "faq": "faq",
        "other": "other"
    }
)

builder.add_edge("booking", END)
builder.add_edge("feedback", END)
builder.add_edge("faq", END)
builder.add_edge("other", END)

graph = builder.compile()

print("\n=== Graph (Mermaid diagram text) ===")
print("Paste this into https://mermaid.live to see the picture.")
print(graph.get_graph().draw_mermaid())

# --- Tests ---------------------------------------------------------------------------
print("=== Python router ===")
print(handle_with_python_router("How much is a baby shoot for 2 children?"))

tests = [
    "How much is a baby shoot for 2 children?",
    "I'm Ravi, my phone is 9876543210. I want a wedding shoot in March. Please save my enquiry.",
    "I'm Priya. I want to leave feedback: 5 stars, the baby shoot photos were lovely.",
    "What should I wear for a shoot?",
    "Good morning!"
]

print("\n=== LangGraph, step by step ===")
for message in tests:
    print("\nCustomer:", message)

    for step in graph.stream(
        {"message": message},
        stream_mode="updates"
    ):
        print(step)

result = graph.invoke({
    "message": "How will I get my photos after the shoot?"
})

print("\n=== Full result ===")
print("Intent:", result["intent"])
print("Studio:", result["reply"])

# --- Show what was saved ---------------------------------------------------------------
for path in (BOOKINGS_CSV, CUSTOMERS_CSV, FEEDBACK_CSV):
    print(f"\n--- {os.path.basename(path)} ---")
    with open(path, encoding="utf-8") as f:
        print(f.read())