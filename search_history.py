import time
from datetime import datetime, timezone

from flask import session

MAX_HISTORY = 15
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _load():
    return session.get("history", [])


def save_search(city, country):
    items = [
        item for item in _load()
        if not (item["city"].lower() == city.lower() and item["country"] == country)
    ]
    items.insert(0, {
        "id": int(time.time() * 1000),
        "city": city,
        "country": country,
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
            "city": item["city"],
            "country": item["country"],
            "searched_at": item["searched_at"],
            "searched_text": when.strftime("%d %b %Y, %I:%M %p") + " UTC",
        })
    return searches


def delete_search(search_id):
    session["history"] = [item for item in _load() if item["id"] != search_id]
    session.permanent = True


def clear_history():
    session["history"] = []