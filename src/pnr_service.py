from datetime import datetime
import requests


def format_pnr_status(response):
    """Format the IRCTC API response into a readable Telegram message."""
    result = response.json()

    if not result.get("success"):
        return "Failed to fetch PNR status."

    data = result["data"]
    passengers = data.get("passengers", [])

    if not passengers:
        return "No passenger details found."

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
        "Passenger Details:",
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
        f"Chart Status: {data.get('chartStatus', 'N/A')}",
    ])

    return "\n".join(message)


def parse_pnr_details(response):
    """Extract structured PNR data, confirmation flag, journey date, and formatted text."""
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
    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d %b %Y",
        "%b %d, %Y %I:%M:%S %p",
        "%b %d, %Y",
    ):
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
