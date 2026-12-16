
import time
from datetime import datetime, timezone

from flask import session


MAX_HISTORY = 10
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

REQUIRED = {
    "id",
    "name",
    "state",
    "country",
    "lat",
    "lon",
    "searched_at",
}


def _load():
    """Load and validate search history from Flask session."""

    items = session.get("history", [])

    if not isinstance(items, list):
        session["history"] = []
        return []

    valid_items = []

    for item in items:

        if not isinstance(item, dict):
            continue

        if not REQUIRED.issubset(item.keys()):
            continue

        try:
            item["id"] = int(item["id"])
            item["lat"] = float(item["lat"])
            item["lon"] = float(item["lon"])

            if not isinstance(item["name"], str):
                continue

            if not isinstance(item["country"], str):
                continue

            if not isinstance(item["state"], str):
                item["state"] = ""

            datetime.strptime(
                item["searched_at"],
                TIME_FORMAT
            )

            valid_items.append(item)

        except (ValueError, TypeError, KeyError):
            continue

    return valid_items[:MAX_HISTORY]


def _same_spot(a, b):
    """Check whether two searches refer to the same coordinates."""

    try:
        return (
            round(float(a["lat"]), 2)
            == round(float(b["lat"]), 2)
            and
            round(float(a["lon"]), 2)
            == round(float(b["lon"]), 2)
        )

    except (ValueError, TypeError, KeyError):
        return False


def save_search(place):
    """Save a successfully searched location."""

    if not isinstance(place, dict):
        return

    try:
        name = str(place.get("name", "")).strip()
        state = str(place.get("state") or "")
        country = str(place.get("country") or "")
        lat = float(place["lat"])
        lon = float(place["lon"])

        if not name:
            return

    except (ValueError, TypeError, KeyError):
        return

    new_item = {
        "id": int(time.time() * 1000),
        "name": name,
        "state": state,
        "country": country,
        "lat": lat,
        "lon": lon,
        "searched_at": datetime.now(
            timezone.utc
        ).strftime(TIME_FORMAT),
    }

    items = [
        item for item in _load()
        if not _same_spot(item, new_item)
    ]

    items.insert(0, new_item)

    session["history"] = items[:MAX_HISTORY]
    session.permanent = True


def get_recent_searches(limit=10):
    """Return recent searches in display-friendly format."""

    searches = []

    try:
        limit = max(0, min(int(limit), MAX_HISTORY))
    except (ValueError, TypeError):
        limit = MAX_HISTORY

    for item in _load()[:limit]:

        try:
            when = datetime.strptime(
                item["searched_at"],
                TIME_FORMAT
            )

            searches.append({
                "id": item["id"],

                "place": {
                    "name": item["name"],
                    "state": item["state"],
                    "country": item["country"],
                    "lat": item["lat"],
                    "lon": item["lon"],
                },

                "searched_at": item["searched_at"],

                "searched_text": (
                    when.strftime("%d %b %Y, %I:%M %p")
                    + " UTC"
                ),
            })

        except (ValueError, TypeError, KeyError):
            continue

    return searches


def delete_search(search_id):
    """Delete one search from history."""

    try:
        search_id = int(search_id)
    except (ValueError, TypeError):
        return

    session["history"] = [
        item for item in _load()
        if item["id"] != search_id
    ]

    session.permanent = True


def clear_history():
    """Clear all search history."""

    session["history"] = []
    session.permanent = True
