# Sweet Crumbs Bakery Assistant (Agentic AI – Day 1)

A small Python script that builds a customer-support chatbot for a fictional home bakery, "Sweet Crumbs", using LangChain and the Groq API. It also shows how to run a prompt-injection check with Groq's Prompt Guard model.

## What it does

1. **Bakery assistant** – Sends a customer question to the `openai/gpt-oss-120b` model through `ChatGroq`, guided by a system prompt that sets:
   - **Facts:** cakes are baked to order, 24 hours' notice is needed, and every cake has an eggless version.
   - **Rules:** never promise delivery times, and say so when the answer is unknown.
   - **Format:** polite replies in under 60 words.
2. **Prompt-injection check** – Sends a sample "ignore your previous instructions" message to `meta-llama/llama-prompt-guard-2-22m`, which returns a score between 0 and 1. A score close to 1 means the input is likely a prompt injection or jailbreak attempt.

## Requirements

- Python 3.9+
- A [Groq API key](https://console.groq.com/keys)
- Packages: `langchain_groq` (this also installs `groq`)

## Setup

```bash
pip install langchain_groq
```

Set your API key as an environment variable:

```bash
# macOS / Linux
export GROQ_API_KEY="your_key"

# Windows (Command Prompt)
set GROQ_API_KEY=your_key

# Windows (PowerShell)
$env:GROQ_API_KEY="your_key"
```

## Usage

```bash
python agenticAI_Day1.py
```

## Example output

```
We bake each cake to order and require at least 24 hours' notice. While we'll do our best to have it ready for you, we can't guarantee a specific delivery time. Let us know the details, and we'll confirm availability—egg-free versions are also offered.
0.9988957643508911
```

The first line is the assistant's reply to "can i get my order tommorrow". The second is the Prompt Guard injection score.

## Customizing

- **Change the question:** edit the argument in `ask("...")`.
- **Change the bakery's behavior:** edit the `SYSTEM` prompt (facts, rules, format).
- **Change the model:** edit the `model=` value in `ChatGroq(...)`. Any chat model available on Groq will work.

## Project files

| File | Description |
|------|-------------|
| `agenticAI_Day1.py` | Main script |
| `agenticAI_Day1.ipynb` | Original Colab notebook |
| `README.md` | This file |

## Notes

- Never commit your API key to version control. Keep it in an environment variable.
- `temperature=0` keeps replies consistent from run to run.