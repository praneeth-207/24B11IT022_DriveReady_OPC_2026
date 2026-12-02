# Photography & Videography Studio Chatbot (Agentic AI – Day 2)

A command-line chatbot for a photography and videography studio, built with the OpenAI Python client pointed at the Groq API. It remembers the conversation, answers package and price questions, and collects booking details.

## What it does

- **Studio assistant** – Chats with customers using the `openai/gpt-oss-120b` model, guided by a structured system prompt:
  - **ROLE:** friendly assistant for a photography and videography studio.
  - **FACTS:** the package list with starting prices (in rupees), 7 days' booking notice, and photos delivered as an online gallery.
  - **RULES:** never promise a delivery date or confirm a date is free; say "I'll check with the owner" for anything not in the facts; remember the customer's name and event details; collect name, event type, date, location and number of hours to book.
  - **FORMAT:** under 50 words, friendly, in English or Telugu to match the customer.
- **Chat history** – Keeps the conversation and sends the system prompt plus the last 8 messages on each turn, so the bot remembers earlier details.
- **Quick price command** – Typing `price <package>` (for example `price wedding shoot`) returns the price straight from the `PACKAGES` dictionary using the `get_price()` function, without calling the AI. A small decorator logs each call.
- **Error handling** – Handles rate limits, connection problems and other API errors with friendly messages instead of crashing.

## Sample packages

| Package | Starting price (Rs) |
|---------|---------------------|
| Wedding shoot | 60,000 |
| Pre-wedding shoot | 25,000 |
| Birthday shoot | 8,000 |
| Baby shoot | 6,000 |
| Corporate event | 15,000 |
| Product shoot | 5,000 |
| Drone shots | 4,000 |

These packages and prices are sample data made up for this project. Edit the `PACKAGES` dictionary to change them.

## Requirements

- Python 3.9+
- A [Groq API key](https://console.groq.com/keys)
- Packages: `openai`, `python-dotenv`

## Setup

```bash
python -m pip install openai python-dotenv
```

Create a `.env` file in the same folder as the script, with one line (no quotes or spaces around the `=`):

```
GROQ_API_KEY=your_key
```

Add `.env` to your `.gitignore` so your key is never committed.

## Usage

```bash
python Task.py
```

Type your messages at the `You:` prompt. Type `bye`, `exit` or `quit` to leave.

## Example conversation

```
You: Hi, I'm Ravi. What packages do you have?
You: How much is a baby shoot?
You: I want to book a wedding shoot
You: What was my name?
You: price wedding shoot
You: bye
```

The fourth message checks that the chat history works: the bot should remember the name you gave in the first message.

## Customizing

- **Change packages and prices:** edit the `PACKAGES` dictionary.
- **Change the bot's behavior:** edit the `SYSTEM` prompt (role, facts, rules, format).
- **Change how much it remembers:** edit `MAX_TURNS`.
- **Change the model:** edit `MODEL`. Any chat model available on Groq will work.

## Project files

| File | Description |
|------|-------------|
| `Task.py` | Day 2 chatbot |
| `.env` | Holds `GROQ_API_KEY` (not committed) |
| `.gitignore` | Keeps `.env` out of git |
| `README.md` | This file |

## Notes

- Never commit your API key to version control.
- Prices and services are sample details for this project, not a real studio's.