# Photography & Videography Studio Assistant: Routing with LangGraph (Agentic AI – Day 6)

A Python script that adds a **router** to the Day 5 assistant. Instead of one agent doing everything, the script first works out what the customer wants, then sends the message to a specialist agent. It uses LangGraph, LangChain and the Groq API.

## What it does

1. **Classifier** – A small Pydantic model, `StudioIntent`, is used with `llm.with_structured_output(...)` so the model must answer with exactly one intent:
   - `booking`: prices, packages, opening hours, booking a shoot, or leaving contact details for an enquiry.
   - `feedback`: a review, rating, compliment or complaint about a past shoot.
   - `faq`: general questions about preparation, outfits, delivery, payment, weather or policies.
   - `other`: greetings or unrelated messages.
2. **Three specialist agents**, each with its own prompt and only the tools it needs:
   - **FAQ agent:** `search_studio_knowledge`, `get_price`, `is_open`. It cannot save anything.
   - **Booking agent:** the FAQ tools plus `log_booking` and `log_customer_enquiry`.
   - **Feedback agent:** only `log_feedback`.
3. **Two ways to route** – First with plain Python `if / elif` (`handle_with_python_router`), then with a LangGraph `StateGraph`. Both do the same job, but the graph is easier to extend, draw and inspect.
4. **The graph** – The shared state holds `message`, `intent` and `reply`. Each node gets the state and returns only what it changes. The flow is:

```
START -> classify -> (booking | feedback | faq | other) -> END
```

   `add_conditional_edges` reads the `intent` and picks the next node.
5. **Streaming** – `graph.stream(..., stream_mode="updates")` prints each step as it runs, so you can see the classification and then the reply.
6. **Day 4 and Day 5 parts, kept** – The tools, the CSV files and the ChromaDB knowledge base are the same as Day 5.

## Files created

All three are created next to `Task.py` the first time you run it:

| File | Columns |
|------|---------|
| `bookings.csv` | name, event, qty, date, location, total |
| `customers.csv` | request_id, created_at, customer_name, phone, event, requirement, preferred_date, status |
| `feedback.csv` | created_at, customer_name, rating, comment |

Running the script again adds new rows and does not overwrite old ones. Delete the files to start fresh.

## Requirements

- Python 3.9+ (use Python 3.12 or 3.13 if `chromadb` fails to install on a very new Python)
- A [Groq API key](https://console.groq.com/keys)
- Packages: `langchain`, `langchain-groq`, `chromadb`, `python-dotenv` (`langgraph` and `pydantic` are installed with LangChain)

## Setup

```bash
python -m pip install langchain langchain-groq chromadb python-dotenv
```

Create a `.env` file in the same folder as the script or in a folder above it, with one line (no quotes or spaces around the `=`):

```
GROQ_API_KEY=your_key
```

Add `.env` to your `.gitignore` so your key is never committed. Also add `customers.csv` and `feedback.csv`, because they hold customer details.

## Usage

```bash
python Task.py
```

The first run downloads a small embedding model for ChromaDB, so it needs an internet connection and the first search can take a little while.

## Test messages

```
How much is a baby shoot for 2 children?
I'm Ravi, my phone is 9876543210. I want a wedding shoot in March. Please save my enquiry.
I'm Priya. I want to leave feedback: 5 stars, the baby shoot photos were lovely.
What should I wear for a shoot?
Good morning!
```

Expected routing: `booking`, `booking`, `feedback`, `faq`, `other`. The enquiry should appear in `customers.csv` and the feedback in `feedback.csv`. At the end, the script prints the contents of all three files.

## Limitation

Each message is routed and answered on its own, with no memory between messages (this is how the Day 6 notebook works too). That is why the test messages give all the details and the save request in one message. In a real chat, a follow-up like "Yes, confirm" would need the earlier messages, for example by adding the Day 5 memory (`InMemorySaver` and `thread_id`).

## Customizing

- **Add an intent:** add it to the `Literal` lists and the description in `StudioIntent`, create a new agent and node, and add it to `add_conditional_edges`.
- **Change what an agent can do:** edit its prompt or its `tools` list.
- **Change packages, prices and hours:** edit `PACKAGES` and `HOURS`.
- **Change the knowledge:** edit the `STUDIO_KNOWLEDGE` dictionary.
- **See the graph as a picture:** paste the Mermaid text that the script prints into https://mermaid.live.

## Project files

| File | Description |
|------|-------------|
| `Task.py` | Day 6 script |
| `bookings.csv` | Created automatically; holds saved bookings |
| `customers.csv` | Created automatically; holds customer details |
| `feedback.csv` | Created automatically; holds feedback |
| `.env` | Holds `GROQ_API_KEY` (not committed) |
| `.gitignore` | Keeps `.env` and customer data out of git |
| `README.md` | This file |

## Notes

- The ChromaDB database is kept in RAM and rebuilt each time you run the script. Only the CSV files are permanent.
- Never commit your API key or customer data to version control.
- Model answers, routing and tool choices vary a little between runs.
- The knowledge, prices, hours and services are sample details for this project, not a real studio's.