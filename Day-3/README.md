# Photography & Videography Studio Assistant (Agentic AI – Day 3)

A Python script that builds a customer-support assistant for a photography and videography studio with LangChain and the Groq API. It covers prompt templates, chains with memory, automatic testing from a CSV file, the effect of temperature, and a first agent.

## What it does

1. **Chain with memory** – Builds a `ChatPromptTemplate` (system prompt, chat history slot, new question) and joins it with the model and a text parser using `prompt | llm | StrOutputParser()`. The `ask()` function stores each question and answer in `history`, so the bot remembers earlier messages, such as the customer's name.
2. **Tests from `tests.csv`** – `run_tests()` reads each question from the CSV, asks the bot, and checks that the answer contains the `must_include` word. It prints PASS or FAIL for each question and a final score. Commas are ignored when checking, so "Rs 60,000" matches `60000`.
3. **Improve and re-test** – Rebuilds the prompt and chain and runs the tests again, so you can see whether a change to the prompt raised or lowered the score.
4. **Temperature experiment** – Asks the same question twice at `temperature=1.0` and compares the answers. They usually differ, which shows why a low temperature suits a bot that must state prices and policies correctly.
5. **Plain code vs LLM vs agent** – Prints a short table of three jobs and which approach suits each one.
6. **First agent** – Creates an agent with `create_agent` and asks it one question. It has no tools yet, so it answers like the chain.

## Requirements

- Python 3.9+
- A [Groq API key](https://console.groq.com/keys)
- Packages: `langchain`, `langchain-groq`, `python-dotenv`

## Setup

```bash
python -m pip install langchain langchain-groq python-dotenv
```

Create a `.env` file in the same folder as the script, with one line (no quotes or spaces around the `=`):

```
GROQ_API_KEY=your_key
```

Add `.env` to your `.gitignore` so your key is never committed.

## Usage

Keep `Task.py` and `tests.csv` in the same folder, then run:

```bash
python Task.py
```

## tests.csv format

The first line is a header, then one test per row:

```
question,must_include
"How much is a baby shoot?","6000"
```

An answer passes when it contains the `must_include` word. Add or edit rows to test more cases.

## Customizing

- **Change the services and prices:** edit the `SYSTEM` prompt.
- **Change the rules:** edit the numbered rules in `SYSTEM`, then run the tests again to see the effect.
- **Add tests:** add rows to `tests.csv`.
- **Change the model or temperature:** edit the `ChatGroq(...)` lines.

## Project files

| File | Description |
|------|-------------|
| `Task.py` | Day 3 script |
| `tests.csv` | Test questions and expected words |
| `.env` | Holds `GROQ_API_KEY` (not committed) |
| `.gitignore` | Keeps `.env` out of git |
| `README.md` | This file |

## Notes

- Never commit your API key to version control.
- Model answers vary a little between runs, so a test can pass one time and fail the next.
- Prices and services are sample details for this project, not a real studio's.