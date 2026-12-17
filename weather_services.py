
import os
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
import config


class WeatherError(Exception):
    pass


# config.py loads .env before this module reads the key.
API_KEY = os.getenv("GOOGLE_WEATHER_API_KEY", "").strip()

GOOGLE_BASE = "https://weather.googleapis.com/v1"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "WeatherNow/7.0"
})

TIMEOUT = 20


# --------------------------------------------------
# CITY ALIASES
# --------------------------------------------------

CITY_ALIASES = {
    "goa": "Panaji",
    "panaji": "Panaji",
    "panjim": "Panaji",
    "gurgaon": "Gurugram",
    "gurugram": "Gurugram",
    "delhi": "Delhi",
    "new delhi": "New Delhi",
    "manali": "Manali",
    "mussoorie": "Mussoorie",
    "jibhi": "Jibhi"
}


# --------------------------------------------------
# KNOWN PLACES
# --------------------------------------------------

KNOWN_PLACES = {
    "jibhi": {
        "name": "Jibhi",
        "state": "Himachal Pradesh",
        "country_code": "IN",
        "latitude": 31.59228,
        "longitude": 77.35262
    },
    "panaji": {
        "name": "Panaji",
        "state": "Goa",
        "country_code": "IN",
        "latitude": 15.49574,
        "longitude": 73.82624
    },
    "goa": {
        "name": "Panaji",
        "state": "Goa",
        "country_code": "IN",
        "latitude": 15.49574,
        "longitude": 73.82624
    },
    "panjim": {
        "name": "Panaji",
        "state": "Goa",
        "country_code": "IN",
        "latitude": 15.49574,
        "longitude": 73.82624
    }
}


# --------------------------------------------------
# GENERAL HELPERS
# --------------------------------------------------

