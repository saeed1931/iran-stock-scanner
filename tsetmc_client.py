"""Fail-closed TSETMC market-watch client."""
from __future__ import annotations

from typing import Any
import requests

MARKET_WATCH_URL = "https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch"
TIMEOUT_SECONDS = 20
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.tsetmc.com/",
    "Origin": "https://www.tsetmc.com",
}
MARKET_WATCH_PARAMS = {
    "market": "0",
    "industrialGroup": "",
    "paperTypes[0]": "1",
    "paperTypes[1]": "2",
    "paperTypes[2]": "3",
    "paperTypes[3]": "4",
    "paperTypes[4]": "5",
    "paperTypes[5]": "6",
    "paperTypes[6]": "7",
    "paperTypes[7]": "8",
    "paperTypes[8]": "9",
    "showTraded": "false",
    "withBestLimits": "true",
    "hEven": "0",
    "RefID": "0",
}


class MarketDataError(RuntimeError):
    """Raised when the upstream market data cannot be trusted."""


def fetch_market_watch(session: requests.Session | None = None) -> Any:
    client = session or requests
    try:
        response = client.get(
            MARKET_WATCH_URL,
            params=MARKET_WATCH_PARAMS,
            headers=HEADERS,
            timeout=TIMEOUT_SECONDS,
        )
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
        rows = payload.get("marketwatch")
    else:
        rows = None
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise MarketDataError("ساختار پاسخ TSETMC ناشناخته یا فاقد ردیف بازار است؛ پردازش امن متوقف شد.")
    return rows
