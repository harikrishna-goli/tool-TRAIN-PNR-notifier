import json, os, requests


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

to_number = os.getenv("TO_NUMBER")
if not to_number and os.getenv("GITHUB_EVENT_PATH"):
    with open(os.getenv("GITHUB_EVENT_PATH"), "r", encoding="utf-8") as f:
        event_data = json.load(f)
        to_number = event_data.get("inputs", {}).get("phoneNumber")

if to_number:
    access_token = os.getenv("WHATSAPP_ACCESS_TOKEN")
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    recipient = to_number.replace("whatsapp:", "").strip().lstrip("+")

    if not access_token or not phone_number_id:
        raise ValueError("WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID must be set.")

    meta_url = f"https://graph.facebook.com/v22.0/{phone_number_id}/messages"
    meta_headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    template_name = os.getenv("WHATSAPP_TEMPLATE_NAME")
    if template_name:
        payload = {
            "messaging_product": "whatsapp",
            "to": recipient,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": os.getenv("WHATSAPP_TEMPLATE_LANG", "en_US")},
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "text",
            "text": {"preview_url": False, "body": pnr_message},
        }

    meta_response = requests.post(meta_url, json=payload, headers=meta_headers)

    if meta_response.ok:
        print("WhatsApp notification sent successfully.")
    else:
        print(f"Failed to send WhatsApp notification. Status code: {meta_response.status_code}, Response: {meta_response.text}")