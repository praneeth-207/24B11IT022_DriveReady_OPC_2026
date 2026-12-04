# OPC Day-7: Multi-Agent Hand-Off + Human-in-the-Loop Owner Approval
### Photography & Videography Studio Bot

A booking flow where the AI **prepares** a studio booking but a **human (the studio owner) must approve** it before anything is saved. The graph is built with **LangGraph** and **Groq**. It runs as a normal VS Code project, not a notebook.

---

## 1. Graph

```
              START
                |
                v
          +-----------+
          | reception |   Role 1: reads the client's message, builds a typed Booking + price
          +-----------+
                |
                v
        +----------------+
        | owner_approval |   Human-in-the-loop: interrupt() pauses the graph
        +----------------+
           yes /    \ no
              v      v
      +------------+ +---------+
      | operations | | decline |
      +------------+ +---------+
      assign LL-XXXX   polite message,
      save to CSV      nothing saved
              \        /
               v      v
                 END
```

### Roles
| Node | Job |
|---|---|
| `reception` | Extracts `client_name, service, event_date, event_time, location` into a Pydantic `Booking`, converts "tomorrow" to a real date, attaches the package fee and 30% advance |
| `owner_approval` | Calls `interrupt()` and waits for the owner to answer yes / no |
| `operations` | Runs **only after approval**: creates booking ID `LL-XXXX` and appends a row to `data/bookings.csv` |
| `decline` | Sends a polite "we'll call you for another date" message. Saves nothing |

### Why it is safe
- There is **no edge from `reception` straight to `operations`**. The AI cannot confirm a booking without passing `owner_approval`.
- `InMemorySaver` stores the paused state under a unique `thread_id`; `Command(resume=answer)` continues from the pause without redoing earlier steps.

---

## 2. Services and prices (edit in `Task.py`)

| Service | Package fee |
|---|---|
| Wedding Photography | Rs. 45,000 |
| Wedding Cinematic Film | Rs. 60,000 |
| Pre-Wedding Shoot | Rs. 25,000 |
| Event Videography | Rs. 18,000 |
| Portrait & Family Shoot | Rs. 5,000 |
| Product & Commercial Shoot | Rs. 12,000 |

Advance to lock the date = 30%. Change `STUDIO_NAME`, `PACKAGE_FEES` and `ADVANCE_PERCENT` at the top of `Task.py` to match the real studio.

---

## 3. Folder and run

```
OPC/
├── .env                 <- GROQ_API_KEY=...   (shared by all days)
└── Day-7/
    ├── Task.py
    ├── README.md
    └── data/bookings.csv   (created automatically on the first approved booking)
```

```powershell
cd C:\FILE\OPC
python -m venv .venv
.venv\Scripts\activate
pip install langchain langchain-groq langgraph python-dotenv pydantic groq
cd Day-7
python Task.py
```

Add `data/*.csv` to `.gitignore` if you push to GitHub.

---

## 4. Test cases

**A. Owner approves**
```
Client: I am Ramesh Kumar. Book a pre-wedding shoot for 20 December at 6 AM at Godavari Bund, Rajahmundry

[OWNER APPROVAL REQUIRED]
Client:   Ramesh Kumar
Service:  Pre-Wedding Shoot
Date:     2026-12-20 at 6:00 AM
Location: Godavari Bund, Rajahmundry
Package:  Rs. 25000  (advance Rs. 7500)

Approve booking? (yes / no): yes
Bot: Booking Confirmed! ID: LL-xxxx ...
```
Result: one row added to `data/bookings.csv`.

**B. Owner declines** - same request, answer `no` -> polite message, **no row saved**.

**C. Incomplete message** - `"I want a wedding video"` -> extraction fails or is incomplete -> the bot asks for name, service, date, time and location. (Day 8 improves this with a real conversation.)

---

## 5. Files in this folder (same layout as the reference project)

```
Day-7/
├── app.py             <- terminal app          (python app.py)
├── graph.py           <- state, roles, approval checkpoint, graph wiring
├── tools.py           <- LLM setup, price list, CSV storage
├── requirements.txt   <- pip install -r requirements.txt
├── .gitignore         <- keeps .env, .venv, data/*.csv out of GitHub
├── Task.py            <- the same program in ONE file (python Task.py)
└── README.md
```
Run **either** `python app.py` (split files) **or** `python Task.py` (single file). They contain the same logic.
