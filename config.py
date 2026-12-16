import os

from dotenv import load_dotenv

load_dotenv()

API_KEY = os.environ.get("1a3948f9bf769be2b0dce161237709ed", "")
BASE_URL = "https://api.openweathermap.org/data/2.5"
UNITS = "metric"
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")
DATABASE_NAME = os.environ.get("DATABASE_NAME", "weather.db")