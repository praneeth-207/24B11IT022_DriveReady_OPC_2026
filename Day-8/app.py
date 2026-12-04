"""Day-8 terminal runner with logging (run: python app.py)."""
import logging
import os
import uuid

from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from team import graph
from tools import HERE, STUDIO_NAME, chosen_model

log = logging.getLogger("team")

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "team.log"), encoding="utf-8"),
                                  logging.StreamHandler()])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    print(f"{STUDIO_NAME} team (model: {chosen_model}).")
    print("Type a client message, or start with 'Owner:' for captions/announcements. 'quit' to stop.")
    while True:
        msg = input("\n> ").strip()
        if msg.lower() == "quit":
            break
        if not msg:
            continue
        config = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 15}
        try:
            result = graph.invoke({"message": msg, "done": []}, config)
            if "__interrupt__" in result:
                b = result["__interrupt__"][0].value["booking"]
                print(f"\nOWNER, approve? {b['client_name']} - {b['service']} - {b['event_date']} "
                      f"at {b['event_time']} - {b['location']} - Rs. {b['fee']:,}")
                answer = input("yes / no: ").strip()
                result = graph.invoke(Command(resume=answer), config)
            print(f"{STUDIO_NAME} Bot:", result["reply"])
        except GraphRecursionError:
            print(f"{STUDIO_NAME} Bot: That took longer than expected. Our team will contact you personally.")
        except Exception:
            log.exception("error")
            print(f"{STUDIO_NAME} Bot: Sorry, something went wrong. Please try again.")


if __name__ == "__main__":
    main()
