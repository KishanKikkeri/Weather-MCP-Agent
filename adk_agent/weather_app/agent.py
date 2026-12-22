import os
from google.adk.agents import LlmAgent
from .tools import get_weather

root_agent = LlmAgent(
    name="weather_agent", model=os.getenv("MODEL", "gemini-2.5-flash"),
    instruction=(
        "Answer only current weather questions. Call get_weather with the city and units. "
        "Offer returned choices on ambiguity. Never guess missing measurements or give "
        "forecasts. Include location, units, observation time, Open-Meteo attribution and suggestion."
    ), tools=[get_weather],
)
