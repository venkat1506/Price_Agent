import json
import os
import re
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

PRICE_PATTERN = re.compile(r"(?:\u20b9|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.IGNORECASE)
MRP_PATTERN = re.compile(r"\b(?:MRP|Maximum Retail Price)\b", re.IGNORECASE)
BLOCKED_PATTERN = re.compile(r"\b(access denied|blocked|cloudflare ray id)\b", re.IGNORECASE)
UNAVAILABLE_PATTERN = re.compile(r"\b(something went wrong|try again|come back later)\b", re.IGNORECASE)
BAD_PRODUCT_NAMES = {
    "add",
    "buy",
    "cart",
    "delivery",
    "login",
    "off",
    "premium",
    "product",
    "search",
    "select location",
    "showing results",
    "your cart is empty",
}
QUANTITY_PATTERN = re.compile(
    r"^\d+(?:\.\d+)?\s*(?:g|kg|ml|l|ltr|litre|litres|pc|pcs|piece|pieces|pack|packs)\b",
    re.IGNORECASE
)
INLINE_QUANTITY_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:g|kg|ml|l|ltr|litre|litres|pc|pcs|piece|pieces|pack|packs)\b",
    re.IGNORECASE
)

def parse_price(value):
    if value is None:
        return None
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    if not isinstance(value, str):
        return None

    match = PRICE_PATTERN.search(value)
    if not match:
        return None
    return float(match.group(1).replace(",", ""))

def find_prices_in_text(text):
    prices = []
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    for index, line in enumerate(lines):
        if MRP_PATTERN.search(line):
            continue

        price = parse_price(line)
        if price is None:
            continue
        if index > 0 and parse_price(lines[index - 1]) is not None:
            continue
        if index + 1 < len(lines) and lines[index + 1].lower() == "off":
            continue

        context = " ".join(lines[max(0, index - 3): index + 4])
        if MRP_PATTERN.search(context):
            continue

        if index > 0 and lines[index - 1].lower() == "add":
            product = _next_product_name(lines, index) or _best_product_name(lines, index)
        else:
            product = _best_product_name(lines, index) or _next_product_name(lines, index)

        prices.append({
            "price": price,
            "product": product,
            "quantity": _quantity_near_product(lines, product),
        })

    return prices

def find_prices_in_json(value):
    prices = []

    def walk(node, context):
        if isinstance(node, dict):
            next_context = context.copy()
            for key, item in node.items():
                key_lower = str(key).lower()
                if key_lower in {"name", "title", "productname", "displayname", "product_name"} and isinstance(item, str):
                    next_context["product"] = item
                if key_lower in {"quantity", "weight", "unit", "packsize", "pack_size", "size"} and isinstance(item, str):
                    next_context["quantity"] = item
                if is_image_key(key_lower):
                    image_url = extract_image_url(item)
                    if image_url:
                        next_context["image_url"] = image_url
                if "price" in key_lower and "mrp" not in key_lower:
                    price = parse_price(item)
                    if price is not None:
                        prices.append({
                            "price": price,
                            "product": next_context.get("product") or "Product",
                            "quantity": next_context.get("quantity"),
                            "image_url": next_context.get("image_url"),
                        })
                walk(item, next_context)
        elif isinstance(node, list):
            for item in node:
                walk(item, context)

    walk(value, {})
    return prices

