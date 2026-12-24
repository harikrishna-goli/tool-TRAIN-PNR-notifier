import os, requests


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


PNR = os.getenv("PNR_NUMBER")


url = f"https://api.irctc.dev/api/v1/pnr/{PNR}"
headers = {"x-api-key": os.getenv("IRCTC_DEV_AUTH_TOKEN")}

response = requests.get(url, headers=headers)
pnr_message = format_pnr_status(response)
print(pnr_message)

chat_id = os.getenv("TELEGRAM_CHAT_ID")

if chat_id:
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN must be set.")

    telegram_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id.strip(),
        "text": pnr_message,
    }

    tg_response = requests.post(telegram_url, json=payload)

    if tg_response.ok:
        print("Telegram notification sent successfully.")
    else:
        print(f"Failed to send Telegram notification. Status code: {tg_response.status_code}, Response: {tg_response.text}")