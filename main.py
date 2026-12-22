from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from adk_agent.weather_app.tools import server, get_weather, location

transport = server.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    async with server.session_manager.run():
        yield


app = FastAPI(title="Weather MCP Agent", lifespan=lifespan)
app.mount("/tools", transport)


class Query(BaseModel):
    query: str = Field(min_length=2, max_length=160)
    units: Literal["metric", "imperial"] = "metric"


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/query")
async def query(body: Query):
    result = await get_weather(location(body.query), body.units)
    if "error" in result:
        return JSONResponse(result, status_code=503 if result.get("unavailable") else 422)
    stamp = datetime.fromtimestamp(result["observed_at"], timezone.utc)
    result["answer"] = (
        f"{result['city']} · {result['temperature']}{result['unit']} · {result['condition']}\n"
        f"Humidity {result['humidity']}% · Wind {result['wind']} {result['wind_unit']}\n"
        f"{result['suggestion']}\n{stamp:%d %b %Y, %H:%M UTC}"
        + (" · cached" if result["cached"] else "")
    )
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
