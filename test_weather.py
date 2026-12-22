import time
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from main import app
from adk_agent.weather_app import tools

CITY = dict(name="Ahmedabad", country="India", country_code="IN", admin1="Gujarat",
            latitude=23.03, longitude=72.58)


class WeatherTests(unittest.TestCase):
    def setUp(self):
        tools.cache.clear()
        self.client = TestClient(app)
        self.current = dict(time=int(time.time()), temperature_2m=30, relative_humidity_2m=76,
                            weather_code=61, wind_speed_10m=16)
        self.rows = [CITY]
        self.calls = []

        def provider(req):
            self.calls.append(req)
            if req.url.host.startswith("geocoding"):
                return httpx.Response(200, json={"results": self.rows})
            return httpx.Response(200, json={"current": self.current})

        factory = httpx.AsyncClient
        mock = patch.object(httpx, "AsyncClient", side_effect=lambda **kw: factory(
            transport=httpx.MockTransport(provider), trust_env=False, **kw))
        mock.start()
        self.addCleanup(mock.stop)

    def ask(self, city="What is the weather in Ahmedabad today?", units="metric"):
        return self.client.post("/query", json={"query": city, "units": units})

    def test_metric_mcp_and_cache(self):
        data = self.ask().json()
        self.assertEqual(self.calls[0].url.params["name"], "ahmedabad")
        self.assertIn("umbrella", data["answer"])
        self.assertIn("UTC", data["answer"])
        self.assertTrue(self.ask().json()["cached"])
        self.assertEqual(len(self.calls), 2)
        with patch.object(tools, "cache", {("ahmedabad", "metric"): (time.monotonic()-301, data)}):
            self.assertFalse(self.ask().json()["cached"])

    def test_units(self):
        self.assertEqual(self.ask("Ahmedabad weather", "imperial").json()["temperature"], 86)

    def test_ambiguous_and_resolve(self):
        self.rows.append(dict(CITY, country="Other", admin1="East", country_code="OT"))
        result = self.ask()
        self.assertEqual(result.status_code, 422)
        self.assertEqual(len(result.json()["choices"]), 2)
        self.assertEqual(self.ask(result.json()["choices"][0]).status_code, 200)

    def test_stale(self):
        self.current["time"] -= 3700
        self.assertIn("stale", self.ask().json()["error"])

    def test_unknown_city(self):
        self.rows.clear()
        self.assertEqual(self.ask().status_code, 422)

    def test_invalid(self):
        for city in ("", "tomorrow", "weather", "a"*161):
            self.assertEqual(self.ask(city).status_code, 422)

    def test_timeout(self):
        with patch.object(tools, "fetch", side_effect=httpx.ReadTimeout("timeout")):
            self.assertEqual(self.ask().status_code, 503)

    def test_malformed(self):
        self.current["relative_humidity_2m"] = 120
        self.assertEqual(self.ask().status_code, 503)

    def test_ui(self):
        self.assertIn("Weather MCP", self.client.get("/").text)
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_http_mcp(self):
        import asyncio
        import sys
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def verify_stdio():
            params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
            async with stdio_client(params) as io:
                async with ClientSession(*io) as client:
                    await client.initialize()
                    result = await client.call_tool("current_weather", {"city": ""})
                    self.assertIn("error", result.structuredContent)

        asyncio.run(verify_stdio())
        with TestClient(app, base_url="http://localhost:8080") as client:
            data = client.post("/tools/mcp", headers={"Accept": "application/json, text/event-stream"},
                               json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            self.assertEqual(data.json()["result"]["tools"][0]["name"], "current_weather")
