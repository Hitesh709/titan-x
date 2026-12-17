"""TejHQ/Tej Bazaar EOD historical data client for TitanX.

Raw OHLCV is keyless; adjusted-price endpoints require a TejHQ free key.
Never expose TEJHQ_API_KEY to the browser.
"""
from __future__ import annotations

import os
from datetime import date
from typing import Any

import httpx

BASE_URL = os.getenv("TEJHQ_API_BASE_URL", "https://api.tejhq.dev").rstrip("/")
API_KEY = os.getenv("TEJHQ_API_KEY", "").strip()


class TejHQError(RuntimeError):
    """Upstream TejHQ request or payload failure."""


async def get_ohlcv(
    exchange: str, symbol: str, start: date, end: date
) -> list[dict[str, Any]]:
    exchange = exchange.upper()
    symbol = symbol.upper().strip()
    if exchange not in {"NSE", "BSE"}:
        raise ValueError("exchange must be NSE or BSE")
    if not symbol or len(symbol) > 30:
        raise ValueError("symbol must contain 1-30 characters")
    if start > end:
        raise ValueError("from date must be on or before to date")

    headers = {"Accept": "application/json"}
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"
    url = f"{BASE_URL}/v1/ohlcv/{exchange.lower()}/{symbol}"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                url, params={"from": start.isoformat(), "to": end.isoformat()},
                headers=headers,
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise TejHQError("TejHQ historical data request failed") from exc

    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise TejHQError("TejHQ returned an unexpected OHLCV response")
    return rows