async def scrape_rendered_prices(page):
    prices = []
    body_text = await page.locator("body").inner_text(timeout=5000)
    if BLOCKED_PATTERN.search(body_text):
        raise RuntimeError("Provider blocked this browser session. Open the site normally or use an official API.")
    if UNAVAILABLE_PATTERN.search(body_text):
        raise RuntimeError("Provider page did not render search results. Set location in the browser/site and try again.")

    for script in await page.locator("script[type='application/json'], script#__NEXT_DATA__").all():
        try:
            content = await script.text_content()
            if content:
                prices.extend(find_prices_in_json(json.loads(content)))
        except (json.JSONDecodeError, PlaywrightTimeoutError):
            continue

    prices.extend(find_prices_in_text(body_text))
    image_map = await extract_product_images(page)

    unique = {}
    for item in prices:
        price = item["price"]
        product = item.get("product") or "Product"
        if not is_valid_product_name(product):
            continue
        quantity = item.get("quantity") or extract_inline_quantity(product)
        unique[(product, quantity, price)] = {
            "product": product,
            "quantity": quantity,
            "price": price,
            "image_url": item.get("image_url") or image_map.get(product),
        }
    return list(unique.values())


def scrape_rendered_prices_sync(page):
    prices = []
    body_text = page.locator("body").inner_text(timeout=5000)
    if BLOCKED_PATTERN.search(body_text):
        raise RuntimeError("Provider blocked this browser session. Open the site normally or use an official API.")
    if UNAVAILABLE_PATTERN.search(body_text):
        raise RuntimeError("Provider page did not render search results. Set location in the browser/site and try again.")

    for script in page.locator("script[type='application/json'], script#__NEXT_DATA__").all():
        try:
            content = script.text_content()
            if content:
                prices.extend(find_prices_in_json(json.loads(content)))
        except json.JSONDecodeError:
            continue

    prices.extend(find_prices_in_text(body_text))
    image_map = extract_product_images_sync(page)

    unique = {}
    for item in prices:
        price = item["price"]
        product = item.get("product") or "Product"
        if not is_valid_product_name(product):
            continue
        quantity = item.get("quantity") or extract_inline_quantity(product)
        unique[(product, quantity, price)] = {
            "product": product,
            "quantity": quantity,
            "price": price,
            "image_url": item.get("image_url") or image_map.get(product),
        }
    return list(unique.values())

def browser_context_options():
    options = {
        "locale": "en-IN",
        "timezone_id": "Asia/Kolkata",
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
    }

    lat = os.getenv("PRICE_TRACKING_LAT")
    lon = os.getenv("PRICE_TRACKING_LON")
    if lat and lon:
        options["geolocation"] = {"latitude": float(lat), "longitude": float(lon)}
        options["permissions"] = ["geolocation"]

    return options


def _best_product_name(lines, price_index):
    for line in reversed(lines[max(0, price_index - 5):price_index]):
        if parse_price(line) is None and is_valid_product_name(line):
            return line[:120]
    return None


def _next_product_name(lines, price_index):
    for line in lines[price_index + 1:price_index + 8]:
        if parse_price(line) is None and is_valid_product_name(line):
            return line[:120]
    return None


def _quantity_near_product(lines, product):
    if not product:
        return None

    for index, line in enumerate(lines):
        if line == product:
            for nearby in lines[index + 1:index + 4]:
                quantity = extract_inline_quantity(nearby)
                if quantity:
                    return quantity
            for nearby in reversed(lines[max(0, index - 3):index]):
                quantity = extract_inline_quantity(nearby)
                if quantity:
                    return quantity
            break

    return extract_inline_quantity(product)

def extract_inline_quantity(value):
    if not value:
        return None
    text = str(value).strip()
    if QUANTITY_PATTERN.search(text) and parse_price(text) is None and len(text) <= 80:
        return text
    match = INLINE_QUANTITY_PATTERN.search(text)
    if not match:
        return None
    return match.group(0)


def is_image_key(key):
    return key in {
        "image",
        "imageurl",
        "image_url",
        "imageurlstr",
        "images",
        "img",
        "imgurl",
        "media",
        "thumbnail",
        "thumbnailurl",
        "url",
    } or "image" in key or "thumbnail" in key

def extract_image_url(value):
    if isinstance(value, str):
        return normalize_image_url(value)
    if isinstance(value, dict):
        for key in ("url", "image", "imageUrl", "image_url", "src", "thumbnail"):
            image_url = extract_image_url(value.get(key))
            if image_url:
                return image_url
    if isinstance(value, list):
        for item in value:
            image_url = extract_image_url(item)
            if image_url:
                return image_url
    return None


