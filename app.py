
from datetime import timedelta

from flask import (
    Flask,
    render_template,
    request,
    session,
    redirect,
    url_for
)

import config
import search_history

from weather_services import (
    find_places,
    get_current_weather,
    get_forecast,
    WeatherError
)


app = Flask(
    __name__,
    static_folder="public",
    static_url_path=""
)

app.secret_key = config.SECRET_KEY
app.permanent_session_lifetime = timedelta(days=30)


# --------------------------------------------------
# TEMPLATE FILTERS
# --------------------------------------------------

@app.template_filter("label")
def place_label(place):
    if not isinstance(place, dict):
        return ""

    parts = [
        place.get("name", ""),
        place.get("state", ""),
        place.get("country", "")
    ]

    return ", ".join(
        str(part) for part in parts if part
    )


@app.context_processor
def add_last_place():
    return {
        "last_place": session.get("last_place")
    }


# --------------------------------------------------
# LOCATION HELPERS
# --------------------------------------------------

def same_spot(a, b):
    try:
        return (
            round(float(a["lat"]), 2) == round(float(b["lat"]), 2)
            and
            round(float(a["lon"]), 2) == round(float(b["lon"]), 2)
        )
    except (KeyError, TypeError, ValueError):
        return False


def place_from_args():
    try:
        lat = float(request.args.get("lat", ""))
        lon = float(request.args.get("lon", ""))
    except (TypeError, ValueError):
        return None

    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None

    return {
        "name": request.args.get("name", "")[:80],
        "state": request.args.get("state", "")[:80],
        "country": request.args.get("country", "")[:4],
        "lat": round(lat, 4),
        "lon": round(lon, 4)
    }


def pick_place():
    return place_from_args() or session.get("last_place")


# --------------------------------------------------
# HOME / CITY SEARCH
# --------------------------------------------------

@app.route("/")
def index():

    query = request.args.get("city")
    place = place_from_args()

    matches = []
    weather = None
    error = None
    others = []

    try:

        if place is None and query is not None:

            query = query.strip()

            if not query:
                raise WeatherError(
                    "Please enter a valid city name."
                )

            # find_places returns a list.
            matches = find_places(query)

            if not matches:
                raise WeatherError(
                    f"City '{query}' was not found. "
                    "Please check the spelling."
                )

            # Select the first matching location.
            place = matches[0]

        if place is not None:

            # Pass the selected location dictionary.
            weather = get_current_weather(place)

            # Store the normalized location returned by the service.
            place = weather["place"]

            session.permanent = True
            session["last_place"] = place

            search_history.save_search(place)

            # Find other matching locations if needed.
            if not matches:
                try:
                    matches = find_places(place["name"])
                except WeatherError:
                    matches = []

            others = [
                item for item in matches
                if not same_spot(item, place)
            ]

    except WeatherError as exc:
        error = str(exc)

    except Exception as exc:
        app.logger.exception("Unexpected error on home page")
        error = "Something went wrong while loading weather. Please try again."

    if query is not None:
        box_text = query
    elif weather:
        box_text = weather["place"]["name"]
    else:
        box_text = ""

    return render_template(
        "index.html",
        weather=weather,
        error=error,
        searched_city=box_text,
        others=others,
        recent=search_history.get_recent_searches(5)
    )


# --------------------------------------------------
# WEATHER DETAILS
# --------------------------------------------------

@app.route("/details")
def details():

    place = pick_place()
    weather = None
    error = None

    if not place:

        error = (
            "No city selected yet. "
            "Please search for a city on the Home page first."
        )

    else:

        try:
            weather = get_current_weather(place)
            session["last_place"] = weather["place"]

        except WeatherError as exc:
            error = str(exc)

        except Exception:
            app.logger.exception("Details page error")
            error = "Unable to load weather details."

    return render_template(
        "details.html",
        weather=weather,
        error=error
    )


# --------------------------------------------------
# WEATHER FORECAST
# --------------------------------------------------

@app.route("/forecast")
def forecast():

    place = pick_place()
    forecast_data = None
    error = None

    if not place:

        error = (
            "No city selected yet. "
            "Please search for a city on the Home page first."
        )

    else:

        try:
            forecast_data = get_forecast(place)
            session["last_place"] = forecast_data["place"]

        except WeatherError as exc:
            error = str(exc)

        except Exception:
            app.logger.exception("Forecast page error")
            error = "Unable to load the weather forecast."

    return render_template(
        "forecast.html",
        forecast_data=forecast_data,
        error=error
    )


# --------------------------------------------------
# SEARCH HISTORY
# --------------------------------------------------

@app.route("/history")
def history():

    searches = search_history.get_recent_searches(10)

    return render_template(
        "history.html",
        searches=searches
    )


@app.route("/history/delete/<int:search_id>", methods=["POST"])
def delete_history_item(search_id):

    search_history.delete_search(search_id)

    return redirect(url_for("history"))


@app.route("/history/clear", methods=["POST"])
def clear_history():

    search_history.clear_history()

    return redirect(url_for("history"))


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True)
