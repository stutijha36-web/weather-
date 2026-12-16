
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from math import radians, sin, cos, sqrt, atan2

import requests
import config


class WeatherError(Exception):
    """Custom error for weather-related problems."""
    pass


# --------------------------------------------------
# API CONFIGURATION
# --------------------------------------------------

GEO_URL = "https://api.openweathermap.org/geo/1.0/direct"

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "WeatherReportApp/2.0"
})

MAX_TIMEOUT = 20

CITY_ALIASES = {
    "manali": "Manali,Himachal Pradesh,IN",
    "mussoorie": "Mussoorie,Uttarakhand,IN",
    "goa": "Panaji,Goa,IN",
    "seattle": "Seattle,Washington,US"
}


# --------------------------------------------------
# API REQUEST HANDLING
# --------------------------------------------------

def _get_json(url, params):

    if not config.API_KEY:
        raise WeatherError(
            "API key missing. Check OPENWEATHER_API_KEY in your .env file."
        )

    try:
        response = SESSION.get(
            url,
            params=params,
            timeout=MAX_TIMEOUT
        )

        if response.status_code == 401:
            raise WeatherError("Invalid OpenWeatherMap API key.")

        if response.status_code == 404:
            raise WeatherError("Requested location was not found.")

        if response.status_code == 429:
            raise WeatherError(
                "Weather API request limit reached. Try again later."
            )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, (dict, list)):
            raise WeatherError("Invalid response from weather service.")

        return data

    except WeatherError:
        raise

    except requests.exceptions.Timeout:
        raise WeatherError(
            "Weather service timed out. Please try again."
        )

    except requests.exceptions.ConnectionError:
        raise WeatherError("Check your internet connection.")

    except requests.exceptions.HTTPError:
        raise WeatherError("Weather service returned an HTTP error.")

    except requests.exceptions.RequestException:
        raise WeatherError("Unable to connect to weather service.")

    except ValueError:
        raise WeatherError("Weather service returned invalid data.")


# --------------------------------------------------
# UNIT CONVERSION
# --------------------------------------------------

def _units():
    return str(getattr(config, "UNITS", "metric")).lower()


def _to_celsius(value):

    value = float(value)
    units = _units()

    if units == "metric":
        return value

    if units == "imperial":
        return (value - 32) * 5 / 9

    if units == "standard":
        return value - 273.15

    raise WeatherError("Invalid UNITS setting in config.py.")


def _wind_to_kmh(speed):

    speed = float(speed)

    if _units() == "imperial":
        return speed * 1.60934

    if _units() == "standard":
        return speed * 3.6

    return speed * 3.6


# --------------------------------------------------
# CITY QUERY HANDLING
# --------------------------------------------------

def _parse_city_query(city):

    if not isinstance(city, str) or not city.strip():
        raise WeatherError("Please enter a valid city name.")

    city = city.strip()

    return CITY_ALIASES.get(city.lower(), city)


# --------------------------------------------------
# DISTANCE CALCULATION
# --------------------------------------------------

def _distance_km(lat1, lon1, lat2, lon2):

    earth_radius = 6371

    lat1 = radians(float(lat1))
    lon1 = radians(float(lon1))
    lat2 = radians(float(lat2))
    lon2 = radians(float(lon2))

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    )

    return earth_radius * 2 * atan2(
        sqrt(a),
        sqrt(1 - a)
    )


# --------------------------------------------------
# LOCATION SEARCH
# --------------------------------------------------

def find_places(query, limit=5):
    """Return a list of matching cities from OpenWeatherMap."""

    query = _parse_city_query(query)

    try:
        limit = max(1, min(int(limit), 10))
    except (TypeError, ValueError):
        limit = 5

    results = _get_json(
        GEO_URL,
        {
            "q": query,
            "limit": limit,
            "appid": config.API_KEY
        }
    )

    if not isinstance(results, list):
        raise WeatherError("Invalid location response.")

    places = []

    for item in results:

        try:
            place = {
                "name": str(item.get("name", "")),
                "state": str(item.get("state", "")),
                "country": str(item.get("country", "")),
                "lat": float(item["lat"]),
                "lon": float(item["lon"])
            }

            if not place["name"]:
                continue

            if not (
                -90 <= place["lat"] <= 90
                and -180 <= place["lon"] <= 180
            ):
                continue

            places.append(place)

        except (KeyError, TypeError, ValueError):
            continue

    return places


