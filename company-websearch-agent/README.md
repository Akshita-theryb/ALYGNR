# Company Websearch Agent (Serper API)

Implementation of the workflow:

**Manual Form (Company Name + City)** → **Query & Search** → **Search API Serper (`Websearch.py` + `Top Results`)** → **Display**

Extracts and scores:
1. Official Website URL
2. Instagram URL
3. Facebook URL
4. X (Twitter) URL
5. LinkedIn URL

## Project Structure

- `Websearch.py` — Serper.dev Google Search API client, `QueryBuilder`, `URLExtractor`, `TopResults` ranker, and CLI.
- `app.py` — FastAPI server serving the web UI and `/api/search` endpoint.
- `static/` — Interactive Manual Form, live workflow tracker, Display cards, Top Results & Queries inspector, JSON/CSV exports, and browser search history.
- `tests/test_websearch.py` — Unit and API test suite.

## Quick Start

1. Copy `.env.example` to `.env` and add your API key from [serper.dev](https://serper.dev/):
   ```powershell
   Copy-Item .env.example .env
   ```
   (Or paste your Serper API key directly in the web form, or enable **Demo Mode** to test offline.)

2. Activate the virtual environment and start the server:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   uvicorn app:app --reload
   ```
   Open `http://127.0.0.1:8000` in your browser.

3. Or run `Websearch.py` directly from the CLI:
   ```powershell
   .\.venv\Scripts\python.exe Websearch.py "Blue Bottle Coffee" "Oakland"
   # Offline demo mode:
   .\.venv\Scripts\python.exe Websearch.py "Blue Bottle Coffee" "Oakland" --demo
   ```

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
