import os
import json
import functools

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError, APIConnectionError, APIError

# --- Setup -------------------------------------------------------------
# pip install openai python-dotenv
# .env file (same folder):  GROQ_API_KEY=your_key
load_dotenv()

api_key = os.environ.get("GROQ_API_KEY")
if not api_key:
    raise SystemExit("Please set GROQ_API_KEY in your .env file.")

client = OpenAI(
    api_key=api_key,
    base_url="https://api.groq.com/openai/v1",  # send requests to Groq, not OpenAI
)

MODEL = "openai/gpt-oss-120b"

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

SYSTEM = f"""ROLE:   You are the friendly assistant for a photography and videography studio.
FACTS:  Packages with starting prices in rupees: {json.dumps(PACKAGES)}
        Bookings need at least 7 days' notice. Photos are delivered as an online gallery.
RULES:  Never promise a delivery date or confirm a date is free.
        If it isn't in FACTS, say "I'll check with the owner."
        Remember the customer's name and the event details during the chat.
        To book, collect: name, event type, date, location, number of hours.
FORMAT: Under 50 words, friendly, English or Telugu matching the customer."""


# --- Helpers -----------------------------------------------------------
def log_call(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        result = func(*args, **kwargs)
        print(f"   [log] {func.__name__}{args} -> {result!r}")
        return result
    return wrapper


@log_call
def get_price(package: str, qty: int = 1):
    """Return the total price in rupees for qty of a package, or None if not offered."""
    price = PACKAGES.get(package.lower().strip())
    return None if price is None else price * qty


# --- Chat --------------------------------------------------------------
history = [{"role": "system", "content": SYSTEM}]
MAX_TURNS = 8


def chat(user_text: str) -> str:
    history.append({"role": "user", "content": user_text})
    recent = [history[0]] + history[1:][-MAX_TURNS:]
    try:
        response = client.chat.completions.create(
            model=MODEL, messages=recent, temperature=0.3
        )
        reply = response.choices[0].message.content
    except RateLimitError:
        reply = "We're a little busy. Please try again in a minute."
    except APIConnectionError:
        reply = "I can't reach the server right now. Please try again shortly."
    except APIError as e:
        reply = f"Something went wrong ({e.__class__.__name__}). Please try again."
    history.append({"role": "assistant", "content": reply})
    return reply


def main():
    print("Photography & videography bot (type 'bye' to exit, or 'price <package>' for a quick price)")
    while True:
        try:
            text = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print("\nBot: Thank you for visiting!")
            break
        cleaned = text.lower().strip()
        if cleaned in ("bye", "exit", "quit"):
            print("Bot: Thank you for visiting!")
            break
        if not cleaned:
            continue
        if cleaned.startswith("price "):
            total = get_price(cleaned[len("price "):])
            if total is None:
                print("Bot: That package isn't on our list. I'll check with the owner.")
            else:
                print(f"Bot: Starting price is Rs {total}.")
            continue
        print("Bot:", chat(text))


if __name__ == "__main__":
    main()