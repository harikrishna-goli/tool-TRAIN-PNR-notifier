import json
import requests

STATE_FILENAME = "pnr_tracker_state.json"


def _gist_headers(gist_token):
    return {
        "Authorization": f"Bearer {gist_token}",
        "Accept": "application/vnd.github+json",
    }


def load_state(gist_id, gist_token):
    """Load bot offset and tracked PNRs from a private GitHub Gist."""
    default_state = {"last_update_id": 0, "last_daily_run": "", "trackers": []}
    if not gist_id or not gist_token:
        return default_state

    resp = requests.get(
        f"https://api.github.com/gists/{gist_id}",
        headers=_gist_headers(gist_token),
        timeout=15,
    )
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

    payload = {"files": {STATE_FILENAME: {"content": json.dumps(state, indent=2)}}}
    resp = requests.patch(
        f"https://api.github.com/gists/{gist_id}",
        headers=_gist_headers(gist_token),
        json=payload,
        timeout=15,
    )
    resp.raise_for_status()
