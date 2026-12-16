
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from math import radians, sin, cos, sqrt, atan2

import requests
import config


class WeatherError(Exception):
    pass


GEO_URL = "https://api.openweathermap.org/geo/1.0/direct"

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "WeatherReportApp/2.0"})
MAX_TIMEOUT = 20

CITY_ALIASES = {
    "manali": "Manali,Himachal Pradesh,IN",
    "mussoorie": "Mussoorie,Uttarakhand,IN",
    "goa": "Panaji,Goa,IN",
    "seattle": "Seattle,Washington,US",
}


def _get_json(url, params):
    if not config.API_KEY:
        raise WeatherError("API key missing. Check your .env file.")

    try:
        response = SESSION.get(url, params=params, timeout=MAX_TIMEOUT)
        response.raise_for_status()
        data = response.json()

        if not isinstance(data, (dict, list)):
            raise WeatherError("Invalid response from weather service.")

        return data

    except requests.exceptions.Timeout:
        raise WeatherError("Weather service timed out.")
    except requests.exceptions.ConnectionError:
        raise WeatherError("Check your internet connection.")
    except requests.exceptions.HTTPError as exc:
        if response.status_code == 401:
            raise WeatherError("Invalid OpenWeatherMap API key.")
        if response.status_code == 429:
            raise WeatherError("Weather API request limit reached.")
        if response.status_code == 404:
            raise WeatherError("Location was not found.")
        raise WeatherError("Weather service returned an HTTP error.") from exc
    except requests.exceptions.RequestException as exc:
        raise WeatherError("Unable to connect to weather service.") from exc
    except ValueError as exc:
        raise WeatherError("Weather service returned invalid data.") from exc


def _to_celsius(value):
    value = float(value)
    units = str(config.UNITS).lower()

    if units == "metric":
        return value
    if units == "imperial":
        return (value - 32) * 5 / 9
    if units == "standard":
        return value - 273.15

    raise WeatherError("Invalid UNITS setting in config.py.")


def _wind_to_kmh(speed):
    speed = float(speed)

    if str(config.UNITS).lower() == "imperial":
        return speed * 1.60934

    return speed * 3.6


def _parse_city_query(city):
    if not isinstance(city, str) or not city.strip():
        raise WeatherError("Please enter a valid city name.")

    city = city.strip()
    return CITY_ALIASES.get(city.lower(), city)


def _distance_km(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1, lon1 = radians(float(lat1)), radians(float(lon1))
    lat2, lon2 = radians(float(lat2)), radians(float(lon2))

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    )

    return earth_radius * 2 * atan2(sqrt(a), sqrt(1 - a))


def find_places(query, limit=5):
    query = _parse_city_query(query)

    try:
        limit = max(1, min(int(limit), 10))
    except (TypeError, ValueError):
        limit = 5

    results = _get_json(
        GEO_URL,
        {"q": query, "limit": limit, "appid": config.API_KEY}
    )

    if not isinstance(results, list):
        raise WeatherError("Invalid location response.")

    places = []

    for item in results:
        try:
            place = {
                "name": str(item["name"]),
                "state": str(item.get("state") or ""),
                "country": str(item.get("country") or ""),
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
            }

            if (
                place["name"]
                and -90 <= place["lat"] <= 90
                and -180 <= place["lon"] <= 180
            ):
                places.append(place)

        except (KeyError, TypeError, ValueError):
            continue

    return places


def _resolve_location(city):
    if isinstance(city, dict):
        try:
            location = {
                "name": str(city["name"]),
                "state": str(city.get("state") or ""),
                "country": str(city.get("country") or ""),
                "lat": float(city["lat"]),
                "lon": float(city["lon"]),
            }

            if not (
                -90 <= location["lat"] <= 90
                and -180 <= location["lon"] <= 180
            ):
                raise ValueError

            return location

        except (KeyError, TypeError, ValueError):
            raise WeatherError("Invalid selected location.")

    query = _parse_city_query(city)

    results = _get_json(
        GEO_URL,
        {"q": query, "limit": 5, "appid": config.API_KEY}
    )

    if not isinstance(results, list) or not results:
        raise WeatherError(f"Location '{city}' was not found.")

    parts = [p.strip() for p in query.split(",")]

    if len(parts) >= 2:
        state_requested = parts[-2].lower()
        country_requested = parts[-1].upper()

        matching = [
            item for item in results
            if item.get("country", "").upper() == country_requested
            and (
                state_requested in item.get("state", "").lower()
                or item.get("state", "").lower() in state_requested
            )
        ]

        if not matching and len(parts[-1]) == 2:
            matching = [
                item for item in results
                if item.get("country", "").upper() == country_requested
            ]

        if matching:
            results = matching

    item = results[0]

    try:
        location = {
            "name": str(item["name"]),
            "state": str(item.get("state") or ""),
            "country": str(item.get("country") or ""),
            "lat": float(item["lat"]),
            "lon": float(item["lon"]),
        }
    except (KeyError, TypeError, ValueError):
        raise WeatherError("Location coordinates are unavailable.")

    print("\n========== LOCATION DEBUG ==========")
    print("Selected city:", location["name"])
    print("State:", location["state"])
    print("Country:", location["country"])
    print("Latitude:", location["lat"])
    print("Longitude:", location["lon"])
    print("====================================\n")

    return location


