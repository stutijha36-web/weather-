import requests
from datetime import datetime, timedelta, timezone

import config

WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle",
    56: "Freezing drizzle", 57: "Freezing drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Rain showers", 81: "Rain showers", 82: "Violent rain showers",
    85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorm", 96: "Thunderstorm with hail",
    99: "Thunderstorm with hail",
}


def openweather(lat, lon):
    r = requests.get(
        f"{config.BASE_URL}/weather",
        params={"lat": lat, "lon": lon, "units": "metric", "appid": config.API_KEY},
        timeout=10,
    )
    if r.status_code != 200:
        return f"error {r.status_code}"
    d = r.json()
    when = datetime.fromtimestamp(d["dt"], tz=timezone.utc) + timedelta(seconds=d["timezone"])
    return (
        f'{d["main"]["temp"]:.1f} C (feels {d["main"]["feels_like"]:.1f}), '
        f'{d["weather"][0]["description"]}, data time {when.strftime("%I:%M %p")} local'
    )


def openmeteo(lat, lon):
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min",
            "timezone": "auto",
            "forecast_days": 1,
        },
        timeout=10,
    )
    if r.status_code != 200:
        return f"error {r.status_code}"
    d = r.json()
    c = d["current"]
    when = datetime.fromisoformat(c["time"])
    return (
        f'{c["temperature_2m"]:.1f} C (feels {c["apparent_temperature"]:.1f}), '
        f'{WMO.get(c["weather_code"], "code " + str(c["weather_code"]))}, '
        f'today high/low {d["daily"]["temperature_2m_max"][0]:.0f}/{d["daily"]["temperature_2m_min"][0]:.0f}, '
        f'data time {when.strftime("%I:%M %p")} local, elevation used {d.get("elevation", "?")} m'
    )


while True:
    city = input("\nCity to check (or press Enter to stop): ").strip()
    if not city:
        break

    r = requests.get(
        config.GEO_URL,
        params={"q": city, "limit": 3, "appid": config.API_KEY},
        timeout=10,
    )
    places = r.json() if r.status_code == 200 else []
    if not places:
        print("No place found. Status:", r.status_code)
        continue

    for number, p in enumerate(places, 1):
        label = ", ".join(x for x in [p["name"], p.get("state", ""), p.get("country", "")] if x)
        print(f"\nMatch {number}: {label}  (lat {p['lat']:.3f}, lon {p['lon']:.3f})")
        print("   OpenWeatherMap :", openweather(p["lat"], p["lon"]))
        print("   Open-Meteo     :", openmeteo(p["lat"], p["lon"]))

    print("\nNow search the same place on Google and note its temperature and weather.")