from collections import Counter
from datetime import datetime,timedelta,timezone
import requests
import config


class WeatherError(Exception):
    pass

def  _to_local_time(timestamp,tz_offset):
    utc_time= datetime.fromtimestamp(timestamp,tz=timezone.utc)
    return utc_time + timedelta(seconds=tz_offset)
def _call_api(endpoint, city):
    if not config.API_KEY:
        raise WeatherError("API key is missing. Add OPENWEATHER_API_KEY to your .env file (or to the Vercel settings).")

    url = f"{config.BASE_URL}/{endpoint}"
    params = {
        "q": city,
        "appid": config.API_KEY,
        "units": config.UNITS,
    }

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
        raise WeatherError(f'City "{city}" not found. Please check the spelling.')
    if response.status_code == 401:
        raise WeatherError("Invalid API key, or the key is not activated yet. Please wait and try again.")
    if response.status_code == 429:
        raise WeatherError("Too many requests. Please wait a minute and try again.")

    raise WeatherError(f"Weather server error (code {response.status_code}). Please try again later.")

def _icon_url(icon_code):
    return f"https://openweathermap.org/img/wn/{icon_code}@2x.png"


def get_current_weather(city):
    city=(city or "").strip()
    if not city:
        raise WeatherError("Please enter a city name..")

    data=_call_api("weather",city)

    try:
        tz=data["timezone"]
        weather=data["weather"][0]
        main=data["main"]

        return{
            "city":data["name"],"country":data["sys"].get("country",""),"temp":round(main["temp"]),"feels_like":round(main["feels_like"]),"temp_min":round(main["temp_min"]),"temp_max":round(main["temp_max"]),"condition":weather["main"],
            "description":weather["description"].title(),"icon":_icon_url(weather["icon"]),"humidity":main["humidity"],"pressure":main["pressure"],"wind_speed":round(data["wind"]["speed"]*3.6,1),"visibility":round(data.get("visibility",0)/1000,1),"sunrise":_to_local_time(data["sys"]["sunrise"],tz).strftime("%I:%M %p"),"sunset":_to_local_time(data["sys"]["sunset"],tz).strftime("%I:%M %p")

        }
    except(KeyError,IndexError,TypeError):
        raise WeatherError("Unexpected response received from the weather server")


def get_forecast(city):
    city=(city or "").strip()
    if not city:
        raise WeatherError("Please enter a city name")

    data=_call_api("forecast",city)

    try:
        tz=data["city"]["timezone"]

        today=(datetime.now(timezone.utc) + timedelta(seconds=tz)).date()

        days={}
        for item in data["list"]:
            day=_to_local_time(item["dt"],tz).date()
            if day==today:
                continue
            days.setdefault(day,[]).append(item)

        forecast=[]
        for day in sorted(days)[:5]:
            items=days[day]

            temps=[i["main"]["temp"] for i in items]

            rain_chance=max(i.get("pop",0) for i in items)

            conditions=[i["weather"][0]["main"]for i in items]
            common_condition=Counter(conditions).most_common(1)[0][0]
            chosen=next(i for i in items if i["weather"][0]["main"]== common_condition)

            icon_code=chosen["weather"][0]["icon"][:-1]+ "d"

            forecast.append({
                "day_name":day.strftime("%A"),"date":day.strftime("%d %b"),"temp_min":round(min(temps)),"temp_max":round(max(temps)),
                "condition":common_condition,"description":chosen["weather"][0]["description"].title(),"icon":_icon_url(icon_code),"rain_chance":round(rain_chance*100),
            })

        return{
            "city":data["city"]["name"],"country":data["city"].get("country",""),"days":forecast,
        }

    except(KeyError,IndexError,TypeError,StopIteration):
        raise WeatherError("Unexpected error")