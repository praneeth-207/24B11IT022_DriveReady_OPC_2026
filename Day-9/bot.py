"""Day-9 Telegram bot runner - replaces app.py (run: python bot.py)."""
import asyncio
import logging
import os
import uuid

from dotenv import find_dotenv, load_dotenv
from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes,
                          MessageHandler, filters)

load_dotenv(find_dotenv())

HERE = os.path.dirname(os.path.abspath(__file__))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(os.path.join(HERE, "team.log"), encoding="utf-8"),
                              logging.StreamHandler()])
logging.getLogger("httpx").setLevel(logging.WARNING)

from team import graph  # noqa: E402  (imported after logging is configured)
from tools import STUDIO_NAME, chosen_model  # noqa: E402

log = logging.getLogger("team")

OWNER_CHAT_ID = int(os.environ.get("OWNER_CHAT_ID") or 0)
pending: dict = {}  # thread_id -> client's chat id, waiting for the owner's button press


def run_team(payload, tid: str):
    config = {"configurable": {"thread_id": tid}, "recursion_limit": 15}
    return graph.invoke(payload, config)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        f"Hi! I'm the {STUDIO_NAME} assistant. Ask about our wedding, pre-wedding, event video, "
        "portrait or product shoot packages, check a date, or book a shoot.")


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Your chat id is {update.effective_chat.id}")


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    is_owner = OWNER_CHAT_ID != 0 and chat_id == OWNER_CHAT_ID
    text = update.message.text.strip()
    if text.lower().startswith("owner:"):  # spoof defence: strip the prefix from everyone ...
        text = text[6:].strip()
    if is_owner:                           # ... and re-add it only for the real owner
        text = "Owner: " + text
    tid = str(uuid.uuid4())
    log.info("telegram: new request from %s", "owner" if is_owner else "client")
    try:
        result = await asyncio.to_thread(run_team, {"message": text, "done": []}, tid)
    except GraphRecursionError:
        await update.message.reply_text("That took longer than expected. Our team will contact you personally.")
        return
    except Exception:
        log.exception("team error")
        await update.message.reply_text("Sorry, something went wrong. Please try again in a minute.")
        return

    if "__interrupt__" in result and OWNER_CHAT_ID:
        b = result["__interrupt__"][0].value["booking"]
        pending[tid] = chat_id
        buttons = InlineKeyboardMarkup([[
            InlineKeyboardButton("Approve", callback_data=f"yes|{tid}"),
            InlineKeyboardButton("Decline", callback_data=f"no|{tid}"),
        ]])
        await context.bot.send_message(
            OWNER_CHAT_ID,
            f"New booking request\n{b['client_name']} - {b['service']}\n"
            f"{b['event_date']} at {b['event_time']}, {b['location']}\n"
            f"Package Rs. {b['fee']:,} (advance Rs. {b['advance']:,})",
            reply_markup=buttons)
    await update.message.reply_text(result.get("reply", "Thanks! Our team will get back to you."))


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if query.from_user.id != OWNER_CHAT_ID:  # only the owner may approve
        return
    answer, tid = query.data.split("|")
    client = pending.pop(tid, None)
    if client is None:
        await query.edit_message_text("Already handled.")
        return
    result = await asyncio.to_thread(run_team, Command(resume=answer), tid)
    await query.edit_message_text(query.message.text + ("\n\nApproved" if answer == "yes" else "\n\nDeclined"))
    await context.bot.send_message(client, result["reply"])


def main() -> None:
    app = (Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"])
           .connect_timeout(30).read_timeout(30).write_timeout(30).build())
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    print(f"{STUDIO_NAME} bot running (model: {chosen_model}). Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES, bootstrap_retries=3)


if __name__ == "__main__":
    main()
