from datetime import timedelta

from flask import Flask, render_template, request, session, redirect, url_for

import config
import search_history
from weather_services import get_current_weather, get_forecast, WeatherError 

app = Flask(__name__, static_folder="public", static_url_path="")
app.secret_key = config.SECRET_KEY
app.permanent_session_lifetime = timedelta(days=30)


@app.context_processor
def add_last_city():
    return {"last_city": session.get("last_city")}


def pick_city():
    return request.args.get("city") or session.get("last_city")


@app.route("/")
def index():
    city = request.args.get("city")
    weather = None
    error = None

    if city is not None:
        try:
            weather = get_current_weather(city)
            search_history.save_search(weather["city"], weather["country"])
            session["last_city"] = weather["city"]
        except WeatherError as e:
            error = str(e)

    return render_template(
        "index.html",
        weather=weather,
        error=error,
        searched_city=city,
        recent=search_history.get_recent_searches(5),
    )


@app.route("/details")
def details():
    city = pick_city()
    weather = None
    error = None

    if not city:
        error = "No city selected yet. Please search for a city on the Home page first."
    else:
        try:
            weather = get_current_weather(city)
            session["last_city"] = weather["city"]
        except WeatherError as e:
            error = str(e)

    return render_template("details.html", weather=weather, error=error)


@app.route("/forecast")
def forecast():
    city = pick_city()
    forecast_data = None
    error = None

    if not city:
        error = "No city selected yet. Please search for a city on the Home page first."
    else:
        try:
            forecast_data = get_forecast(city)
            session["last_city"] = forecast_data["city"]
        except WeatherError as e:
            error = str(e)

    return render_template("forecast.html", forecast_data=forecast_data, error=error)


@app.route("/history")
def history():
    return render_template("history.html", searches=search_history.get_recent_searches(15))


@app.route("/history/delete/<int:search_id>", methods=["POST"])
def delete_history_item(search_id):
    search_history.delete_search(search_id)
    return redirect(url_for("history"))


@app.route("/history/clear", methods=["POST"])
def clear_history():
    search_history.clear_history()
    return redirect(url_for("history"))


if __name__ == "__main__":
    app.run(debug=True)