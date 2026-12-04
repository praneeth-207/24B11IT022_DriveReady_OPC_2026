"""Day-7 terminal app (run: python app.py)."""
import uuid

from langgraph.types import Command

from graph import graph
from tools import STUDIO_NAME, chosen_model

def main() -> None:
    print(f"{STUDIO_NAME} booking desk (model: {chosen_model}). Type 'quit' to stop.")
    while True:
        msg = input("\nClient: ").strip()
        if msg.lower() == "quit":
            break
        if not msg:
            continue
        config = {"configurable": {"thread_id": str(uuid.uuid4())}}
        try:
            result = graph.invoke({"message": msg}, config)
            if "__interrupt__" in result:
                b = result["__interrupt__"][0].value["booking"]
                print("\n[OWNER APPROVAL REQUIRED]")
                print(f"Client:   {b['client_name']}")
                print(f"Service:  {b['service']}")
                print(f"Date:     {b['event_date']} at {b['event_time']}")
                print(f"Location: {b['location']}")
                print(f"Package:  Rs. {b['fee']}  (advance Rs. {b['advance']})")
                answer = input("\nApprove booking? (yes / no): ").strip()
                result = graph.invoke(Command(resume=answer), config)
            print(f"\n{STUDIO_NAME} Bot:", result["reply"])
        except Exception as e:
            print(f"\n{STUDIO_NAME} Bot: Sorry, I could not process that. Please include your name, "
                  "service, date, time and location.")
            print(f"   (debug: {type(e).__name__}: {e})")


if __name__ == "__main__":
    main()
