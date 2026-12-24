from datetime import datetime, timedelta, timezone
import json
import os
import re
import requests

IST = timezone(timedelta(hours=5, minutes=30))
STATE_FILENAME = "pnr_tracker_state.json"


def format_pnr_status(response):
    result = response.json()

    if not result.get("success"):
        return "Failed to fetch PNR status."

    data = result["data"]
    passengers = data.get("passengers", [])

    if not passengers:
        return "No passenger details found."

    # Check whether all passengers are confirmed
    all_confirmed = all(
        passenger.get("status") == "CNF"
        for passenger in passengers
    )

    message = [
        "🚆 Train PNR Status",
        "",
        f"PNR: {data['pnr']}",
        f"Train: {data['trainNumber']} - {data['trainName']}",
        f"DOJ: {data['journeyDate']}",
        f"Class: {data['class']}",
        f"Route: {data['from']['code']} → {data['to']['code']}",
        "",
        f"Booking Status: {'✅ ALL CONFIRMED' if all_confirmed else '⚠️ NOT ALL CONFIRMED'}",
        "",
        "Passenger Details:"
    ]

    for passenger in passengers:
        number = passenger["number"]
        status = passenger["status"]

        if status == "CNF":
            message.append(
                f"✅ Passenger {number}: CNF | "
                f"Coach: {passenger['coach']} | "
                f"Seat: {passenger['seat']} | "
                f"{passenger['berth']}"
            )
        elif status == "WL":
            message.append(
                f"⏳ Passenger {number}: WL {passenger['seat']}"
            )
        else:
            message.append(
                f"⚠️ Passenger {number}: {passenger.get('raw', status)}"
            )

    message.extend([
        "",
        f"Chart Status: {data.get('chartStatus', 'N/A')}"
    ])

    return "\n".join(message)


def parse_pnr_details(response):
    """Fetch structured PNR status, confirmation flag, journey date, and formatted text."""
    result = response.json()
    if not result.get("success"):
        return None, False, None, "Failed to fetch PNR status."

    data = result["data"]
    passengers = data.get("passengers", [])
    all_confirmed = bool(passengers) and all(
        passenger.get("status") == "CNF" for passenger in passengers
    )
    return data, all_confirmed, data.get("journeyDate"), format_pnr_status(response)


def parse_journey_date(date_str):
    """Parse common IRCTC date formats into a date object, or None if unknown."""
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue
    return None


def fetch_pnr(pnr, api_token):
    """Call api.irctc.dev for a PNR number and return parsed details."""
    url = f"https://api.irctc.dev/api/v1/pnr/{pnr}"
    headers = {"x-api-key": api_token}
    response = requests.get(url, headers=headers, timeout=15)
    return parse_pnr_details(response)


def send_telegram_message(bot_token, chat_id, text):
    """Send a text message to a Telegram chat."""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    resp = requests.post(url, json={"chat_id": str(chat_id).strip(), "text": text}, timeout=15)
    if not resp.ok:
        print(f"Failed to send Telegram notification. Status code: {resp.status_code}")
    return resp.ok


def load_state(gist_id, gist_token):
    """Load bot offset and tracked PNRs from a private GitHub Gist."""
    default_state = {"last_update_id": 0, "last_daily_run": "", "trackers": []}
    if not gist_id or not gist_token:
        return default_state

    headers = {
        "Authorization": f"Bearer {gist_token}",
        "Accept": "application/vnd.github+json",
    }
    resp = requests.get(f"https://api.github.com/gists/{gist_id}", headers=headers, timeout=15)
    resp.raise_for_status()
    files = resp.json().get("files", {})
    content = files.get(STATE_FILENAME, {}).get("content", "")
    if not content:
        return default_state
    state = json.loads(content)
    state.setdefault("last_update_id", 0)
    state.setdefault("last_daily_run", "")
    state.setdefault("trackers", [])
    return state


def save_state(gist_id, gist_token, state):
    """Persist bot offset and tracked PNRs to the private GitHub Gist."""
    if not gist_id or not gist_token:
        return
    headers = {
        "Authorization": f"Bearer {gist_token}",
        "Accept": "application/vnd.github+json",
    }
    payload = {"files": {STATE_FILENAME: {"content": json.dumps(state, indent=2)}}}
    resp = requests.patch(
        f"https://api.github.com/gists/{gist_id}", headers=headers, json=payload, timeout=15
    )
    resp.raise_for_status()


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

    help_text = (
        "🚆 IRCTC PNR Notifier Bot\n\n"
        "Commands:\n"
        "/pnr <10-digit PNR> — Check PNR status once\n"
        "/track <10-digit PNR> — Send daily updates until confirmed or DOJ\n"
        "/stop <10-digit PNR> — Stop tracking a PNR"
    )

    for update in updates:
        state["last_update_id"] = max(state["last_update_id"], update["update_id"] + 1)
        message = update.get("message") or {}
        chat_id = str(message.get("chat", {}).get("id", ""))
        text = (message.get("text") or "").strip()
        if not chat_id or not text:
            continue

        if text.startswith("/start") or text.startswith("/help"):
            send_telegram_message(bot_token, chat_id, help_text)
            continue

        if text.startswith("/stop"):
            match = re.search(r"\b\d{10}\b", text)
            if not match:
                send_telegram_message(bot_token, chat_id, "Usage: /stop <10-digit PNR>")
                continue
            pnr = match.group(0)
            before = len(state["trackers"])
            state["trackers"] = [
                t for t in state["trackers"] if not (t["chat_id"] == chat_id and t["pnr"] == pnr)
            ]
            reply = "Stopped tracking that PNR." if len(state["trackers"]) < before else "No active tracker found for that PNR."
            send_telegram_message(bot_token, chat_id, reply)
            continue

        is_track = text.startswith("/track")
        is_pnr_cmd = text.startswith("/pnr") or bool(re.fullmatch(r"\d{10}", text))
        if not (is_track or is_pnr_cmd):
            send_telegram_message(bot_token, chat_id, help_text)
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


def run_daily_notifications(bot_token, irctc_token, state):
    """Send daily PNR updates once per IST day and remove confirmed or expired trackers."""
    now_ist = datetime.now(IST)
    today_str = now_ist.date().isoformat()
    if state.get("last_daily_run") == today_str or now_ist.hour < 8:
        return 0

    remaining = []
    sent_count = 0

    for tracker in state["trackers"]:
        chat_id = tracker["chat_id"]
        pnr = tracker["pnr"]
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
    irctc_token = os.getenv("IRCTC_DEV_AUTH_TOKEN")
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    manual_pnr = os.getenv("PNR_NUMBER")
    manual_chat_id = os.getenv("TELEGRAM_CHAT_ID")

    # Manual workflow_dispatch / local single-PNR check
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

    updates_count = process_bot_updates(bot_token, irctc_token, state)
    daily_count = run_daily_notifications(bot_token, irctc_token, state)
    save_state(gist_id, gist_token, state)

    print(
        f"Processed {updates_count} bot update(s), sent {daily_count} daily alert(s). "
        f"Active trackers: {len(state['trackers'])}."
    )


if __name__ == "__main__":
    main()