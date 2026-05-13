import asyncio
import json
import sys

from app.bigbasket import search_bigbasket
from app.blinkit import search_blinkit
from app.instamart import search_instamart
from app.zepto import search_zepto

PROVIDERS = {
    "blinkit": search_blinkit,
    "zepto": search_zepto,
    "bigbasket": search_bigbasket,
    "instamart": search_instamart,
}


async def main():
    if len(sys.argv) != 3 or sys.argv[1] not in PROVIDERS:
        print(json.dumps({
            "ok": False,
            "error": "Usage: python -m app.provider_worker <blinkit|zepto|bigbasket|instamart> <query>",
        }))
        return 2

    provider = sys.argv[1]
    query = sys.argv[2]

    try:
        products = await PROVIDERS[provider](query)
    except Exception as exc:
        print(json.dumps({
            "ok": False,
            "error": f"{type(exc).__name__}: {str(exc) or repr(exc)}",
        }, ensure_ascii=True))
        return 1

    print(json.dumps({
        "ok": True,
        "products": products,
    }, ensure_ascii=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