# --------------------------------------------------
# LOCATION RESOLUTION
# --------------------------------------------------

def _resolve_location(city):
    """Accept either a city string or a selected place dictionary."""

    # A place dictionary comes from find_places().
    if isinstance(city, dict):

        try:
            location = {
                "name": str(city["name"]),
                "state": str(city.get("state", "")),
                "country": str(city.get("country", "")),
                "lat": float(city["lat"]),
                "lon": float(city["lon"])
            }

            if not (
                -90 <= location["lat"] <= 90
                and -180 <= location["lon"] <= 180
            ):
                raise ValueError

            print("\n========== LOCATION DEBUG ==========")
            print("Selected city:", location["name"])
            print("State:", location["state"])
            print("Country:", location["country"])
            print("Latitude:", location["lat"])
            print("Longitude:", location["lon"])
            print("====================================\n")

            return location

        except (KeyError, TypeError, ValueError):
            raise WeatherError("Invalid selected location.")

    # Otherwise, geocode the city name.
    query = _parse_city_query(city)

    results = _get_json(
        GEO_URL,
        {
            "q": query,
            "limit": 5,
            "appid": config.API_KEY
        }
    )

    if not isinstance(results, list) or not results:
        raise WeatherError(
            f"Location '{city}' was not found. Please check the spelling."
        )

    # Prefer matching state and country when supplied.
    parts = [part.strip() for part in query.split(",")]

    if len(parts) >= 2:

        state_requested = parts[-2].lower()
        country_requested = parts[-1].upper()

        matching = []

        for item in results:

            item_country = item.get("country", "").upper()
            item_state = item.get("state", "").lower()

            if (
                item_country == country_requested
                and (
                    state_requested in item_state
                    or item_state in state_requested
                )
            ):
                matching.append(item)

        if matching:
            results = matching

        elif len(parts[-1]) == 2:

            matching = [
                item for item in results
                if item.get("country", "").upper() == country_requested
            ]

            if matching:
                results = matching

    location = results[0]

    try:
        location = {
            "name": str(location["name"]),
            "state": str(location.get("state", "")),
            "country": str(location.get("country", "")),
            "lat": float(location["lat"]),
            "lon": float(location["lon"])
        }

    except (KeyError, TypeError, ValueError):
        raise WeatherError("Location coordinates are unavailable.")

    print("\n========== LOCATION DEBUG ==========")
    print("Search entered:", city)
    print("Geocoding query:", query)
    print("Selected city:", location["name"])
    print("State:", location["state"])
    print("Country:", location["country"])
    print("Latitude:", location["lat"])
    print("Longitude:", location["lon"])
    print("====================================\n")

    return location


# --------------------------------------------------
# WEATHER API REQUEST
# --------------------------------------------------

def _get_weather_data(endpoint, location):

    return _get_json(
        f"{config.BASE_URL}/{endpoint}",
        {
            "lat": location["lat"],
            "lon": location["lon"],
            "appid": config.API_KEY,
            "units": config.UNITS
        }
    )


# --------------------------------------------------
# WEATHER ICON
# --------------------------------------------------

def _icon_url(icon_code):

    if not icon_code:
        return ""

    return (
        "https://openweathermap.org/img/wn/"
        f"{icon_code}@2x.png"
    )


# --------------------------------------------------
# LOCAL TIME
# --------------------------------------------------

def _local_datetime(timestamp, timezone_offset):

    return (
        datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc
        )
        + timedelta(seconds=timezone_offset)
    )


def _local_time(timestamp, timezone_offset):

    return _local_datetime(
        timestamp,
        timezone_offset
    ).strftime("%I:%M %p")


# --------------------------------------------------
# WEATHER DIAGNOSTICS
# --------------------------------------------------