def _get_weather_data(endpoint, location):
    return _get_json(
        f"{config.BASE_URL}/{endpoint}",
        {
            "lat": location["lat"],
            "lon": location["lon"],
            "appid": config.API_KEY,
            "units": config.UNITS,
        }
    )


def _icon_url(icon_code):
    if not icon_code:
        return ""

    return f"https://openweathermap.org/img/wn/{icon_code}@2x.png"


def _local_datetime(timestamp, timezone_offset):
    return (
        datetime.fromtimestamp(timestamp, tz=timezone.utc)
        + timedelta(seconds=timezone_offset)
    )


def _local_time(timestamp, timezone_offset):
    return _local_datetime(timestamp, timezone_offset).strftime("%I:%M %p")


def _print_weather_diagnostics(city, location, data):
    main = data.get("main", {})
    timestamp = data.get("dt")
    coords = data.get("coord", {})

    difference = "Unavailable"
    if "lat" in coords and "lon" in coords:
        difference = round(
            _distance_km(
                location["lat"], location["lon"],
                coords["lat"], coords["lon"]
            ), 3
        )

    print("\n========== WEATHER API DEBUG ==========")
    print("Requested city:", city)
    print("API returned city:", data.get("name"))
    print("Geocoded coordinates:", location["lat"], location["lon"])
    print("API coordinates:", coords)
    print("Coordinate difference (km):", difference)
    print("Configured units:", config.UNITS)
    print("Raw API temperature:", main.get("temp"))

    if main.get("temp") is not None:
        print("Converted Celsius:", round(_to_celsius(main["temp"]), 2))

    print("Feels like:", main.get("feels_like"))
    print("Minimum:", main.get("temp_min"))
    print("Maximum:", main.get("temp_max"))
    print("Observation time:", (
        datetime.fromtimestamp(timestamp, tz=timezone.utc)
        if timestamp else "Unavailable"
    ))
    print("=======================================\n")


def _get_today_rain(location):
    try:
        data = _get_weather_data("forecast", location)
        offset = data.get("city", {}).get("timezone", 0)

        now = datetime.now(timezone.utc)
        today = (now + timedelta(seconds=offset)).date()

        upcoming = []

        for item in data.get("list", []):
            timestamp = item.get("dt")
            if not timestamp:
                continue

            forecast_utc = datetime.fromtimestamp(timestamp, tz=timezone.utc)
            forecast_local = forecast_utc + timedelta(seconds=offset)

            if forecast_utc > now and forecast_local.date() == today:
                upcoming.append({
                    "time": forecast_local.strftime("%I:%M %p"),
                    "rain_chance": round(float(item.get("pop", 0)) * 100)
                })

        if not upcoming:
            return {
                "rain_chance": None,
                "rain_time": None,
                "rain_description": "No remaining forecast periods today."
            }

        highest = max(upcoming, key=lambda x: x["rain_chance"])
        chance = highest["rain_chance"]

        if chance >= 60:
            description = "High chance of rain in a forecast period."
        elif chance >= 30:
            description = "Rain is possible in a forecast period."
        else:
            description = "Low rain probability in upcoming periods."

        return {
            "rain_chance": chance,
            "rain_time": highest["time"],
            "rain_description": description
        }

    except (WeatherError, KeyError, TypeError, ValueError):
        return {
            "rain_chance": None,
            "rain_time": None,
            "rain_description": "Rain forecast unavailable."
        }


