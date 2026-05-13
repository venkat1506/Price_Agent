from urllib.parse import quote_plus
import asyncio

from playwright.sync_api import sync_playwright

from app.scraper import browser_context_options, scrape_rendered_prices_sync


async def search_zepto(product):
    return await asyncio.to_thread(_search_zepto_sync, product)


def _search_zepto_sync(product):
    url = f"https://www.zeptonow.com/search?query={quote_plus(product)}"
    browser = None
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(**browser_context_options())
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(5000)
            prices = scrape_rendered_prices_sync(page)
        finally:
            if browser:
                browser.close()

    if not prices:
        raise RuntimeError("Zepto did not expose a live price. Set location in the browser/site and try again.")

    return [
        {
            "platform": "Zepto",
            "product": item["product"],
            "quantity": item.get("quantity"),
            "price": item["price"],
            "image_url": item.get("image_url"),
            "url": url
        }
        for item in prices[:5]
    ]
