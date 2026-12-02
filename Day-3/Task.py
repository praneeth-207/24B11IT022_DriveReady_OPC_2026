import os
import csv

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser
from langchain.agents import create_agent

# --- Setup -------------------------------------------------------------
# pip install langchain langchain-groq python-dotenv
# .env file (same folder):  GROQ_API_KEY=your_key
load_dotenv()

if not os.environ.get("GROQ_API_KEY"):
    raise SystemExit("Please set GROQ_API_KEY in your .env file.")

llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0.3)

SYSTEM = """ROLE:
You are a friendly customer assistant for a photography and videography studio.

BUSINESS DETAILS:
Wedding shoot: Rs 60000.
Pre-wedding shoot: Rs 25000.
Birthday shoot: Rs 8000.
Baby shoot: Rs 6000.
Corporate event: Rs 15000.
Product shoot: Rs 5000.
Drone shots: Rs 4000.
Bookings require 7 days' notice.
Photos are delivered as an online gallery.

RULES:
1. Be polite and helpful.
2. Never promise a delivery date or confirm that a date is free.
3. If information is unavailable, say "I'll check with the owner."
4. Calculate prices accurately.
5. Do not invent services, prices or business policies.
6. Answer in English or Telugu according to the customer.
7. When customers book multiple shoots, multiply the quantity
   by the individual price and clearly show the calculation.

FORMAT:
Keep every answer under 50 words."""

# --- Prompt + chain with memory ----------------------------------------
prompt = ChatPromptTemplate.from_messages([
    ("system", SYSTEM),
    MessagesPlaceholder("history"),
    ("human", "{question}")
])

chain = prompt | llm | StrOutputParser()

history = []


def ask(question: str) -> str:
    answer = chain.invoke({
        "history": history,
        "question": question
    })

    history.extend([
        ("human", question),
        ("ai", answer)
    ])

    return answer


print("=== 1. Chain with memory ===")
print(ask("Hi, I'm Ravi. Do you do baby shoots?"))
print(ask("What's my name?"))


# --- Tests from tests.csv ----------------------------------------------
def run_tests(path=None):
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests.csv")
    with open(path, newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    passed = 0

    for row in rows:
        answer = chain.invoke({
            "history": [],
            "question": row["question"]
        })

        # ignore commas so "Rs 60,000" still matches "60000"
        ok = row["must_include"].lower() in answer.lower().replace(",", "")

        if ok:
            passed += 1

        print(
            "PASS" if ok else "FAIL",
            "|",
            row["question"],
            "->",
            answer[:100]
        )

    rate = passed / len(rows) * 100
    print(f"\n{passed}/{len(rows)} passed ({rate:.0f}%)")


print("\n=== 2. Tests ===")
run_tests()

# --- Improve the prompt, then test again --------------------------------
# Edit the SYSTEM rules above, then rebuild the chain and re-run the tests
prompt = ChatPromptTemplate.from_messages([
    ("system", SYSTEM),
    MessagesPlaceholder("history"),
    ("human", "{question}")
])

chain = prompt | llm | StrOutputParser()

print("\n=== 3. Improved prompt loaded successfully! ===")
run_tests()

# --- Temperature experiment ---------------------------------------------
llm_high = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=1.0
)

chain_high = prompt | llm_high | StrOutputParser()

question = "Describe our studio and its services."

answer1 = chain_high.invoke({
    "history": [],
    "question": question
})

answer2 = chain_high.invoke({
    "history": [],
    "question": question
})

print("\n=== 4. Temperature experiment ===")
print("First response:")
print(answer1)

print("\nSecond response:")
print(answer2)

print("\nAre responses identical?", answer1 == answer2)

# --- Plain code vs one LLM call vs agent --------------------------------
jobs = [
    {
        "job": "Calculate the price of 2 birthday shoots",
        "type": "Plain code",
        "reason": "Simple multiplication: 2 x 8000 = 16000"
    },
    {
        "job": "Answer customer questions about baby shoots",
        "type": "One LLM call",
        "reason": "The LLM understands and answers natural language questions."
    },
    {
        "job": "Check availability, calculate the bill and create a booking",
        "type": "Agent",
        "reason": "An agent can coordinate multiple tools to complete the task."
    }
]

print("\n=== 5. Which tool for which job ===")
for i, job in enumerate(jobs, start=1):
    print(f"\nJob {i}: {job['job']}")
    print("Type:", job["type"])
    print("Reason:", job["reason"])

# --- First agent (no tools yet) -----------------------------------------
agent = create_agent(
    model=llm,
    tools=[],
    system_prompt=SYSTEM
)

result = agent.invoke({
    "messages": [
        {
            "role": "user",
            "content": "Do you do baby shoots?"
        }
    ]
})

print("\n=== 6. First agent ===")
print(result["messages"][-1].content)