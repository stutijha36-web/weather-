import os

from dotenv import load_dotenv

load_dotenv()

API_KEY = os.environ.get("OPENWEATHER_API_KEY", "")
BASE_URL = "https://api.openweathermap.org/data/2.5"
GEO_URL = "https://api.openweathermap.org/geo/1.0/direct"
UNITS = "metric"
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")