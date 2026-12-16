
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_FILE, override=True)

API_KEY = os.getenv("OPENWEATHER_API_KEY", "").strip()

BASE_URL = "https://api.openweathermap.org/data/2.5"
UNITS = "metric"

SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me")
DATABASE_NAME = os.getenv("DATABASE_NAME", "weather.db")
