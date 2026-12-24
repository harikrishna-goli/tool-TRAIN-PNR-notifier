from datetime import datetime, timedelta, timezone
import os

from gist_store import load_state, save_state
from pnr_service import fetch_pnr, parse_journey_date
from telegram_service import process_bot_updates, send_telegram_message

IST = timezone(timedelta(hours=5, minutes=30))


def run_daily_notifications(bot_token, irctc_token, state):
    """Send daily PNR updates once per IST day and remove confirmed or expired trackers."""
    now_ist = datetime.now(IST)
    today_str = now_ist.date().isoformat()
    if state.get("last_daily_run") == today_str or now_ist.hour < 8:
        return 0

    remaining = []
    sent_count = 0
    seen = set()

    for tracker in state["trackers"]:
        chat_id = tracker["chat_id"]
        pnr = tracker["pnr"]
        key = (chat_id, pnr)
        if key in seen:
            continue
        seen.add(key)

        doj_date = parse_journey_date(tracker.get("doj"))

        if doj_date and now_ist.date() > doj_date:
            send_telegram_message(
                bot_token,
                chat_id,
                f"🚆 Journey date ({tracker.get('doj')}) has passed for PNR {pnr}. Stopping daily alerts.",
            )
            continue

        data, all_confirmed, _, formatted = fetch_pnr(pnr, irctc_token)
        if send_telegram_message(bot_token, chat_id, formatted):
            sent_count += 1

        if data and all_confirmed:
            send_telegram_message(
                bot_token,
                chat_id,
                "✅ All passengers confirmed! Stopping daily alerts.",
            )
            continue

        remaining.append(tracker)

    state["trackers"] = remaining
    state["last_daily_run"] = today_str
    return sent_count


def main():
    """Run manual PNR check or poll Telegram bot and dispatch daily alerts."""
    irctc_token = os.getenv("IRCTC_DEV_AUTH_TOKEN")
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    manual_pnr = os.getenv("PNR_NUMBER")
    manual_chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if manual_pnr:
        _, _, _, formatted = fetch_pnr(manual_pnr, irctc_token)
        if manual_chat_id and bot_token:
            if send_telegram_message(bot_token, manual_chat_id, formatted):
                print("Telegram notification sent successfully.")
        else:
            print(formatted)
        return

    if not bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN must be set.")

    gist_id = os.getenv("GIST_ID")
    gist_token = os.getenv("GIST_TOKEN")
    state = load_state(gist_id, gist_token)

    updates_count = 0
    if os.getenv("BOT_MODE") != "webhook":
        updates_count = process_bot_updates(bot_token, irctc_token, state)

    daily_count = run_daily_notifications(bot_token, irctc_token, state)
    save_state(gist_id, gist_token, state)

    print(
        f"Processed {updates_count} bot update(s), sent {daily_count} daily alert(s). "
        f"Active trackers: {len(state['trackers'])}."
    )


if __name__ == "__main__":
    main()
