import os
import time
import hmac
import hashlib
import base64
import json
import aiohttp
from typing import Optional, Dict, List, Any
import logging
from decimal import Decimal, ROUND_DOWN, InvalidOperation

logger = logging.getLogger(__name__)

class KuCoinService:
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None, api_passphrase: Optional[str] = None):
        self.api_key = api_key or os.environ.get('KUCOIN_API_KEY', 'your-kucoin-api-key')
        self.api_secret = api_secret or os.environ.get('KUCOIN_API_SECRET', 'your-kucoin-api-secret')
        self.api_passphrase = api_passphrase or os.environ.get('KUCOIN_API_PASSPHRASE', 'your-kucoin-passphrase')
        self.base_url = "https://api.kucoin.com"

        # Cache symbol metadata (baseIncrement/baseMinSize etc.) to enforce
        # KuCoin trading rules for order sizing.
        self._symbols_cache: Optional[List[Dict[str, Any]]] = None
        self._symbols_cache_ts: float = 0.0
        self._symbols_cache_ttl: int = 300  # seconds
    
    def _generate_signature(self, timestamp: str, method: str, endpoint: str, body: str = "") -> Dict[str, str]:
        str_to_sign = f"{timestamp}{method}{endpoint}{body}"
        signature = base64.b64encode(
            hmac.new(
                self.api_secret.encode('utf-8'),
                str_to_sign.encode('utf-8'),
                hashlib.sha256
            ).digest()
        ).decode()
        
        passphrase = base64.b64encode(
            hmac.new(
                self.api_secret.encode('utf-8'),
                self.api_passphrase.encode('utf-8'),
                hashlib.sha256
            ).digest()
        ).decode()
        
        return {
            "KC-API-KEY": self.api_key,
            "KC-API-SIGN": signature,
            "KC-API-TIMESTAMP": timestamp,
            "KC-API-PASSPHRASE": passphrase,
            "KC-API-KEY-VERSION": "2"
        }
    
    async def _request(self, method: str, endpoint: str, params: Optional[Dict] = None, data: Optional[Dict] = None) -> Optional[Dict]:
        timestamp = str(int(time.time() * 1000))
        body = json.dumps(data) if data else ""
        
        headers = self._generate_signature(timestamp, method, endpoint, body)
        headers["Content-Type"] = "application/json"
        
        url = f"{self.base_url}{endpoint}"
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    json=data,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    result = await response.json()
                    
                    if result.get('code') == '200000':
                        return result.get('data')
                    else:
                        logger.error(f"KuCoin API error: {result}")
                        return None
        except Exception as e:
            logger.error(f"Request failed: {str(e)}")
            return None

    async def _request_with_error(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict] = None,
        data: Optional[Dict] = None,
    ) -> tuple[Optional[Dict], Optional[Dict]]:
        """
        Same as _request, but returns (data, error_payload).

        This is used for trade/order endpoints so callers (worker) can log
        the KuCoin rejection reason into MongoDB for UI visibility.
        """
        timestamp = str(int(time.time() * 1000))
        body = json.dumps(data) if data else ""

        headers = self._generate_signature(timestamp, method, endpoint, body)
        headers["Content-Type"] = "application/json"

        url = f"{self.base_url}{endpoint}"

        try:
            async with aiohttp.ClientSession() as session:
                async with session.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    json=data,
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as response:
                    result = await response.json()

                    if result.get("code") == "200000":
                        return result.get("data"), None

                    # Preserve full error payload for caller logging.
                    logger.error(f"KuCoin API error: {result}")
                    return None, result
        except Exception as e:
            err = {"exception": str(e)}
            logger.error(f"Request failed: {str(e)}")
            return None, err
    
    async def get_balance(self, currency: str = "USDT") -> Optional[float]:
        data = await self._request("GET", "/api/v1/accounts")
        if data:
            for account in data:
                if account['currency'] == currency and account['type'] == 'trade':
                    return float(account['available'])
        return None
    
    async def get_ticker(self, symbol: str) -> Optional[Dict]:
        data = await self._request("GET", f"/api/v1/market/orderbook/level1", params={"symbol": symbol})
        return data
    
    async def get_candles(self, symbol: str, timeframe: str = "5min", limit: int = 100) -> Optional[List[List]]:
        # Normalize common UI inputs to KuCoin "type" values.
        # KuCoin expects values like: 1min, 3min, 5min, 15min, 30min, 1hour, 4hour, 1day, ...
        tf = (timeframe or "").strip().lower()
        timeframe_map = {
            "1m": "1min",
            "3m": "3min",
            "5m": "5min",
            "15m": "15min",
            "30m": "30min",
            "1h": "1hour",
            "2h": "2hour",
            "4h": "4hour",
            "6h": "6hour",
            "8h": "8hour",
            "12h": "12hour",
            "1d": "1day",
            "1w": "1week",
        }
        if tf in timeframe_map:
            timeframe = timeframe_map[tf]

        data = await self._request(
            "GET",
            "/api/v1/market/candles",
            params={
                "symbol": symbol,
                "type": timeframe,
            }
        )
        return data[:limit] if data else None
    
    async def get_all_tickers(self) -> Optional[List[Dict[str, Any]]]:
        """
        Fetch all tickers from KuCoin.

        Returns the raw list of ticker dicts from /api/v1/market/allTickers.
        """
        data = await self._request("GET", "/api/v1/market/allTickers")
        if not data:
            return None

        # KuCoin returns: {"time": "...", "ticker": [ { ... }, ... ]}
        return data.get("ticker", [])

    

    async def get_symbols(self) -> Optional[List[Dict[str, Any]]]:
        """Fetch all trading symbols/markets from KuCoin (/api/v1/symbols)."""
        # Serve cached response when available.
        now = time.time()
        if self._symbols_cache and (now - self._symbols_cache_ts) < self._symbols_cache_ttl:
            return self._symbols_cache

        data = await self._request("GET", "/api/v1/symbols")
        if not data:
            return None

        symbols = data if isinstance(data, list) else data.get("data", [])
        if isinstance(symbols, list):
            self._symbols_cache = symbols
            self._symbols_cache_ts = now
        return symbols

    async def _get_symbol_meta(self, symbol: str) -> Optional[Dict[str, Any]]:
        symbols = await self.get_symbols()
        if not symbols:
            return None
        for s in symbols:
            if s.get("symbol") == symbol:
                return s
        return None

    async def normalize_size(self, symbol: str, size: float) -> tuple[Optional[float], Optional[Dict[str, Any]]]:
        """Round down `size` to the allowed baseIncrement for `symbol`.

        KuCoin requires base-asset quantity to be a multiple of baseIncrement.
        If the rounded value falls below baseMinSize, return an error.
        """
        meta = await self._get_symbol_meta(symbol)
        if not meta:
            return size, None  # best-effort fallback

        inc_raw = meta.get("baseIncrement")
        min_raw = meta.get("baseMinSize")
        try:
            inc = Decimal(str(inc_raw))
        except (InvalidOperation, TypeError):
            return size, None

        try:
            dsize = Decimal(str(size))
        except (InvalidOperation, TypeError):
            return None, {"error": "Invalid size", "size": size}

        if inc <= 0:
            return float(dsize), None

        # Round DOWN to the nearest increment.
        steps = (dsize / inc).to_integral_value(rounding=ROUND_DOWN)
        normalized = steps * inc

        # Enforce baseMinSize if present.
        if min_raw is not None:
            try:
                min_size = Decimal(str(min_raw))
                if normalized < min_size:
                    return None, {
                        "error": "Size below minimum after rounding",
                        "symbol": symbol,
                        "requested_size": str(dsize),
                        "normalized_size": str(normalized),
                        "baseIncrement": str(inc),
                        "baseMinSize": str(min_size),
                    }
            except (InvalidOperation, TypeError):
                pass

        return float(normalized), None

    async def normalize_price(self, symbol: str, price: float) -> tuple[Optional[float], Optional[Dict[str, Any]]]:
        """Round DOWN `price` to the allowed priceIncrement for `symbol`.

        KuCoin requires limit prices to be a multiple of priceIncrement.
        If the rounded price falls below priceMin (when present), return an error.
        """
        meta = await self._get_symbol_meta(symbol)
        if not meta:
            return price, None  # best-effort fallback

        inc_raw = meta.get("priceIncrement")
        min_raw = meta.get("priceMin")

        try:
            inc = Decimal(str(inc_raw))
        except (InvalidOperation, TypeError):
            return price, None

        try:
            dprice = Decimal(str(price))
        except (InvalidOperation, TypeError):
            return None, {"error": "Invalid price", "price": price}

        if inc <= 0:
            return float(dprice), None

        steps = (dprice / inc).to_integral_value(rounding=ROUND_DOWN)
        normalized = steps * inc

        if min_raw is not None:
            try:
                min_price = Decimal(str(min_raw))
                if normalized < min_price:
                    return None, {
                        "error": "Price below minimum after rounding",
                        "symbol": symbol,
                        "requested_price": str(dprice),
                        "normalized_price": str(normalized),
                        "priceIncrement": str(inc),
                        "priceMin": str(min_price),
                    }
            except (InvalidOperation, TypeError):
                pass

        return float(normalized), None

    async def get_top_movers_symbols(
        self,
        quote_currency: str = "USDT",
        limit: int = 10,
        mode: str = "abs_percent",
    ) -> Optional[List[str]]:
        """
        Return a list of symbols with the biggest 24h move.

        mode:
          - 'abs_percent' (default): sort by abs(changeRate)
          - 'gainers': sort by changeRate desc
          - 'losers': sort by changeRate asc
        """
        tickers = await self.get_all_tickers()
        if not tickers:
            return None

        filtered = []
        for t in tickers:
            sym = t.get("symbol")
            if not sym or not sym.endswith(f"-{quote_currency}"):
                continue
            try:
                cr = float(t.get("changeRate", 0) or 0)
            except Exception:
                cr = 0.0
            filtered.append((sym, cr))

        if not filtered:
            return None

        if mode == "gainers":
            filtered.sort(key=lambda x: x[1], reverse=True)
        elif mode == "losers":
            filtered.sort(key=lambda x: x[1])
        else:
            filtered.sort(key=lambda x: abs(x[1]), reverse=True)

        return [s for s, _ in filtered[:limit]]

    async def get_new_listings_symbols(
        self,
        quote_currency: str = "USDT",
        limit: int = 10,
    ) -> Optional[List[str]]:
        """
        Return a list of newly listed symbols by createdAt (descending),
        filtered to quote_currency (e.g., USDT).
        """
        symbols = await self.get_symbols()
        if not symbols:
            return None

        filtered = []
        for s in symbols:
            sym = s.get("symbol")
            if not sym or not sym.endswith(f"-{quote_currency}"):
                continue
            created = s.get("createdAt") or s.get("createdAtTime") or 0
            try:
                created = int(created)
            except Exception:
                created = 0
            filtered.append((sym, created))

        if not filtered:
            return None

        filtered.sort(key=lambda x: x[1], reverse=True)
        return [s for s, _ in filtered[:limit]]


    async def get_top_volume_symbols(
        self,
        base_currency: str = "USDT",
        limit: int = 10,
    ) -> Optional[List[str]]:
        """
        Return a list of symbols with the highest 24h quote volume,
        filtered by base_currency (e.g. USDT).

        This is what powers the 'Top-10 Volume' scanner.
        """
        tickers = await self.get_all_tickers()
        if not tickers:
            return None

        def safe_float(v: Any) -> float:
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0

        # Only trade USDT pairs for now (e.g. BTC-USDT, ETH-USDT)
        filtered = [
            t
            for t in tickers
            if t.get("symbol", "").endswith(f"-{base_currency}")
        ]

        # Sort by 24h quote volume (volValue is usually the quote currency volume)
        filtered.sort(
            key=lambda t: safe_float(t.get("volValue")),
            reverse=True,
        )

        top = filtered[:limit]
        return [t["symbol"] for t in top]

    async def place_market_order(
        self,
        symbol: str,
        side: str,
        size: Optional[float] = None,
        funds: Optional[float] = None,
    ) -> tuple[Optional[Dict], Optional[Dict]]:
        order_data = {
            "clientOid": str(int(time.time() * 1000)),
            "side": side,
            "symbol": symbol,
            "type": "market"
        }
        
        if size is not None:
            # Normalize base size to KuCoin's baseIncrement to avoid:
            # 400100 "Order size increment invalid."
            normalized, norm_err = await self.normalize_size(symbol, size)
            if norm_err:
                return None, norm_err
            order_data["size"] = str(normalized)
        elif funds:
            order_data["funds"] = str(funds)
        else:
            logger.error("Either size or funds must be specified")
            return None, {"error": "Either size or funds must be specified"}
        
        data, err = await self._request_with_error("POST", "/api/v1/orders", data=order_data)
        return data, err
    
    async def place_limit_order(
        self,
        symbol: str,
        side: str,
        price: float,
        size: float,
        post_only: bool = False,
    ) -> tuple[Optional[Dict], Optional[Dict]]:
        # Normalize price and size against KuCoin symbol rules.
        nprice, perr = await self.normalize_price(symbol, price)
        if perr:
            return None, perr
        nsize, serr = await self.normalize_size(symbol, size)
        if serr:
            return None, serr

        # Ensure we do not send scientific notation in JSON.
        price_str = format(Decimal(str(nprice)), "f")
        size_str = format(Decimal(str(nsize)), "f")

        order_data = {
            "clientOid": str(int(time.time() * 1000)),
            "side": side,
            "symbol": symbol,
            "type": "limit",
            "price": price_str,
            "size": size_str,
        }

        # When post_only is enabled, KuCoin will reject the order if it would
        # immediately match as a taker. This is critical for grid strategies
        # that are intended to earn maker fees and avoid fee grinding.
        if post_only:
            order_data["postOnly"] = True

        return await self._request_with_error("POST", "/api/v1/orders", data=order_data)

    async def get_order_details(self, order_id: str) -> tuple[Optional[Dict], Optional[Dict]]:
        """Fetch order details for an order id (authenticated endpoint)."""
        return await self._request_with_error("GET", f"/api/v1/orders/{order_id}")

    async def get_fills(self, order_id: str, page_size: int = 50) -> tuple[Optional[List[Dict[str, Any]]], Optional[Dict]]:
        """Fetch fills for a given order id. Useful for fee and average price reconciliation."""
        params = {"orderId": order_id, "pageSize": page_size}
        data, err = await self._request_with_error("GET", "/api/v1/fills", params=params)
        if err:
            return None, err
        if not data:
            return [], None
        items = data.get("items") if isinstance(data, dict) else None
        if isinstance(items, list):
            return items, None
        return [], None
    
    async def cancel_order(self, order_id: str) -> bool:
        data = await self._request("DELETE", f"/api/v1/orders/{order_id}")
        return data is not None
    
    async def get_open_orders(self, symbol: Optional[str] = None) -> Optional[List[Dict]]:
        params = {"status": "active"}
        if symbol:
            params["symbol"] = symbol
        
        data = await self._request("GET", "/api/v1/orders", params=params)
        return data.get('items', []) if data else None
