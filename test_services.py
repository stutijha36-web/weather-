from weather_services import get_current_weather, get_forecast, WeatherError

try:
    print("--- Current Weather ---")
    print(get_current_weather("Delhi"))

    print("--- Forecast ---")
    forecast = get_forecast("Delhi")
    for day in forecast["days"]:
        print(day)
except WeatherError as e:
    print("Error:", e)