from collections import Counter
from datetime import datetime, timedelta, timezone

import requests

import config


class WeatherError(Exception):
    pass


def _to_local_time(timestamp, tz_offset):
    utc_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    return utc_time + timedelta(seconds=tz_offset)


def _theme(condition, icon_code):
    is_night = icon_code.endswith("n")
    condition = condition.lower()

    if condition == "clear":
        return "clear-night" if is_night else "clear-day"
    if condition == "clouds":
        return "clouds-night" if is_night else "clouds-day"
    if condition in ("rain", "drizzle"):
        return "rain"
    if condition == "thunderstorm":
        return "thunder"
    if condition == "snow":
        return "snow"
    return "mist"


def _request(url, params, not_found_message):
    if not config.API_KEY:
        raise WeatherError("API key is missing. Add OPENWEATHER_API_KEY to your .env file (or to the Vercel settings).")

    params = dict(params, appid=config.API_KEY)

    try:
        response = requests.get(url, params=params, timeout=10)
    except requests.exceptions.ConnectionError:
        raise WeatherError("Internet connection error. Please check your internet and try again.")
    except requests.exceptions.Timeout:
        raise WeatherError("The request timed out. Please try again.")
    except requests.exceptions.RequestException:
        raise WeatherError("Something went wrong while contacting the weather server.")

    if response.status_code == 200:
        return response.json()
    if response.status_code == 404:
        raise WeatherError(not_found_message)
    if response.status_code == 401:
        raise WeatherError("Invalid API key, or the key is not activated yet. Please wait and try again.")
    if response.status_code == 429:
        raise WeatherError("Too many requests. Please wait a minute and try again.")

    raise WeatherError(f"Weather server error (code {response.status_code}). Please try again later.")


def find_places(city):
    not_found = f'City "{city}" not found. Please check the spelling.'
    data = _request(config.GEO_URL, {"q": city, "limit": 1}, not_found)

    try:
        place = data[0]
        return {
            "name": place["name"],
            "state": place.get("state", ""),
            "country": place.get("country", ""),
            "lat": place["lat"],
            "lon": place["lon"],
        }
    except (IndexError, KeyError, TypeError):
        raise WeatherError(not_found)


def _resolve_place(city):
    if isinstance(city, dict):
        return city

    city = (city or "").strip()
    if not city:
        raise WeatherError("Please enter a city name.")

    return find_places(city)


def _call_api(endpoint, place):
    params = {"lat": place["lat"], "lon": place["lon"], "units": config.UNITS}
    data = _request(f"{config.BASE_URL}/{endpoint}", params, "Weather data for this place was not found.")

    if endpoint == "weather":
        data["name"] = place["name"]
        data.setdefault("sys", {})["country"] = place["country"]
    else:
        data.setdefault("city", {})["name"] = place["name"]
        data["city"]["country"] = place["country"]

    return data


def get_current_weather(city):
    place = _resolve_place(city)
    data = _call_api("weather", place)

    try:
        tz = data["timezone"]
        weather = data["weather"][0]
        main = data["main"]

        return {
            "place": place,
            "city": data["name"],
            "country": data["sys"].get("country", ""),
            "temp": round(main["temp"]),
            "feels_like": round(main["feels_like"]),
            "temp_min": round(main["temp_min"]),
            "temp_max": round(main["temp_max"]),
            "condition": weather["main"],
            "description": weather["description"].title(),
            "icon": weather["icon"],
            "theme": _theme(weather["main"], weather["icon"]),
            "humidity": main["humidity"],
            "pressure": main["pressure"],
            "wind_speed": round(data["wind"]["speed"] * 3.6, 1),
            "visibility": round(data.get("visibility", 0) / 1000, 1),
            "sunrise": _to_local_time(data["sys"]["sunrise"], tz).strftime("%I:%M %p"),
            "sunset": _to_local_time(data["sys"]["sunset"], tz).strftime("%I:%M %p"),
        }
    except (KeyError, IndexError, TypeError):
        raise WeatherError("Unexpected response received from the weather server.")


def get_forecast(city):
    place = _resolve_place(city)
    data = _call_api("forecast", place)

    try:
        tz = data["city"]["timezone"]

        today = (datetime.now(timezone.utc) + timedelta(seconds=tz)).date()

        days = {}
        for item in data["list"]:
            day = _to_local_time(item["dt"], tz).date()
            if day == today:
                continue
            days.setdefault(day, []).append(item)

        hourly = []
        for item in data["list"][:8]:
            when = _to_local_time(item["dt"], tz)
            hourly.append({
                "time": when.strftime("%I %p").lstrip("0"),
                "temp": round(item["main"]["temp"]),
                "icon": item["weather"][0]["icon"],
                "rain_chance": round(item.get("pop", 0) * 100),
            })

        tomorrow = today + timedelta(days=1)
        forecast = []
        for day in sorted(days)[:5]:
            items = days[day]

            temps = [i["main"]["temp"] for i in items]

            rain_chance = max(i.get("pop", 0) for i in items)

            conditions = [i["weather"][0]["main"] for i in items]
            common_condition = Counter(conditions).most_common(1)[0][0]
            chosen = next(i for i in items if i["weather"][0]["main"] == common_condition)

            icon_code = chosen["weather"][0]["icon"][:-1] + "d"

            forecast.append({
                "day_name": "Tomorrow" if day == tomorrow else day.strftime("%a"),
                "temp_min": round(min(temps)),
                "temp_max": round(max(temps)),
                "condition": common_condition,
                "description": chosen["weather"][0]["description"].title(),
                "icon": icon_code,
                "rain_chance": round(rain_chance * 100),
            })

        first = data["list"][0]["weather"][0]

        return {
            "place": place,
            "city": data["city"]["name"],
            "country": data["city"].get("country", ""),
            "theme": _theme(first["main"], first["icon"]),
            "hourly": hourly,
            "days": forecast,
        }
    except (KeyError, IndexError, TypeError, StopIteration):
        raise WeatherError("Unexpected response received from the weather server.")