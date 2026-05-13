# Grocery Price AI Agent

Price comparison app for grocery products across live commerce providers.

## What it does

1. Takes a product query from the UI.
2. Calls the FastAPI backend at `/ask`.
3. Fetches live product results from the enabled providers.
4. Extracts product name, quantity, price, image, and URL.
5. Compares the prices and returns the cheapest item.
6. Renders the results in Streamlit as readable product cards.

## Current Flow

`Streamlit UI -> FastAPI /ask -> app.agent.run_agent() -> provider scrapers -> price comparison -> response back to UI`

Enabled providers are controlled by `PRICE_TRACKING_PROVIDERS`.

- Default: `blinkit,zepto`
- Optional: `bigbasket,instamart`

Example:

```powershell
$env:PRICE_TRACKING_PROVIDERS="blinkit,zepto"
```

## Features

- Live scraping with Playwright
- Cheapest price comparison
- Quantity detection when the page exposes pack size
- Image extraction when the page exposes image URLs
- Clickable product URLs in the UI
- Provider fallback through a worker process when needed

## Project Structure

- `app/main.py` - FastAPI app and `/ask` endpoint
- `app/agent.py` - Orchestrates provider calls and best-price selection
- `app/blinkit.py` - Blinkit scraper
- `app/zepto.py` - Zepto scraper
- `app/bigbasket.py` - BigBasket scraper
- `app/instamart.py` - Instamart scraper
- `app/scraper.py` - Shared parsing helpers for price, quantity, and image extraction
- `app/provider_worker.py` - Worker process used for provider recovery
- `ui/streamlit_app.py` - Streamlit frontend

## Requirements

- Python 3.12+
- Playwright browser binaries

Install dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Install the Chromium browser used by Playwright:

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
```

## Execution

Start the backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the Streamlit UI:

```powershell
.\.venv\Scripts\streamlit.exe run ui\streamlit_app.py
```

## Environment Variables

- `PRICE_TRACKING_PROVIDERS` - comma-separated provider keys
- `PRICE_TRACKING_LAT` - optional latitude for location-aware scraping
- `PRICE_TRACKING_LON` - optional longitude for location-aware scraping

Examples:

```powershell
$env:PRICE_TRACKING_LAT="12.9716"
$env:PRICE_TRACKING_LON="77.5946"
$env:PRICE_TRACKING_PROVIDERS="blinkit,zepto,bigbasket,instamart"
```

## API

### `GET /ask?query=<product>`

Response shape:

```json
{
  "query": "curd",
  "best": {
    "platform": "Zepto",
    "product": "Desi farms Low Fat Dahi Pouch",
    "quantity": "1 pack (400 g)",
    "price": 19.0,
    "image_url": "https://...",
    "url": "https://www.zeptonow.com/search?query=curd"
  },
  "all_products": [
    {
      "platform": "Blinkit",
      "product": "Amul Masti Pouch Curd",
      "quantity": "390 g",
      "price": 35.0,
      "image_url": "https://...",
      "url": "https://blinkit.com/s/?q=curd"
    }
  ],
  "errors": []
}
```

## Notes

- BigBasket and Instamart may be blocked in some browser sessions and can return provider-specific errors.
- The fastest setup is to keep `PRICE_TRACKING_PROVIDERS` at the default value and use Blinkit/Zepto only.
- If you want location-accurate results, set the latitude and longitude before starting the backend.
