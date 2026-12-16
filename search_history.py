import time
from datetime import datetime, timezone

from flask import session

MAX_HISTORY = 10
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
REQUIRED = {"id", "name", "state", "country", "lat", "lon", "searched_at"}


def _load():
    items = session.get("history", [])
    return [item for item in items if isinstance(item, dict) and REQUIRED <= item.keys()]


def _same_spot(a, b):
    return round(a["lat"], 2) == round(b["lat"], 2) and round(a["lon"], 2) == round(b["lon"], 2)


def save_search(place):
    items = [item for item in _load() if not _same_spot(item, place)]
    items.insert(0, {
        "id": int(time.time() * 1000),
        "name": place["name"],
        "state": place["state"],
        "country": place["country"],
        "lat": place["lat"],
        "lon": place["lon"],
        "searched_at": datetime.now(timezone.utc).strftime(TIME_FORMAT),
    })
    session["history"] = items[:MAX_HISTORY]
    session.permanent = True


def get_recent_searches(limit=10):
    searches = []
    for item in _load()[:limit]:
        when = datetime.strptime(item["searched_at"], TIME_FORMAT)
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
            "searched_text": when.strftime("%d %b %Y, %I:%M %p") + " UTC",
        })
    return searches


def delete_search(search_id):
    session["history"] = [item for item in _load() if item["id"] != search_id]
    session.permanent = True


def clear_history():
    session["history"] = []