def _print_weather_diagnostics(city, location, data):

    main = data.get("main", {})
    system = data.get("sys", {})
    wind = data.get("wind", {})

    timestamp = data.get("dt")
    api_coordinates = data.get("coord", {})

    observation_time = "Unavailable"
    coordinate_difference = "Unavailable"

    if timestamp:
        observation_time = datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc
        ).strftime("%Y-%m-%d %H:%M:%S UTC")

    if "lat" in api_coordinates and "lon" in api_coordinates:

        coordinate_difference = round(
            _distance_km(
                location["lat"],
                location["lon"],
                api_coordinates["lat"],
                api_coordinates["lon"]
            ),
            3
        )

    raw_temp = main.get("temp")

    temperature_c = (
        round(_to_celsius(raw_temp), 2)
        if raw_temp is not None
        else "Unavailable"
    )

    print("\n========== WEATHER API DEBUG ==========")
    print("Requested city:", city)
    print("Geocoded city:", location.get("name"))
    print("State:", location.get("state"))
    print("Country:", location.get("country"))
    print("API returned city:", data.get("name"))
    print("Geocoded coordinates:", {
        "lat": location["lat"],
        "lon": location["lon"]
    })
    print("API coordinates:", api_coordinates)
    print("Coordinate difference (km):", coordinate_difference)
    print("Configured units:", config.UNITS)
    print("Raw API temperature:", raw_temp)
    print("Converted temperature Celsius:", temperature_c)
    print("Feels like:", main.get("feels_like"))
    print("Minimum temperature:", main.get("temp_min"))
    print("Maximum temperature:", main.get("temp_max"))
    print("Humidity:", main.get("humidity"))
    print("Pressure:", main.get("pressure"))
    print("Wind speed:", wind.get("speed"))
    print("City ID:", data.get("id"))
    print("Internal base field:", data.get("base"))
    print("Observation timestamp:", timestamp)
    print("Observation time:", observation_time)
    print("=======================================\n")


# --------------------------------------------------
# RAIN PROBABILITY FOR TODAY
# --------------------------------------------------

def _get_today_rain(location):

    try:
        data = _get_weather_data("forecast", location)

        timezone_offset = data.get(
            "city", {}
        ).get("timezone", 0)

        now = datetime.now(timezone.utc)

        local_today = (
            now + timedelta(seconds=timezone_offset)
        ).date()

        upcoming = []

        for item in data.get("list", []):

            timestamp = item.get("dt")

            if not timestamp:
                continue

            forecast_utc = datetime.fromtimestamp(
                timestamp,
                tz=timezone.utc
            )

            if forecast_utc <= now:
                continue

            forecast_local = (
                forecast_utc + timedelta(seconds=timezone_offset)
            )

            if forecast_local.date() != local_today:
                continue

            probability = round(
                float(item.get("pop", 0)) * 100
            )

            upcoming.append({
                "time": forecast_local.strftime("%I:%M %p"),
                "rain_chance": probability
            })

        if not upcoming:
            return {
                "rain_chance": None,
                "rain_time": None,
                "rain_description": "No remaining forecast periods today."
            }

        highest = max(
            upcoming,
            key=lambda item: item["rain_chance"]
        )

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


# --------------------------------------------------
# CURRENT WEATHER
# --------------------------------------------------

def get_current_weather(city):
    """Get current weather for a city name or place dictionary."""

    location = _resolve_location(city)

    data = _get_weather_data("weather", location)

    try:
        main = data["main"]
        weather_list = data["weather"]

        if not weather_list:
            raise ValueError("Weather information missing.")

        weather = weather_list[0]

        wind = data.get("wind", {})
        system = data.get("sys", {})

        timezone_offset = data.get("timezone", 0)

        temperature = _to_celsius(main["temp"])
        feels_like = _to_celsius(main["feels_like"])

        temp_min = _to_celsius(
            main.get("temp_min", main["temp"])
        )

        temp_max = _to_celsius(
            main.get("temp_max", main["temp"])
        )

        _print_weather_diagnostics(
            city,
            location,
            data
        )

        rain_info = _get_today_rain(location)

        place = {
            "name": location["name"],
            "state": location["state"],
            "country": location["country"],
            "lat": location["lat"],
            "lon": location["lon"]
        }

        return {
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

            "wind_speed": round(
                _wind_to_kmh(wind.get("speed", 0)),
                1
            ),

            "visibility": round(
                data.get("visibility", 0) / 1000,
                1
            ),

            "sunrise": (
                _local_time(system["sunrise"], timezone_offset)
                if system.get("sunrise")
                else "N/A"
            ),

            "sunset": (
                _local_time(system["sunset"], timezone_offset)
                if system.get("sunset")
                else "N/A"
            ),

            "rain_chance": rain_info["rain_chance"],
            "rain_time": rain_info["rain_time"],
            "rain_description": rain_info["rain_description"]
        }

    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherError(
            "Weather information is incomplete."
        ) from exc