def _normalise_text(value):
    value = str(value or "").strip().lower()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _get_json(url, params):
    response = None

    try:
        response = SESSION.get(
            url,
            params=params,
            timeout=TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            raise WeatherError(
                "Invalid response from weather service."
            )

        return data

    except requests.exceptions.Timeout as exc:
        raise WeatherError(
            "Weather service timed out. Please try again."
        ) from exc

    except requests.exceptions.ConnectionError as exc:
        raise WeatherError(
            "Internet connection problem. Please check your connection."
        ) from exc

    except requests.exceptions.HTTPError as exc:

        status = response.status_code if response is not None else 0

        try:
            error_details = response.json()
        except (ValueError, AttributeError):
            error_details = (
                response.text[:300]
                if response is not None
                else "No response"
            )

        print("\n========== API ERROR ==========")
        print("URL:", url)
        print("Status:", status)
        print("Response:", error_details)
        print("===============================\n")

        if status in (401, 403):
            raise WeatherError(
                "Google Weather API key is invalid, unauthorized, "
                "or the API is not enabled."
            ) from exc

        if status == 400:
            raise WeatherError(
                "Invalid request sent to the weather service."
            ) from exc

        if status == 404:
            raise WeatherError(
                "Weather information was not found for this location."
            ) from exc

        if status == 429:
            raise WeatherError(
                "Weather API request limit reached. Please try later."
            ) from exc

        raise WeatherError(
            f"Weather service returned HTTP error {status}."
        ) from exc

    except requests.exceptions.RequestException as exc:
        raise WeatherError(
            "Unable to connect to the weather service."
        ) from exc

    except ValueError as exc:
        raise WeatherError(
            "Weather service returned invalid JSON."
        ) from exc


def _check_key():
    if not API_KEY:
        raise WeatherError(
            "Google Weather API key is missing. "
            "Add GOOGLE_WEATHER_API_KEY to your .env file "
            "and restart Flask."
        )


# --------------------------------------------------
# TIMEZONE HELPERS
# --------------------------------------------------

def _zone(timezone_name):

    try:
        return ZoneInfo(timezone_name)

    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return ZoneInfo("UTC")


def _get_timezone(data):

    timezone_data = data.get("timeZone") or {}

    timezone_name = (
        timezone_data.get("id")
        or "UTC"
    )

    try:
        ZoneInfo(timezone_name)
        return timezone_name

    except (ZoneInfoNotFoundError, ValueError):
        print(
            "WARNING: Timezone unavailable:",
            timezone_name
        )
        return "UTC"


# --------------------------------------------------
# KNOWN LOCATION HANDLING
# --------------------------------------------------

def _known_place(city_name, qualifiers=None):

    key = _normalise_text(city_name)
    qualifiers = qualifiers or []

    place = KNOWN_PLACES.get(key)

    if not place:
        return None

    for qualifier in qualifiers:

        qualifier = _normalise_text(qualifier)

        if qualifier and qualifier not in (
            _normalise_text(place["state"]),
            _normalise_text(place["country_code"]),
            "india"
        ):
            return None

    return dict(place)


# --------------------------------------------------
# INTERNATIONAL LOCATION MATCHING
# --------------------------------------------------

def _matches_qualifiers(item, qualifiers):

    if not qualifiers:
        return True

    available = {
        _normalise_text(item.get("admin1", "")),
        _normalise_text(item.get("admin2", "")),
        _normalise_text(item.get("country", "")),
        _normalise_text(item.get("country_code", ""))
    }

    for qualifier in qualifiers:

        requested = _normalise_text(qualifier)

        if not requested:
            continue

        matched = any(
            requested == value
            or (
                len(requested) >= 3
                and (
                    requested in value
                    or value in requested
                )
            )
            for value in available
            if value
        )

        if not matched:
            return False

    return True


# --------------------------------------------------
# CITY GEOCODING
# --------------------------------------------------

def _geocode(query, limit=10):

    original_query = str(query or "").strip()

    if not original_query:
        raise WeatherError(
            "Please enter a valid city name."
        )

    parts = [
        part.strip()
        for part in original_query.split(",")
        if part.strip()
    ]

    city_name = parts[0]
    qualifiers = parts[1:]

    search_key = _normalise_text(city_name)

    try:
        limit = max(1, min(int(limit), 10))
    except (TypeError, ValueError):
        limit = 10

    search_name = CITY_ALIASES.get(
        search_key,
        city_name
    )

    known = _known_place(search_key, qualifiers)

    if known:
        return [known]

    known = _known_place(search_name, qualifiers)

    if known:
        return [known]

    # IMPORTANT:
    # No countryCode restriction.
    # This allows worldwide city searches.

    params = {
        "name": search_name,
        "count": 10,
        "language": "en",
        "format": "json"
    }

    data = _get_json(GEOCODING_URL, params)

    results = data.get("results") or []

    if not results:
        raise WeatherError(
            f"Location '{original_query}' was not found. "
            "Check the spelling or include the country."
        )

    # Apply country/state/region qualifiers.
    filtered_results = [
        item for item in results
        if _matches_qualifiers(item, qualifiers)
    ]

    if filtered_results:
        results = filtered_results

    elif qualifiers:
        raise WeatherError(
            f"Could not find '{original_query}'. "
            "Please check the city, state or country."
        )

    # Prefer exact city-name matches.
    expected_name = _normalise_text(search_name)

    exact_matches = [
        item for item in results
        if _normalise_text(item.get("name", "")) == expected_name
    ]

    if exact_matches:
        results = exact_matches

    # Keep Goa aliases working.
    if search_key in ("goa", "panaji", "panjim"):

        goa_results = [
            item for item in results
            if _normalise_text(item.get("admin1", "")) == "goa"
        ]

        if goa_results:
            results = goa_results

    return results[:limit]


# --------------------------------------------------
# FORMAT LOCATION
# --------------------------------------------------

def _format_place(item):

    try:

        country = str(
            item.get("country_code") or ""
        ).upper()

        if not country:
            raise ValueError

        latitude = float(item["latitude"])
        longitude = float(item["longitude"])

        if not (
            -90 <= latitude <= 90
            and -180 <= longitude <= 180
        ):
            raise ValueError

        return {
            "name": str(item["name"]),
            "state": str(item.get("admin1") or ""),
            "country": country,
            "lat": latitude,
            "lon": longitude
        }

    except (KeyError, TypeError, ValueError) as exc:
        raise WeatherError(
            "Location coordinates are unavailable."
        ) from exc


def find_places(query, limit=5):

    try:
        limit = max(1, min(int(limit), 10))
    except (TypeError, ValueError):
        limit = 5

    results = _geocode(query, 10)

    places = []

    for item in results:
        try:
            places.append(_format_place(item))
        except WeatherError:
            continue

    if not places:
        raise WeatherError(
            "No valid locations were found. "
            "Try including the country name."
        )

    return places[:limit]


# --------------------------------------------------
# LOCATION VALIDATION
# --------------------------------------------------

def _resolve_location(city):

    if isinstance(city, dict):

        try:

            place = {
                "name": str(city["name"]).strip(),
                "state": str(city.get("state") or ""),
                "country": str(
                    city.get("country") or ""
                ).upper(),
                "lat": float(city["lat"]),
                "lon": float(city["lon"])
            }

            if not place["name"] or not place["country"]:
                raise ValueError

            if not (
                -90 <= place["lat"] <= 90
                and -180 <= place["lon"] <= 180
            ):
                raise ValueError

        except (KeyError, TypeError, ValueError) as exc:
            raise WeatherError(
                "Invalid selected location."
            ) from exc

    else:

        results = _geocode(city, 10)
        place = _format_place(results[0])

    print("\n========== LOCATION VALIDATION ==========")
    print("City:", place["name"])
    print("State/Region:", place["state"])
    print("Country:", place["country"])
    print("Latitude:", place["lat"])
    print("Longitude:", place["lon"])
    print("=========================================\n")

    return place


# --------------------------------------------------
# GOOGLE WEATHER API
# --------------------------------------------------

def _google_request(endpoint, place, extra=None):

    _check_key()

    params = {
        "key": API_KEY,
        "location.latitude": place["lat"],
        "location.longitude": place["lon"],
        "unitsSystem": "METRIC"
    }

    if extra:
        params.update(extra)

    return _get_json(
        f"{GOOGLE_BASE}/{endpoint}",
        params
    )


# --------------------------------------------------
# NUMBER HELPERS
# --------------------------------------------------

def _number(obj, key, default=0):

    if not isinstance(obj, dict):
        return float(default)

    try:
        return float(obj.get(key, default))
    except (TypeError, ValueError):
        return float(default)


def _degrees(obj):
    return _number(obj, "degrees", 0)


# --------------------------------------------------
# WEATHER CONDITION AND ICON
# --------------------------------------------------

def _description(data):

    condition = data.get("weatherCondition") or {}

    condition_description = condition.get("description") or {}

    description = condition_description.get("text") or "Unknown"

    condition_type = str(
        condition.get("type", "")
    ).upper()

    if "THUNDERSTORM" in condition_type:
        icon = "11d"

    elif any(word in condition_type for word in (
        "SNOW", "SLEET", "ICE"
    )):
        icon = "13d"

    elif "RAIN" in condition_type or "DRIZZLE" in condition_type:
        icon = "09d" if "HEAVY" in condition_type else "10d"

    elif any(word in condition_type for word in (
        "FOG", "HAZE", "MIST"
    )):
        icon = "50d"

    elif "WIND" in condition_type:
        icon = "50d"

    elif "PARTLY" in condition_type:
        icon = "02d"

    elif "MOSTLY_CLOUDY" in condition_type:
        icon = "03d"

    elif "CLOUD" in condition_type:
        icon = "04d"

    else:
        icon = "01d"

    if not data.get("isDaytime", True):
        icon = icon.replace("d", "n")

    return description, icon


# --------------------------------------------------
# LOCAL DATE AND TIME
# --------------------------------------------------

def _local_datetime(value, timezone_name):

    if not value:
        return None

    try:

        if isinstance(value, datetime):
            parsed = value

        elif isinstance(value, str):

            value = value.strip()

            if value.endswith("Z"):
                value = value[:-1] + "+00:00"

            # Handle Google's nanosecond timestamps.
            value = re.sub(
                r"(\.\d{6})\d+(?=(?:[+-]\d{2}:\d{2})?$)",
                r"\1",
                value
            )

            parsed = datetime.fromisoformat(value)

        else:
            return None

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(
            _zone(timezone_name)
        )

    except (ValueError, TypeError, OverflowError) as exc:

        print("\n========== TIME CONVERSION ERROR ==========")
        print("Value:", repr(value))
        print("Timezone:", repr(timezone_name))
        print("Error:", repr(exc))
        print("===========================================\n")

        return None


def _format_time(value, timezone_name):

    dt = _local_datetime(value, timezone_name)

    if dt is None:
        return "N/A"

    return dt.strftime("%I:%M %p")


# --------------------------------------------------
# SUNRISE AND SUNSET
# --------------------------------------------------

def _get_sun_times(daily_data):

    sunrise = "N/A"
    sunset = "N/A"

    timezone_name = _get_timezone(daily_data)

    forecast_days = daily_data.get("forecastDays") or []

    print("\n========== SUNRISE / SUNSET DEBUG ==========")
    print("Timezone:", timezone_name)
    print("Forecast days:", len(forecast_days))

    for index, day in enumerate(forecast_days):

        sun_events = day.get("sunEvents") or {}

        print(f"Day {index + 1} sunEvents:", sun_events)

        sunrise_value = sun_events.get("sunriseTime")
        sunset_value = sun_events.get("sunsetTime")

        if sunrise_value:

            formatted_sunrise = _format_time(
                sunrise_value,
                timezone_name
            )

            if formatted_sunrise != "N/A":
                sunrise = formatted_sunrise

        if sunset_value:

            formatted_sunset = _format_time(
                sunset_value,
                timezone_name
            )

            if formatted_sunset != "N/A":
                sunset = formatted_sunset

        if sunrise != "N/A" and sunset != "N/A":
            break

    print("Final sunrise:", sunrise)
    print("Final sunset:", sunset)
    print("============================================\n")

    return sunrise, sunset


# --------------------------------------------------
# PRECIPITATION
# --------------------------------------------------

def _rain_info(data):

    precipitation = data.get("precipitation") or {}

    probability = precipitation.get("probability") or {}

    qpf = precipitation.get("qpf") or {}

    try:
        chance = int(probability.get("percent", 0) or 0)
        quantity = float(qpf.get("quantity", 0) or 0)
    except (TypeError, ValueError):
        chance = 0
        quantity = 0.0

    precipitation_type = str(
        probability.get("type", "")
    ).upper()

    if precipitation_type == "SNOW":
        description = (
            "Snow precipitation forecast. "
            "Check the weather condition for details."
        )

    elif quantity > 0:
        description = "Forecast-derived precipitation amount."

    elif chance >= 60:
        description = "High forecast probability of precipitation."

    elif chance >= 30:
        description = "Moderate forecast probability of precipitation."

    else:
        description = "Low forecast precipitation probability."

    return chance, quantity, description


# --------------------------------------------------
# DAILY FORECAST REQUEST
# --------------------------------------------------

def _daily_data(place):

    return _google_request(
        "forecast/days:lookup",
        place,
        {"days": 6}
    )


# --------------------------------------------------
# CURRENT WEATHER
# --------------------------------------------------

def get_current_weather(city):

    place = _resolve_location(city)

    current = _google_request(
        "currentConditions:lookup",
        place
    )

    daily_data = _daily_data(place)

    try:

        temperature = _degrees(
            current.get("temperature", {})
        )

        feels_like = _degrees(
            current.get("feelsLikeTemperature", {})
        )

        daily = daily_data.get("forecastDays") or []

        temp_min = 0.0
        temp_max = 0.0

        if daily:

            temp_min = _degrees(
                daily[0].get("minTemperature", {})
            )

            temp_max = _degrees(
                daily[0].get("maxTemperature", {})
            )

        description, icon = _description(current)

        wind = current.get("wind") or {}

        wind_speed = _number(
            wind.get("speed", {}),
            "value",
            0
        )

        pressure = (
            current.get("airPressure") or {}
        ).get("meanSeaLevelMillibars", 0)

        visibility = _number(
            current.get("visibility", {}),
            "distance",
            0
        )

        sunrise, sunset = _get_sun_times(daily_data)

        rain_chance, rain_amount, rain_description = (
            _rain_info(current)
        )

        result = {

            "place": dict(place),

            "city": place["name"],
            "country": place["country"],
            "state": place["state"],

            "temp": round(temperature, 1),
            "feels_like": round(feels_like, 1),

            "temp_min": round(temp_min, 1),
            "temp_max": round(temp_max, 1),

            "condition": description,
            "description": description,
            "icon": icon,

            "humidity": current.get("relativeHumidity", 0),

            "pressure": pressure,

            "wind_speed": round(wind_speed, 1),

            "visibility": round(visibility, 1),

            "sunrise": sunrise,
            "sunset": sunset,

            "rain_chance": rain_chance,
            "rain_time": None,
            "rain_description": rain_description,

            "precipitation": round(rain_amount, 2),

            "uv_index": current.get("uvIndex", 0),

            "cloud_cover": current.get("cloudCover", 0),

            "observation_time": current.get("currentTime")
        }

        print("\n========== GOOGLE WEATHER DEBUG ==========")
        print("City:", place["name"])
        print("Country:", place["country"])
        print("Coordinates:", place["lat"], place["lon"])
        print("Temperature:", result["temp"], "°C")
        print("Condition:", result["description"])
        print("Sunrise:", result["sunrise"])
        print("Sunset:", result["sunset"])
        print("Observation time:", result["observation_time"])
        print("==========================================\n")

        return result

    except (KeyError, TypeError, ValueError) as exc:

        raise WeatherError(
            "Google returned incomplete current weather data."
        ) from exc


# --------------------------------------------------
# WEATHER FORECAST
# --------------------------------------------------

def get_forecast(city):

    place = _resolve_location(city)

    hourly_data = _google_request(
        "forecast/hours:lookup",
        place,
        {"hours": 120}
    )

    daily_data = _daily_data(place)

    try:

        timezone_name = _get_timezone(hourly_data)
        local_zone = _zone(timezone_name)

        current_time = datetime.now(local_zone)

        hourly = []

        for item in hourly_data.get("forecastHours", []):

            display = item.get("displayDateTime", {}) or {}

            year = display.get("year")
            month = display.get("month")
            day = display.get("day")
            hour = display.get("hours", 0)

            if not all((year, month, day)):
                continue

            local_dt = datetime(
                year,
                month,
                day,
                hour,
                tzinfo=local_zone
            )

            if local_dt < current_time.replace(
                minute=0,
                second=0,
                microsecond=0
            ):
                continue

            condition = item.get("weatherCondition", {})

            description, icon = _description({
                "weatherCondition": condition,
                "isDaytime": item.get("isDaytime", True)
            })

            precipitation = item.get("precipitation", {}) or {}

            probability = precipitation.get("probability", {}) or {}

            hourly.append({

                "time": local_dt.strftime("%I:%M %p"),

                "temperature": round(
                    _degrees(item.get("temperature", {})),
                    1
                ),

                "condition": description,
                "description": description,
                "icon": icon,

                "rain_chance": int(
                    probability.get("percent", 0) or 0
                )
            })

        today = None
        days = []

        forecast_days = daily_data.get("forecastDays", [])

        for index, item in enumerate(forecast_days):

            daytime = item.get("daytimeForecast", {}) or {}

            nighttime = item.get("nighttimeForecast", {}) or {}

            minimum = _degrees(
                item.get("minTemperature", {})
            )

            maximum = _degrees(
                item.get("maxTemperature", {})
            )

            precipitation = daytime.get("precipitation", {}) or {}

            probability = precipitation.get("probability", {}) or {}

            chance = int(probability.get("percent", 0) or 0)

            condition_source = daytime or nighttime

            description, icon = _description({
                "weatherCondition": condition_source.get(
                    "weatherCondition", {}
                ),
                "isDaytime": True
            })

            display_date = item.get("displayDate", {}) or {}

            try:

                date_obj = datetime(
                    display_date["year"],
                    display_date["month"],
                    display_date["day"]
                )

            except (KeyError, TypeError, ValueError):
                continue

            day_data = {

                "day_name": date_obj.strftime("%A"),
                "date": date_obj.strftime("%d %b"),

                "temp_min": round(minimum, 1),
                "temp_max": round(maximum, 1),

                "condition": description,
                "description": description,
                "icon": icon,

                "rain_chance": chance
            }

            if index == 0:

                today = {
                    "temp_min": round(minimum, 1),
                    "temp_max": round(maximum, 1),
                    "rain_chance": chance,
                    "rain_time": None,
                    "description": description
                }

            else:
                days.append(day_data)

        result = {

            "place": dict(place),

            "city": place["name"],
            "country": place["country"],
            "state": place["state"],

            "today": today,
            "hourly": hourly,
            "days": days[:5]
        }

        print("\n========== GOOGLE FORECAST DEBUG ==========")
        print("City:", place["name"])
        print("Country:", place["country"])
        print("Timezone:", timezone_name)
        print("Hourly entries:", len(hourly))
        print("Daily entries:", len(days))
        print("===========================================\n")

        return result

    except (KeyError, TypeError, ValueError) as exc:

        raise WeatherError(
            "Unable to process Google's weather forecast."
        ) from exc
