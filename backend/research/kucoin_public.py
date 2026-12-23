"""Public-only KuCoin market data adapter for research shadow runs."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

try:
    import aiohttp
except Exception:  # pragma: no cover
    aiohttp = None

logger = logging.getLogger(__name__)

SUPPORTED_INTERVALS = {
    "1min": 60,
    "3min": 180,
    "5min": 300,
    "15min": 900,
    "30min": 1800,
    "1hour": 3600,
    "2hour": 7200,
    "4hour": 14400,
    "6hour": 21600,
    "8hour": 28800,
    "12hour": 43200,
    "1day": 86400,
    "1week": 604800,
}


class KuCoinPublicDataError(RuntimeError):
    pass


class KuCoinPublicClient:
    def __init__(self, base_url: str = "https://api.kucoin.com", timeout_seconds: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def interval_seconds(self, interval: str) -> int:
        if interval not in SUPPORTED_INTERVALS:
            raise ValueError(f"unsupported KuCoin interval {interval!r}")
        return SUPPORTED_INTERVALS[interval]

    async def get_candles(self, symbol: str, interval: str, limit: Optional[int] = None):
        if interval not in SUPPORTED_INTERVALS:
            raise ValueError(f"unsupported interval {interval!r}")
        if not symbol or not isinstance(symbol, str):
            raise ValueError("symbol must be a non-empty string")
        url = f"{self.base_url}/api/v1/market/candles"
        data = await self._get_json(url, {"symbol": symbol, "type": interval})
        if not isinstance(data, list):
            raise KuCoinPublicDataError(f"unexpected candle response shape: {type(data).__name__}")
        rows = data
        if limit is not None:
            if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
                raise ValueError("limit must be a positive integer")
            rows = rows[:limit]
        return [list(r) for r in rows]

    async def get_ticker(self, symbol: str):
        if not symbol or not isinstance(symbol, str):
            raise ValueError("symbol must be a non-empty string")
        url = f"{self.base_url}/api/v1/market/orderbook/level1"
        data = await self._get_json(url, {"symbol": symbol})
        if not isinstance(data, dict):
            raise KuCoinPublicDataError(f"ticker request failed for {symbol}")
        return data

    async def _get_json(self, url: str, params: dict):
        if aiohttp is None:
            raise RuntimeError("aiohttp is required")
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=timeout) as response:
                    payload = await response.json(content_type=None)
        except Exception as exc:
            logger.error("public KuCoin request failed: %s", exc)
            raise KuCoinPublicDataError(str(exc)) from exc
        if not isinstance(payload, dict):
            raise KuCoinPublicDataError("non-JSON KuCoin response")
        if payload.get("code") != "200000":
            raise KuCoinPublicDataError(f"KuCoin API error: {payload}")
        return payload.get("data")
