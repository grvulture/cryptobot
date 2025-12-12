import os
import time
import hmac
import hashlib
import base64
import json
import aiohttp
from typing import Optional, Dict, List, Any
import logging

logger = logging.getLogger(__name__)

class KuCoinService:
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None, api_passphrase: Optional[str] = None):
        self.api_key = api_key or os.environ.get('KUCOIN_API_KEY', 'your-kucoin-api-key')
        self.api_secret = api_secret or os.environ.get('KUCOIN_API_SECRET', 'your-kucoin-api-secret')
        self.api_passphrase = api_passphrase or os.environ.get('KUCOIN_API_PASSPHRASE', 'your-kucoin-passphrase')
        self.base_url = "https://api.kucoin.com"
    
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

    async def place_market_order(self, symbol: str, side: str, size: Optional[float] = None, funds: Optional[float] = None) -> Optional[Dict]:
        order_data = {
            "clientOid": str(int(time.time() * 1000)),
            "side": side,
            "symbol": symbol,
            "type": "market"
        }
        
        if size:
            order_data["size"] = str(size)
        elif funds:
            order_data["funds"] = str(funds)
        else:
            logger.error("Either size or funds must be specified")
            return None
        
        data = await self._request("POST", "/api/v1/orders", data=order_data)
        return data
    
    async def place_limit_order(self, symbol: str, side: str, price: float, size: float) -> Optional[Dict]:
        order_data = {
            "clientOid": str(int(time.time() * 1000)),
            "side": side,
            "symbol": symbol,
            "type": "limit",
            "price": str(price),
            "size": str(size)
        }
        
        data = await self._request("POST", "/api/v1/orders", data=order_data)
        return data
    
    async def cancel_order(self, order_id: str) -> bool:
        data = await self._request("DELETE", f"/api/v1/orders/{order_id}")
        return data is not None
    
    async def get_open_orders(self, symbol: Optional[str] = None) -> Optional[List[Dict]]:
        params = {"status": "active"}
        if symbol:
            params["symbol"] = symbol
        
        data = await self._request("GET", "/api/v1/orders", params=params)
        return data.get('items', []) if data else None