def get_current_weather(city):
    location = _resolve_location(city)
    data = _get_weather_data("weather", location)

    try:
        main = data["main"]
        weather_list = data["weather"]

        if not weather_list:
            raise ValueError("Missing weather information.")

        weather = weather_list[0]
        wind = data.get("wind", {})
        system = data.get("sys", {})
        offset = data.get("timezone", 0)

        temperature = _to_celsius(main["temp"])
        feels_like = _to_celsius(main["feels_like"])
        temp_min = _to_celsius(main.get("temp_min", main["temp"]))
        temp_max = _to_celsius(main.get("temp_max", main["temp"]))

        _print_weather_diagnostics(city, location, data)

        rain = _get_today_rain(location)

        place = dict(location)

        result = {
            "place": place,
            "city": location["name"],
            "country": location["country"],
            "state": location["state"],
            "temp": round(temperature, 1),
            "feels_like": round(feels_like, 1),
            "temp_min": round(temp_min, 1),
            "temp_max": round(temp_max, 1),
            "condition": weather.get("main", "Unknown"),
            "description": weather.get("description", "").title(),
            "icon": _icon_url(weather.get("icon")),
            "humidity": main.get("humidity", 0),
            "pressure": main.get("pressure", 0),
            "wind_speed": round(_wind_to_kmh(wind.get("speed", 0)), 1),
            "visibility": round(data.get("visibility", 0) / 1000, 1),
            "sunrise": _local_time(system["sunrise"], offset) if system.get("sunrise") else "N/A",
            "sunset": _local_time(system["sunset"], offset) if system.get("sunset") else "N/A",
            "rain_chance": rain["rain_chance"],
            "rain_time": rain["rain_time"],
            "rain_description": rain["rain_description"],
        }

        print("\n========== FINAL DISPLAY DEBUG ==========")
        print("API temperature:", main["temp"])
        print("Python temperature:", temperature)
        print("Final template temperature:", result["temp"])
        print("=========================================\n")

        return result

    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherError("Weather information is incomplete.") from exc


def get_forecast(city):
    location = _resolve_location(city)
    data = _get_weather_data("forecast", location)

    try:
        offset = data.get("city", {}).get("timezone", 0)
        now = datetime.now(timezone.utc)
        today_date = (now + timedelta(seconds=offset)).date()

        grouped = defaultdict(list)
        hourly = []

        for item in data.get("list", []):
            timestamp = item.get("dt")
            if not timestamp:
                continue

            forecast_utc = datetime.fromtimestamp(timestamp, tz=timezone.utc)
            local_dt = forecast_utc + timedelta(seconds=offset)
            main = item.get("main", {})
            weather_list = item.get("weather", [])

            if not weather_list or "temp" not in main:
                continue

            weather = weather_list[0]
            temperature = _to_celsius(main["temp"])
            probability = round(float(item.get("pop", 0)) * 100)

            entry = {
                "datetime": local_dt,
                "temperature": temperature,
                "weather": weather,
                "rain_chance": probability,
            }

            if local_dt.date() == today_date:
                if forecast_utc > now:
                    hourly.append({
                        "time": local_dt.strftime("%I:%M %p"),
                        "temperature": round(temperature, 1),
                        "condition": weather.get("main", "Unknown"),
                        "description": weather.get("description", "").title(),
                        "icon": _icon_url(weather.get("icon")),
                        "rain_chance": probability,
                    })

            elif local_dt.date() > today_date:
                grouped[local_dt.date()].append(entry)

        today_entries = [
            item for items in grouped.values()
            for item in items
            if item["datetime"].date() == today_date
        ]

        today = None
        if today_entries:
            highest = max(today_entries, key=lambda x: x["rain_chance"])
            today = {
                "temp_min": round(min(x["temperature"] for x in today_entries), 1),
                "temp_max": round(max(x["temperature"] for x in today_entries), 1),
                "rain_chance": highest["rain_chance"],
                "rain_time": highest["datetime"].strftime("%I:%M %p"),
                "description": "Highest upcoming three-hour rain probability",
            }

        days = []

        for forecast_date in sorted(grouped.keys())[:5]:
            entries = grouped[forecast_date]
            representative = min(
                entries,
                key=lambda x: abs(x["datetime"].hour - 12)
            )

            temperatures = [x["temperature"] for x in entries]

            days.append({
                "day_name": forecast_date.strftime("%A"),
                "date": forecast_date.strftime("%d %b"),
                "temp_min": round(min(temperatures), 1),
                "temp_max": round(max(temperatures), 1),
                "condition": representative["weather"].get("main", "Unknown"),
                "description": representative["weather"].get("description", "").title(),
                "icon": _icon_url(representative["weather"].get("icon")),
                "rain_chance": max(x["rain_chance"] for x in entries),
            })

        return {
            "place": dict(location),
            "city": location["name"],
            "country": location["country"],
            "state": location["state"],
            "today": today,
            "hourly": hourly,
            "days": days,
        }

    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherError("Unable to process the weather forecast.") from exc
