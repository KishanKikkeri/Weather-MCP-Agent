"""Open-Meteo adapter and the agent's in-process MCP client."""
from typing import Any
import re
import logging
import time

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

server = FastMCP("Weather", stateless_http=True, json_response=True)
logging.getLogger("httpx").setLevel(logging.WARNING)
cache = {}
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
CODES = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Freezing fog",
    **dict.fromkeys([51, 53, 55], "Drizzle"),
    **dict.fromkeys([56, 57, 66, 67], "Freezing rain"),
    **dict.fromkeys([61, 63, 65], "Rain"),
    **dict.fromkeys([71, 73, 75, 77, 85, 86], "Snow"),
    **dict.fromkeys([80, 81, 82], "Rain showers"),
    **dict.fromkeys([95, 96, 99], "Thunderstorms"),
}


def location(query: str) -> str:
    query = " ".join(query.split()).strip(" ?!.")
    if re.search(r"\b(tomorrow|yesterday|week|forecast|next|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", query, re.I):
        return ""
    query = re.sub(r"^(?:what(?:'s| is) |how(?:'s| is) |show me |tell me |get )?(?:the )?(?:current )?(?:weather|temperature|conditions)(?: like)?(?: in| for| at)?\s*", "", query, flags=re.I)
    query = re.sub(r"(?:\s+(?:weather|today|now|right now|please))+$", "", query, flags=re.I)
    return query.strip()


def label(row):
    return ", ".join(dict.fromkeys(x for x in (row["name"], row.get("admin1"), row.get("country")) if x))


async def fetch(client, endpoint, params):
    response = await client.get(endpoint, params=params)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Invalid provider payload")
    return data


def number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError("Invalid measurement")
    return value


@server.tool()
async def current_weather(city: str, units: str = "metric") -> dict[str, Any]:
    """Get current conditions for City[, State][, Country]. Units are metric or imperial."""
    if units not in ("metric", "imperial") or not 2 <= len(city.strip()) <= 100:
        return {"error": "Enter a city and select metric or imperial units."}
    key = (city.strip().casefold(), units)
    inserted, hit = cache.get(key, (0, None))
    if hit and time.monotonic() - inserted < 300 and time.time() - hit["observed_at"] <= 3600:
        return dict(hit, cached=True)
    parts = [p.strip() for p in key[0].split(",") if p.strip()]
    if not parts or len(parts[0]) < 2:
        return {"error": "Enter a city name."}
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
            data = await fetch(client, GEOCODE, {"name": parts[0], "count": 20, "language": "en"})
            matches = {}
            for row in data.get("results", []):
                fields = {str(row.get(k, "")).casefold() for k in ("admin1", "country", "country_code")}
                if all(term in fields for term in parts[1:]):
                    matches.setdefault(label(row), row)
            if not matches:
                return {"error": "No matching city. Try City, Country."}
            exact = {k: v for k, v in matches.items() if v["name"].casefold() == parts[0]}
            matches = exact or matches
            if len(matches) > 1:
                return {"error": "Choose a location.", "choices": list(matches)[:6]}
            name, row = next(iter(matches.items()))
            payload = await fetch(client, FORECAST, {
                "latitude": number(row["latitude"], -90, 90),
                "longitude": number(row["longitude"], -180, 180),
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                "timeformat": "unixtime",
            })
        cur = payload["current"]
        stamp = number(cur["time"], 0, 1e11)
        if not -300 <= time.time() - stamp <= 3600:
            return {"error": "Provider data is stale or incorrectly dated.", "unavailable": True}
        temp = number(cur["temperature_2m"], -110, 70)
        wind = number(cur["wind_speed_10m"], 0, 550)
        humidity = number(cur["relative_humidity_2m"], 0, 100)
        code = cur["weather_code"]
        condition = CODES[code]
        tip = "Check local alerts before travel." if code >= 95 else (
            "Carry an umbrella." if 51 <= code <= 67 or 80 <= code <= 82 else
            "Plan for the heat." if temp > 35 else "Bring a warm layer." if temp < 10 else "Check conditions again before heading out."
        )
        imperial = units == "imperial"
        result = dict(city=name, observed_at=stamp, condition=condition, humidity=humidity,
                      temperature=round(temp * 1.8 + 32 if imperial else temp, 1),
                      unit="°F" if imperial else "°C", wind=round(wind / 1.609344 if imperial else wind, 1),
                      wind_unit="mph" if imperial else "km/h", suggestion=tip, cached=False,
                      source="https://open-meteo.com/")
        if len(cache) >= 256:
            cache.pop(next(iter(cache)))
        cache[key] = (time.monotonic(), result)
        return result
    except (httpx.HTTPError, ImportError, ValueError, TypeError, KeyError, AttributeError):
        return {"error": "Weather service unavailable. Please retry.", "unavailable": True}


async def get_weather(city: str, units: str = "metric") -> dict[str, Any]:
    """Look up a city through MCP. Ask for clarification when choices are returned."""
    async with create_connected_server_and_client_session(server) as session:
        result = await session.call_tool("current_weather", {"city": city, "units": units})
        if result.isError or result.structuredContent is None:
            return {"error": "Weather tool unavailable.", "unavailable": True}
        return result.structuredContent