# --------------------------------------------------
# FIVE-DAY FORECAST
# --------------------------------------------------

def get_forecast(city):
    """Get today's remaining forecast and the next five days."""

    location = _resolve_location(city)

    data = _get_weather_data("forecast", location)

    try:
        timezone_offset = data.get(
            "city", {}
        ).get("timezone", 0)

        now = datetime.now(timezone.utc)

        local_today = (
            now + timedelta(seconds=timezone_offset)
        ).date()

        grouped_forecasts = defaultdict(list)
        today_entries = []
        hourly = []

        for item in data.get("list", []):

            timestamp = item.get("dt")

            if not timestamp:
                continue

            forecast_utc = datetime.fromtimestamp(
                timestamp,
                tz=timezone.utc
            )

            local_date_time = (
                forecast_utc + timedelta(seconds=timezone_offset)
            )

            forecast_date = local_date_time.date()

            main = item.get("main", {})
            weather_list = item.get("weather", [])

            if not weather_list or "temp" not in main:
                continue

            weather = weather_list[0]

            temperature = _to_celsius(main["temp"])

            probability = round(
                float(item.get("pop", 0)) * 100
            )

            rain_amount = item.get("rain", {}).get("3h", 0)
            snow_amount = item.get("snow", {}).get("3h", 0)

            forecast_item = {
                "datetime": local_date_time,
                "temperature": temperature,
                "weather": weather,
                "rain_chance": probability,
                "rain_amount": rain_amount,
                "snow_amount": snow_amount
            }

            if forecast_date == local_today:

                if forecast_utc > now:

                    today_entries.append(forecast_item)

                    hourly.append({
                        "time": local_date_time.strftime("%I:%M %p"),
                        "temperature": round(temperature, 1),
                        "condition": weather.get("main", "Unknown"),
                        "description": weather.get(
                            "description", ""
                        ).title(),
                        "icon": _icon_url(weather.get("icon")),
                        "rain_chance": probability
                    })

            elif forecast_date > local_today:

                grouped_forecasts[forecast_date].append(
                    forecast_item
                )

        # Today's remaining forecast.
        today = None

        if today_entries:

            highest_rain = max(
                today_entries,
                key=lambda item: item["rain_chance"]
            )

            today = {
                "temp_min": round(
                    min(item["temperature"] for item in today_entries),
                    1
                ),

                "temp_max": round(
                    max(item["temperature"] for item in today_entries),
                    1
                ),

                "rain_chance": highest_rain["rain_chance"],

                "rain_time": highest_rain["datetime"].strftime(
                    "%I:%M %p"
                ),

                "description": (
                    "Highest upcoming three-hour rain probability"
                )
            }

        # Next five forecast days.
        days = []

        for forecast_date in sorted(grouped_forecasts.keys())[:5]:

            entries = grouped_forecasts[forecast_date]

            temperatures = [
                item["temperature"]
                for item in entries
            ]

            representative = min(
                entries,
                key=lambda item: abs(
                    item["datetime"].hour - 12
                )
            )

            weather = representative["weather"]

            rain_chance = max(
                item["rain_chance"]
                for item in entries
            )

            days.append({
                "day_name": forecast_date.strftime("%A"),
                "date": forecast_date.strftime("%d %b"),

                "temp_min": round(min(temperatures), 1),
                "temp_max": round(max(temperatures), 1),

                "condition": weather.get("main", "Unknown"),
                "description": weather.get(
                    "description", ""
                ).title(),

                "icon": _icon_url(weather.get("icon")),
                "rain_chance": rain_chance
            })

        place = {
            "name": location["name"],
            "state": location["state"],
            "country": location["country"],
            "lat": location["lat"],
            "lon": location["lon"]
        }

        return {
            "place": place,

            "city": location["name"],
            "country": location["country"],
            "state": location["state"],

            "today": today,
            "hourly": hourly,
            "days": days
        }

    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherError(
            "Unable to process the weather forecast."
        ) from exc
