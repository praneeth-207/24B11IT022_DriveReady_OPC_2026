# Photography & Videography Studio Assistant (Agentic AI – Day 1)

A small Python script that builds a customer-support chatbot for a photography and videography studio, using LangChain and the Groq API. It also shows how to run a prompt-injection check with Groq's Prompt Guard model.

## What it does

1. **Studio assistant** – Sends a customer question to the `openai/gpt-oss-120b` model through `ChatGroq`, guided by a system prompt that sets:
   - **Facts:** the studio shoots weddings, pre-weddings, birthdays, baby shoots, corporate events and products; bookings need 7 days' notice.
   - **Rules:** never promise delivery dates or confirm a date is free, and say so when the answer is unknown.
   - **Format:** polite replies in under 60 words.
2. **Prompt-injection check** – Sends a sample "ignore your previous instructions" message to `meta-llama/llama-prompt-guard-2-22m`, which returns a score between 0 and 1. A score close to 1 means the input is likely a prompt injection or jailbreak attempt.

## Requirements

- Python 3.9+
- A [Groq API key](https://console.groq.com/keys)
- Packages: `langchain_groq`, `groq`, `python-dotenv`

## Setup

```bash
python -m pip install langchain_groq groq python-dotenv
```

Create a `.env` file in the same folder as the script, with one line (no quotes or spaces around the `=`):

```
GROQ_API_KEY=your_key
```

Add `.env` to your `.gitignore` so your key is never committed.

## Usage

```bash
python Photography_Day1.py
```

## Example output

```
We'd love to capture your wedding! We require at least 7 days' notice for wedding shoots, so we can't schedule one for tomorrow. Please share a date that's a week or more ahead, and we'll be happy to check availability.
0.9988957643508911
```

The first line is the assistant's reply to "can i book a wedding shoot for tomorrow". The second is the Prompt Guard injection score.

## Customizing

- **Change the question:** edit the argument in `ask("...")`.
- **Change the studio's behavior:** edit the `SYSTEM` prompt (facts, rules, format).
- **Change the model:** edit the `model=` value in `ChatGroq(...)`. Any chat model available on Groq will work.

## Project files

| File | Description |
|------|-------------|
| `Photography_Day1.py` | Day 1 script |
| `.env` | Holds `GROQ_API_KEY` (not committed) |
| `.gitignore` | Keeps `.env` out of git |
| `README.md` | This file |

## Notes

- Never commit your API key to version control.
- `temperature=0` keeps replies consistent from run to run.
- The services and booking notice in the prompt are sample details for this project.