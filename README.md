# Weather MCP Agent

Ask for current conditions by city in a browser, through FastAPI, from any MCP client or through an optional Google ADK agent. The default experience needs no model key. It uses [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api) and [weather data](https://open-meteo.com/en/docs), including location data from GeoNames. Check the provider's usage terms before commercial deployment.

## Run locally

From the repository root with Python 3.12, in a POSIX shell

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
python main.py
```

Visit http://localhost:8080 for the UI or /docs for OpenAPI. GET /health is a liveness check only. In another terminal

```sh
curl -sS localhost:8080/query -H 'Content-Type: application/json' -d '{"query":"Ahmedabad, Gujarat, India","units":"metric"}'
```

Use a city, “Ahmedabad weather” or “What is the weather in London?” with metric or imperial units. A successful response contains an answer, Unix timestamp in seconds, measurements, condition, suggestion, cache flag and attribution. The timestamp represents the provider's current model interval. This service does not provide forecasts or emergency guidance.

- **422** means check input or resubmit one of the returned choices. The geocoder searches up to 20 candidates and groups identical display labels.
- **503** means unavailable, invalid or stale data. Observations older than an hour are rejected. Cache entries expire in five minutes and are scoped to a single process, location and unit system.
- A network connection to both provider endpoints is required. The test suite uses controlled HTTP responses, including timeouts, and starts an actual stdio client.

## MCP and Gemini

The API calls the same current_weather tool through an in-memory MCP session. For stdio, configure the MCP host to run the absolute path to the virtual environment's Python with the absolute path to mcp_server.py as its argument. For local Streamable HTTP, connect to http://localhost:8080/tools/mcp while the app is running. The SDK restricts HTTP MCP host headers to loopback by default. The browser and /query use the internal session even on Cloud Run.

To use free-form prompts, install requirements-adk.txt, export the settings in .env.example with your own project and use Application Default Credentials. Run `adk web adk_agent` from the root and select weather_app. The optional model may incur charges. The default API uses deterministic query parsing.

## Container and private deployment

```sh
docker build -t weather-mcp .
docker run --rm -p 127.0.0.1:8080:8080 weather-mcp
gcloud run deploy weather-mcp --source . --region asia-south1 --no-allow-unauthenticated
```

Select a billing-enabled project and configure IAM before deployment. Use an authenticated Cloud Run proxy for the web app. Keep access private or add per-user quotas before exposing provider calls publicly. In production, verify /health and a real city response separately. No credentials are bundled.