def normalize_image_url(value):
    url = value.strip()
    if not url:
        return None
    if url.startswith("//"):
        return f"https:{url}"
    if url.startswith(("http://", "https://")):
        if any(ext in url.lower() for ext in (".jpg", ".jpeg", ".png", ".webp", ".avif")):
            return url
    return None


async def extract_product_images(page):
    return _normalize_image_map(await page.evaluate(PRODUCT_IMAGE_SCRIPT))


def extract_product_images_sync(page):
    return _normalize_image_map(page.evaluate(PRODUCT_IMAGE_SCRIPT))


def _normalize_image_map(items):
    image_map = {}
    if not isinstance(items, list):
        return image_map
    for item in items:
        if not isinstance(item, dict):
            continue
        product = item.get("product")
        image_url = normalize_image_url(item.get("image_url") or "")
        if product and image_url and is_valid_product_name(product):
            image_map.setdefault(product, image_url)
    return image_map


PRODUCT_IMAGE_SCRIPT = """
() => {
  const badNames = new Set([
    'add', 'buy', 'cart', 'delivery', 'login', 'off', 'premium',
    'product', 'search', 'select location', 'showing results', 'your cart is empty'
  ]);
  const pricePattern = /(?:₹|Rs\\.?|INR)\\s*([0-9][0-9,]*(?:\\.[0-9]{1,2})?)/i;
  const quantityPattern = /^\\d+(?:\\.\\d+)?\\s*(?:g|kg|ml|l|ltr|litre|litres|pc|pcs|piece|pieces|pack|packs)\\b/i;

  function normalizeUrl(url) {
    if (!url) return null;
    if (url.startsWith('//')) return `https:${url}`;
    if (url.startsWith('http://') || url.startsWith('https://')) return url;
    return null;
  }

  function imageUrl(img) {
    return normalizeUrl(
      img.currentSrc ||
      img.src ||
      img.getAttribute('data-src') ||
      img.getAttribute('data-lazy-src') ||
      img.getAttribute('srcset')?.split(',')[0]?.trim()?.split(' ')[0]
    );
  }

  function validName(text) {
    const name = (text || '').trim();
    const lower = name.toLowerCase();
    return name.length >= 3 &&
      !badNames.has(lower) &&
      ![...badNames].some((bad) => lower.startsWith(bad)) &&
      !pricePattern.test(name) &&
      !quantityPattern.test(name) &&
      /[a-z]/i.test(name);
  }

  function bestName(container) {
    const candidates = [...container.querySelectorAll('*')]
      .map((node) => node.innerText || node.getAttribute('aria-label') || node.getAttribute('alt') || '')
      .flatMap((text) => text.split('\\n'))
      .map((text) => text.trim())
      .filter(validName)
      .sort((a, b) => b.length - a.length);
    return candidates[0] || null;
  }

  const rows = [];
  for (const img of document.querySelectorAll('img')) {
    const url = imageUrl(img);
    if (!url) continue;
    let node = img;
    for (let depth = 0; depth < 8 && node; depth += 1, node = node.parentElement) {
      const product = bestName(node);
      if (product) {
        rows.push({ product, image_url: url });
        break;
      }
    }
  }
  return rows;
}
"""


def is_valid_product_name(value):
    if not value:
        return False
    name = str(value).strip()
    if len(name) < 3:
        return False
    if name.lower() in BAD_PRODUCT_NAMES:
        return False
    if any(name.lower().startswith(bad) for bad in BAD_PRODUCT_NAMES):
        return False
    if name.startswith("(") and name.endswith(")"):
        return False
    if re.fullmatch(r"[0-9.]+", name):
        return False
    if PRICE_PATTERN.search(name) or QUANTITY_PATTERN.search(name):
        return False
    return any(char.isalpha() for char in name)
