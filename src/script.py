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
result = response.json()

to_number = os.getenv("TO_NUMBER")

if to_number:
    from_number = os.getenv("FROM_NUMBER")
    twilio_account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    twilio_auth_token = os.getenv("TWILIO_AUTH_TOKEN")

    twilio_url = f"https://api.twilio.com/2010-04-01/Accounts/{twilio_account_sid}/Messages.json"
    content_sid = os.getenv("TWILIO_CONTENT_SID")
    payload = {
        "From": f"whatsapp:{from_number}",
        "To": f"whatsapp:{to_number}",
        "ContentSid": content_sid,
    }

    response = requests.post(twilio_url, data=payload, auth=(twilio_account_sid, twilio_auth_token))

    if response.status_code == 201:
        print(f"WhatsApp notification sent successfully to {to_number}.")
    else:
        print(f"Failed to send WhatsApp notification. Status code: {response.status_code}, Response: {response.text}")