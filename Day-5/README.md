# Photography & Videography Studio Assistant: Customer Data, Feedback, Knowledge Search and Memory (Agentic AI – Day 5)

A Python script that extends the Day 4 booking agent with a searchable knowledge base (ChromaDB), separate memory for each customer (LangGraph), and tools that **store customer details and feedback** in files. It uses LangChain and the Groq API.

## What it does

1. **Stores customer data** – The `log_customer_enquiry` tool saves a customer's name, phone number, package, requirement and preferred date to `customers.csv`. It first checks the details with a Pydantic model (for example, the phone number format) and only saves after the customer explicitly confirms. Each enquiry gets a request ID and a timestamp, and its status is "Pending studio confirmation", so it is never presented as a confirmed booking.
2. **Stores feedback** – The `log_feedback` tool saves the customer's name, a rating from 1 to 5 and a comment to `feedback.csv`, with a timestamp.
3. **Stores bookings** – `log_booking` (from Day 4) saves confirmed bookings to `bookings.csv`.
4. **Other Day 4 tools, kept** – `get_price` and `is_open` look up prices and opening hours.
5. **Knowledge base in ChromaDB** – A dictionary of short knowledge chunks (packages, booking notice, delivery, preparation tips, policies) is stored in a ChromaDB collection. ChromaDB turns each chunk into numbers (an embedding), so it can find the chunks closest in meaning to a question.
6. **`search_studio_knowledge` tool** – Retrieves the three most relevant chunks with a distance score for each (a smaller distance means a closer match). The agent says "I'll check with the owner" when they don't cover the question.
7. **Memory per customer** – `InMemorySaver` is attached to the agent as a `checkpointer`. Each customer chats under a `thread_id` and has their own history. `customer_001` remembers earlier messages, and `customer_002` knows nothing about `customer_001`.
8. **Test run** – The script runs conversations that cover memory, an unknown question, saving an enquiry, saving feedback, and direct knowledge searches. At the end it prints the contents of the three CSV files.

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

## Example conversations

```
customer_001: I'm planning a baby shoot. What should I know?
customer_001: How much would 2 of them cost?
customer_002: Can the photos be delivered by Friday?
customer_001: What kind of shoot was I asking about?
customer_003: Does the studio repair cameras?
customer_004: I'm Ravi, my phone is 9876543210. I want a wedding shoot in March. Please save my enquiry.
customer_004: Yes, the details are correct. Please save it.
customer_005: I'm Priya. I want to leave feedback: 5 stars, the baby shoot photos were lovely.
```

- The fourth message checks the memory.
- The last question should get "I'll check with the owner".
- The enquiry should be saved only after the confirmation message, and appear in `customers.csv`.
- The feedback should appear in `feedback.csv`.

## Customizing

- **Change the knowledge:** edit the `STUDIO_KNOWLEDGE` dictionary. Each entry is one chunk, so keep each short and about one topic.
- **Change the data you collect:** edit the `CustomerEnquiry` and `Feedback` models and the `FILES` headers.
- **Change packages, prices and hours:** edit `PACKAGES` and `HOURS`.
- **Change the agent's behavior:** edit the `SYSTEM` prompt.
- **Try other customers:** call `chat("customer_006", "your message")`.

## Project files

| File | Description |
|------|-------------|
| `Task.py` | Day 5 script |
| `bookings.csv` | Created automatically; holds saved bookings |
| `customers.csv` | Created automatically; holds customer details |
| `feedback.csv` | Created automatically; holds feedback |
| `.env` | Holds `GROQ_API_KEY` (not committed) |
| `.gitignore` | Keeps `.env` and customer data out of git |
| `README.md` | This file |

## Notes

- The ChromaDB database and the chat memory are kept in RAM, so they are rebuilt each time you run the script and are lost when it ends. Only the CSV files are permanent.
- Never commit your API key or customer data to version control.
- Model answers and tool choices vary a little between runs.
- The knowledge, prices, hours and services are sample details for this project, not a real studio's.