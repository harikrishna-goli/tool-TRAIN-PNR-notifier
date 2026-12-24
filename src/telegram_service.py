import re
import requests

from pnr_service import fetch_pnr

HELP_TEXT = (
    "🚆 IRCTC PNR Notifier Bot\n\n"
    "Commands:\n"
    "/pnr <10-digit PNR> — Check PNR status once\n"
    "/track <10-digit PNR> — Send daily updates until confirmed or DOJ\n"
    "/stop <10-digit PNR> — Stop tracking a PNR"
)


def send_telegram_message(bot_token, chat_id, text):
    """Send a text message to a Telegram chat."""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    resp = requests.post(url, json={"chat_id": str(chat_id).strip(), "text": text}, timeout=15)
    if not resp.ok:
        print(f"Failed to send Telegram notification. Status code: {resp.status_code}")
    return resp.ok


def _handle_stop_command(bot_token, chat_id, text, state):
    match = re.search(r"\b\d{10}\b", text)
    if not match:
        send_telegram_message(bot_token, chat_id, "Usage: /stop <10-digit PNR>")
        return

    pnr = match.group(0)
    before = len(state["trackers"])
    state["trackers"] = [
        t for t in state["trackers"] if not (t["chat_id"] == chat_id and t["pnr"] == pnr)
    ]
    reply = (
        "Stopped tracking that PNR."
        if len(state["trackers"]) < before
        else "No active tracker found for that PNR."
    )
    send_telegram_message(bot_token, chat_id, reply)


def process_bot_updates(bot_token, irctc_token, state):
    """Poll Telegram getUpdates and handle /start, /pnr, /track, and /stop commands."""
    offset = state.get("last_update_id", 0)
    resp = requests.get(
        f"https://api.telegram.org/bot{bot_token}/getUpdates",
        params={"offset": offset, "timeout": 5},
        timeout=15,
    )
    resp.raise_for_status()
    updates = resp.json().get("result", [])

    for update in updates:
        state["last_update_id"] = max(state["last_update_id"], update["update_id"] + 1)
        message = update.get("message") or {}
        chat_id = str(message.get("chat", {}).get("id", ""))
        text = (message.get("text") or "").strip()
        if not chat_id or not text:
            continue

        if text.startswith("/start") or text.startswith("/help"):
            send_telegram_message(bot_token, chat_id, HELP_TEXT)
            continue

        if text.startswith("/stop"):
            _handle_stop_command(bot_token, chat_id, text, state)
            continue

        is_track = text.startswith("/track")
        is_pnr_cmd = text.startswith("/pnr") or bool(re.fullmatch(r"\d{10}", text))
        if not (is_track or is_pnr_cmd):
            send_telegram_message(bot_token, chat_id, HELP_TEXT)
            continue

        match = re.search(r"\b\d{10}\b", text)
        if not match:
            send_telegram_message(bot_token, chat_id, "Please provide a valid 10-digit PNR number.")
            continue

        pnr = match.group(0)
        data, all_confirmed, doj_str, formatted = fetch_pnr(pnr, irctc_token)
        send_telegram_message(bot_token, chat_id, formatted)

        if is_track and data:
            if all_confirmed:
                send_telegram_message(bot_token, chat_id, "✅ All passengers are already confirmed!")
            else:
                exists = any(t["chat_id"] == chat_id and t["pnr"] == pnr for t in state["trackers"])
                if not exists:
                    state["trackers"].append({"chat_id": chat_id, "pnr": pnr, "doj": doj_str or ""})
                send_telegram_message(
                    bot_token,
                    chat_id,
                    "🔔 Daily alerts enabled! You will receive updates until all tickets are confirmed or DOJ passes.",
                )

    return len(updates)
