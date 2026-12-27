"""Fail-closed TSETMC market-watch client. No synthetic quotes or signals."""
from __future__ import annotations
from typing import Any
import requests

MARKET_WATCH_URL = "https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch"
TIMEOUT_SECONDS = 20

class MarketDataError(RuntimeError):
    pass

def fetch_market_watch() -> Any:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; IranStockScanner/0.1)",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.tsetmc.com/",
    }
    try:
        response = requests.get(MARKET_WATCH_URL, headers=headers, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise MarketDataError(f"دریافت اطلاعات از TSETMC ناموفق بود: {exc}") from exc
    if payload is None or payload == {} or payload == []:
        raise MarketDataError("پاسخ TSETMC خالی است؛ داده‌ای نمایش داده نمی‌شود.")
    return payload

def extract_rows(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = next((payload[k] for k in ("marketwatch", "marketWatch", "data", "items", "closingPrice")
                     if isinstance(payload.get(k), list)), None)
        if rows is None:
            lists = [v for v in payload.values() if isinstance(v, list)]
            rows = max(lists, key=len) if lists else None
    else:
        rows = None
    if not rows or not all(isinstance(row, dict) for row in rows):
        raise MarketDataError("ساختار پاسخ TSETMC ناشناخته است؛ پردازش امن متوقف شد.")
    return rows
