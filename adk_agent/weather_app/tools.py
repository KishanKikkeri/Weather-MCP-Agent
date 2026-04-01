import os
import requests
import dotenv

dotenv.load_dotenv()

def get_weather(city: str):
    api_key = os.getenv("WEATHER_API_KEY")

    url = f"https://weather.visualcrossing.com/VisualCrossingWebServices/rest/services/timeline/{city}?unitGroup=metric&key={api_key}&contentType=json"

    try:
        res = requests.get(url).json()

        current = res["currentConditions"]

        return {
            "city": city,
            "temperature": current["temp"],
            "condition": current["conditions"],
            "humidity": current["humidity"]
        }

    except Exception:
        return {
            "error": "Could not fetch weather data"
        }