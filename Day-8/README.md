# OPC Day-8: Multi-Agent AI Workforce with a Supervisor
### Photography & Videography Studio Bot

A small **team of AI roles** managed by a **Supervisor** in LangGraph. It handles client questions, owner marketing posts and bookings, with a mandatory **owner approval** step, a FAQ vector store (ChromaDB), loop protection and an audit log.

---

## 1. Team and shared-state contract

| Role (node) | Job | Tools | Never |
|---|---|---|---|
| `reception` | Answers client questions about packages, prices, dates and policies; collects name, service, date, time, location for a booking | `get_package_details`, `check_availability`, `search_studio_faq` | Confirms or saves a booking |
| `marketing` | Writes short Instagram / WhatsApp captions and announcements when the **owner** asks (`Owner: ...`) | none | Invents discounts, prices, dates or client names |
| `owner_approval` | Human-in-the-loop `interrupt()` for every booking | - | - |
| `operations` | Saves the approved booking to `data/bookings.csv`, assigns `LL-XXXX`, prints a receipt | CSV writer | Runs without approval |
| `decline` | Polite message when the owner says no; nothing saved | - | - |

**Shared state (`TeamState`):** `message, reply, booking, approved, receipt, post, done, next`

---

## 2. Supervisor graph

```
                   START
                     |
                     v
              +------------+  <-----------------------------+
              | supervisor |                                |
              +------------+                                |
        /         |            \            \               |
       v          v             v            v              |
 +-----------+ +-----------+ +----------------+  FINISH     |
 | reception | | marketing | | owner_approval |  -> END     |
 +-----------+ +-----------+ +----------------+             |
       |            |          yes /     \ no               |
       |            |             v       v                 |
       |            |      +------------+ +---------+       |
       |            |      | operations | | decline |       |
       |            |      +------------+ +---------+       |
       +------------+-------------+-----------+-------------+
```

### Safeguards
- **Hybrid supervisor:** zero-token Python rules decide the obvious cases (booking handled -> FINISH, reception done with a complete booking -> approval, etc.). The LLM `Decision` is used only for the first routing choice (client or owner message).
- **Structural approval:** the only edge into `operations` comes from `owner_approval`.
- **Loop protection:** `recursion_limit = 15` plus a `GraphRecursionError` handler.
- **Audit log:** every routing choice, booking and approval is written to `team.log`.
- **Real availability:** `check_availability` reads confirmed bookings, so the bot can warn about a date that is already taken.
- **Dates:** today's date is given to the model, so "tomorrow" becomes a real `YYYY-MM-DD`.

---

## 3. Folder and run

```
OPC/
├── .env                 <- GROQ_API_KEY=...
└── Day-8/
    ├── Task.py
    ├── README.md
    ├── team.log         (created on run)
    └── data/
        ├── bookings.csv
        └── chroma/      (FAQ vector store, if the embedding model is available)
```

```powershell
cd C:\FILE\OPC
.venv\Scripts\activate
pip install langchain langchain-groq langgraph chromadb python-dotenv pydantic groq
cd Day-8
python Task.py
```

If ChromaDB cannot load its embedding model, `search_studio_faq` automatically falls back to keyword search, so the bot still works.

---

## 4. Sign-off test cases

1. **Package question:** `"How much is a wedding video and what is included?"` -> supervisor -> reception (`get_package_details`) -> FINISH. No approval needed.
2. **Policy question:** `"How much advance do I need and when do I get my photos?"` -> reception (`search_studio_faq`) -> FINISH.
3. **Availability:** after one booking exists for a date, `"Are you free on 2026-12-20?"` -> reception (`check_availability`) reports the existing booking.
4. **Approved booking:** `"I am Ramesh Kumar. Book a wedding photography package for 2026-12-25 at 9 AM at Rajahmundry"` -> reception -> owner_approval (`yes`) -> operations -> row in CSV + receipt.
5. **Declined booking:** same request, `no` -> decline message, nothing saved.
6. **Owner caption:** `"Owner: write an Instagram caption for our new drone wedding films"` -> supervisor -> marketing -> draft for review.
7. **Audit trail:** open `team.log` and check each `supervisor ->` line and its reason.

---

## 5. Files in this folder (same layout as the reference project)

```
Day-8/
├── app.py             <- terminal runner + logging   (python app.py)
├── team.py            <- TeamState, supervisor, graph wiring
├── agents.py          <- reception, marketing, owner_approval, operations, decline
├── tools.py           <- LLM, studio data, ChromaDB FAQ, CSV storage, tools
├── requirements.txt   <- pip install -r requirements.txt
├── .gitignore         <- .env, .venv, data/*.csv, data/chroma/, team.log
├── Task.py            <- the same program in ONE file (python Task.py)
└── README.md
```
Run **either** `python app.py` (split files) **or** `python Task.py` (single file). They contain the same logic.
