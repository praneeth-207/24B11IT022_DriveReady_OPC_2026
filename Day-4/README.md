# Photography & Videography Studio Booking Agent (Agentic AI – Day 4)

A Python script that builds a booking agent for a photography and videography studio with LangChain and the Groq API. The agent can use tools to look up prices, check opening hours and save confirmed bookings to a file.

## What it does

1. **Tools** – Three functions marked with `@tool`, which the agent can choose to call:
   - `get_price(package, qty)` – returns the total price from the `PACKAGES` dictionary.
   - `is_open(day)` – returns the studio's opening hours for a day of the week.
   - `log_booking(name, event, qty, date, location)` – saves a confirmed booking as a new row in `bookings.csv`.
2. **Validation with Pydantic** – The `Booking` model checks every booking before it is saved: the package must be one of the allowed values, and the quantity must be at least 1. If something is wrong, the tool returns an error message and the agent asks the customer to correct it.
3. **Agent** – `create_agent` connects the model, the three tools and a system prompt. The prompt tells the agent to always use the tools for prices and timings instead of guessing, to collect all details before saving, and to read the booking back with the total.
4. **Memory** – The `chat()` function keeps the whole message list from each run, including tool calls and results, so the agent remembers earlier turns.
5. **Full trace** – At the end, `pretty_print()` shows each step: the question, the tool calls, the tool results and the final answers.

## Bookings file

The original Day 4 notebook saved orders to a Google Sheet. This version saves them to `bookings.csv`, which is created next to `Task.py` the first time you run it. It has these columns:

```
name,event,qty,date,location,total
```

Open it after running to see the saved booking.

## Requirements

- Python 3.9+
- A [Groq API key](https://console.groq.com/keys)
- Packages: `langchain`, `langchain-groq`, `python-dotenv` (`pydantic` is installed with LangChain)

## Setup

```bash
python -m pip install langchain langchain-groq python-dotenv
```

Create a `.env` file in the same folder as the script or in a folder above it, with one line (no quotes or spaces around the `=`):

```
GROQ_API_KEY=your_key
```

Add `.env` to your `.gitignore` so your key is never committed.

## Usage

```bash
python Task.py
```

The script sends two sample messages:

```
Are you open on Sunday? How much are 2 baby shoots?
I'm Ravi. Please book 2 baby shoots for 24 Dec at my home in Rajahmundry.
```

The first should use `is_open` and `get_price`. The second should use `log_booking` and add a row to `bookings.csv`.

## Customizing

- **Change packages and prices:** edit the `PACKAGES` dictionary, and the allowed values in the `Booking` model to match.
- **Change opening hours:** edit the `HOURS` dictionary.
- **Change the agent's behavior:** edit the `SYSTEM` prompt.
- **Try other messages:** change the text in the two `chat(...)` calls at the bottom.
- **Change the model:** edit the `ChatGroq(...)` line.

## Project files

| File | Description |
|------|-------------|
| `Task.py` | Day 4 agent script |
| `bookings.csv` | Created automatically; holds saved bookings |
| `.env` | Holds `GROQ_API_KEY` (not committed) |
| `.gitignore` | Keeps `.env` out of git |
| `README.md` | This file |

## Notes

- Never commit your API key to version control.
- Model answers and tool choices vary a little between runs.
- The script uses `openai/gpt-oss-120b` because the smaller `gpt-oss-20b` sometimes produces a broken tool name and the API rejects the call. `chat()` also retries up to 3 times if a call fails.
- Prices, hours and services are sample details for this project, not a real studio's.