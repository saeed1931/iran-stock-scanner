"""Fail-closed TSETMC market-watch client with legacy endpoint fallback."""
from __future__ import annotations

from typing import Any
import requests

MARKET_WATCH_URL = "https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch"
LEGACY_MARKET_WATCH_URLS = (
    "https://old.tsetmc.com/tsev2/data/MarketWatchInit.aspx?h=0&r=0",
    "http://old.tsetmc.com/tsev2/data/MarketWatchInit.aspx?h=0&r=0",
)
TIMEOUT_SECONDS = (8, 15)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.tsetmc.com/",
    "Origin": "https://www.tsetmc.com",
}
LEGACY_HEADERS = {
    "User-Agent": HEADERS["User-Agent"],
    "Accept": "text/plain,*/*",
    "Referer": "https://www.tsetmc.com/",
}
MARKET_WATCH_PARAMS = {
    "market": "0",
    "industrialGroup": "",
    **{f"paperTypes[{i}]": str(i + 1) for i in range(9)},
    "showTraded": "false",
    "withBestLimits": "true",
    "hEven": "0",
    "RefID": "0",
}


class MarketDataError(RuntimeError):
    """Raised when the upstream market data cannot be trusted."""


def _parse_legacy(payload: str) -> dict:
    parts = payload.strip().split("@")
    if len(parts) != 5:
        raise MarketDataError(f"ساختار پاسخ قدیمی TSETMC نامعتبر است: {len(parts)} بخش")
    fields = (
        "insCode", "isin", "lVal18AFC", "lVal30", "hEven", "pClosing",
        "priceFirst", "pDrCotVal", "zTotTran", "qTotTran5J", "qTotCap",
        "priceMin", "priceMax", "priceYesterday", "eps", "qTotCapBase",
        "visitcount", "flow", "cEtaval", "priceMaxAllowed", "priceMinAllowed",
        "dEven", "hEven",
    )
    rows = []
    for raw in parts[2].split(";"):
        values = raw.strip().split(",")
        if len(values) not in (23, 26) or not values[0].isdigit():
            continue
        row = dict(zip(fields, values[:23]))
        rows.append(row)
    if not rows:
        raise MarketDataError("پاسخ قدیمی TSETMC فاقد ردیف معتبر بازار است.")
    return {"marketwatch": rows, "_source": "old.tsetmc.com"}


def fetch_market_watch(session: requests.Session | None = None) -> Any:
    client = session or requests
    failures = []
    try:
        response = client.get(
            MARKET_WATCH_URL,
            params=MARKET_WATCH_PARAMS,
            headers=HEADERS,
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
        if payload not in (None, {}, []):
            extract_rows(payload)
            return payload
        failures.append("پاسخ API جدید خالی بود")
    except (requests.RequestException, ValueError, MarketDataError) as exc:
        failures.append(f"API جدید: {exc}")

    for url in LEGACY_MARKET_WATCH_URLS:
        try:
            response = client.get(url, headers=LEGACY_HEADERS, timeout=TIMEOUT_SECONDS)
            response.raise_for_status()
            return _parse_legacy(response.text)
        except (requests.RequestException, MarketDataError) as exc:
            failures.append(f"{url}: {exc}")
    raise MarketDataError(
        "دریافت اطلاعات از مسیرهای اصلی و جایگزین TSETMC ناموفق بود؛ "
        + " | ".join(failures)
    )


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
