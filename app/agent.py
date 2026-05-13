import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from app.bigbasket import search_bigbasket
from app.blinkit import search_blinkit
from app.compare import get_best_price
from app.instamart import search_instamart
from app.zepto import search_zepto

PROVIDERS = {
    "blinkit": ("Blinkit", search_blinkit),
    "zepto": ("Zepto", search_zepto),
    "bigbasket": ("BigBasket", search_bigbasket),
    "instamart": ("Instamart", search_instamart),
}

DEFAULT_PROVIDER_KEYS = ("blinkit", "zepto")

def format_provider_error(platform, error):
    message = str(error).strip()
    if not message:
        message = repr(error).strip()
    if "Executable doesn't exist" in message and "playwright install" in message:
        return f"{platform}: Playwright browser is not installed. Run: python -m playwright install chromium"
    message = message.encode("ascii", errors="backslashreplace").decode("ascii").strip()
    return f"{platform}: {message or 'Provider check failed.'}"

def _venv_python():
    root = Path(__file__).resolve().parents[1]
    venv_python = root / ".venv" / "Scripts" / "python.exe"
    if venv_python.exists():
        return str(venv_python)
    return sys.executable

def _run_provider_worker(provider, query):
    process = subprocess.run(
        [_venv_python(), "-m", "app.provider_worker", provider, query],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
        check=False,
    )
    output = (process.stdout or "").strip()
    if not output:
        error = (process.stderr or "").strip()
        raise RuntimeError(error or f"{provider} worker failed with exit code {process.returncode}")

    payload = json.loads(output)
    if not payload.get("ok"):
        raise RuntimeError(payload.get("error") or f"{provider} worker failed")
    return payload["products"]

async def recover_provider(provider, query, error):
    if not isinstance(error, NotImplementedError):
        return error
    try:
        return await asyncio.to_thread(_run_provider_worker, provider, query)
    except Exception as worker_error:
        return worker_error

def enabled_providers():
    requested = os.getenv("PRICE_TRACKING_PROVIDERS")
    if not requested:
        keys = DEFAULT_PROVIDER_KEYS
    else:
        keys = tuple(item.strip().lower() for item in requested.split(",") if item.strip())

    return [
        (key, PROVIDERS[key])
        for key in keys
        if key in PROVIDERS
    ]

async def run_agent(query):
    query = query.strip()
    if not query:
        return {
            "query": query,
            "best": None,
            "all_products": [],
            "errors": ["Please enter a product name."]
        }

    provider_items = enabled_providers()
    if not provider_items:
        provider_items = [(key, PROVIDERS[key]) for key in DEFAULT_PROVIDER_KEYS]

    results = await asyncio.gather(
        *(search(query) for _, (_, search) in provider_items),
        return_exceptions=True
    )

    recovered_results = await asyncio.gather(
        *(
            recover_provider(provider_key, query, result)
            if isinstance(result, Exception) else asyncio.sleep(0, result)
            for (provider_key, _), result in zip(provider_items, results)
        )
    )

    products = []
    errors = []
    for (_, (platform, _)), platform_result in zip(provider_items, recovered_results):
        if isinstance(platform_result, Exception):
            errors.append(format_provider_error(platform, platform_result))
            continue
        products.extend(platform_result)

    best = get_best_price(products)
    return {
        "query": query,
        "best": best,
        "all_products": products,
        "errors": errors
    }
