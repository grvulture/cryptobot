from typing import Optional, Dict, Any, List, Tuple
import logging

logger = logging.getLogger(__name__)


class GridTradingStrategy:
    """
    Automatic Grid Trading:
    - If lower_price/upper_price are provided: uses them (backwards compatible).
    - Otherwise, derives bounds using ATR:
        lower = current_price - (atr * atr_multiplier)
        upper = current_price + (atr * atr_multiplier)
    """

    def __init__(self, params: Dict[str, Any]):
        # Backwards compatible manual params
        self.lower_price = params.get("lower_price")
        self.upper_price = params.get("upper_price")

        # Automatic params
        self.atr_period = int(params.get("atr_period", 14))
        self.atr_multiplier = float(params.get("atr_multiplier", 2.0))

        self.grid_levels = int(params.get("grid_levels", 18))
        if self.grid_levels <= 0:
            self.grid_levels = 18

        # Computed later once we have bounds
        self.grid_spacing: Optional[float] = None

        # Track placed grid orders (implementation-specific; left as-is)
        self.grid_orders = {}

    # ---------- Candle parsing + ATR ----------

    def _extract_ohlc(self, candle: List) -> Optional[Tuple[float, float, float, float]]:
        """
        Attempts to extract (open, high, low, close) from common candle formats.

        Supported common shapes:
        - [timestamp, open, close, high, low, volume]  (your codebase may vary)
        - [timestamp, open, high, low, close, volume]
        - [open, high, low, close] (less common)
        """
        try:
            if len(candle) >= 6:
                # Heuristic: detect whether candle[2] is close or high by comparing values
                # We will try two common layouts safely.
                ts = candle[0]  # unused, but indicates this is a timestamped candle
                o = float(candle[1])

                # Layout A: [ts, open, close, high, low, vol]
                c_a = float(candle[2])
                h_a = float(candle[3])
                l_a = float(candle[4])

                # Layout B: [ts, open, high, low, close, vol]
                h_b = float(candle[2])
                l_b = float(candle[3])
                c_b = float(candle[4])

                # Decide which layout is more plausible: high should be >= low and >= open/close
                def plausible(h, l, o_, c_):
                    return h >= l and h >= max(o_, c_) and l <= min(o_, c_)

                if plausible(h_a, l_a, o, c_a):
                    return o, h_a, l_a, c_a
                if plausible(h_b, l_b, o, c_b):
                    return o, h_b, l_b, c_b

                # Fallback: assume layout A
                return o, h_a, l_a, c_a

            if len(candle) == 4:
                o, h, l, c = map(float, candle)
                return o, h, l, c

        except Exception:
            return None

        return None

    def _atr(self, candles: List[List], period: int) -> Optional[float]:
        if period <= 1:
            period = 14

        parsed = []
        for c in candles:
            ohlc = self._extract_ohlc(c)
            if ohlc:
                parsed.append(ohlc)

        if len(parsed) < period + 1:
            return None

        # Use last (period + 1) candles to compute TR with previous close
        recent = parsed[-(period + 1):]
        trs = []
        prev_close = recent[0][3]  # close of the first candle in slice

        for i in range(1, len(recent)):
            _o, high, low, close = recent[i]
            tr = max(
                high - low,
                abs(high - prev_close),
                abs(low - prev_close),
            )
            trs.append(tr)
            prev_close = close

        if not trs:
            return None
        return sum(trs) / len(trs)

    # ---------- Grid computations ----------

    def _ensure_bounds(self, candles: List[List], current_price: float) -> bool:
        """
        Ensures lower_price/upper_price exist. If missing, compute via ATR.
        """
        if self.lower_price is not None and self.upper_price is not None:
            try:
                self.lower_price = float(self.lower_price)
                self.upper_price = float(self.upper_price)
                return self.upper_price > self.lower_price
            except Exception:
                return False

        atr = self._atr(candles, self.atr_period)
        if atr is None or atr <= 0:
            return False

        lower = current_price - (atr * self.atr_multiplier)
        upper = current_price + (atr * self.atr_multiplier)

        # Guard against nonsensical values
        if lower <= 0 or upper <= lower:
            return False

        self.lower_price = lower
        self.upper_price = upper
        return True

    def calculate_grid_levels(self) -> List[float]:
        if self.lower_price is None or self.upper_price is None:
            return []

        # (Re)compute spacing each time in case bounds are dynamic
        self.grid_spacing = (self.upper_price - self.lower_price) / self.grid_levels

        levels = []
        for i in range(self.grid_levels + 1):
            price = self.lower_price + (i * self.grid_spacing)
            levels.append(price)
        return levels

    def get_signal(
        self,
        candles: List[List],
        current_price: float,
        current_position: Optional[Dict],
    ) -> Dict[str, Any]:

        if not self._ensure_bounds(candles, current_price):
            return {"action": "hold", "reason": "Unable to compute grid bounds (insufficient candle data)"}

        # Safety: if price outside derived bounds, do nothing (upstream can recenter by restarting bot)
        if current_price < self.lower_price or current_price > self.upper_price:
            return {
                "action": "hold",
                "reason": f"Price ${current_price:.6f} outside grid range ${self.lower_price:.6f}-${self.upper_price:.6f}",
                "lower_price": self.lower_price,
                "upper_price": self.upper_price,
            }

        grid_levels = self.calculate_grid_levels()
        if not grid_levels:
            return {"action": "hold", "reason": "Grid levels not available"}

        # Nearest grid level below current price
        buy_level = None
        for level in reversed(grid_levels):
            if level < current_price:
                buy_level = level
                break

        # Nearest grid level above current price
        sell_level = None
        for level in grid_levels:
            if level > current_price:
                sell_level = level
                break

        # Simplified position model (your system seems to track a single current_position)
        if buy_level is not None and current_position is None:
            return {
                "action": "buy",
                "reason": f"Grid buy at ${buy_level:.6f}",
                "price": buy_level,
                "grid_level": buy_level,
                "lower_price": self.lower_price,
                "upper_price": self.upper_price,
                "grid_levels": self.grid_levels,
            }

        if sell_level is not None and current_position:
            entry_price = current_position.get("entry_price")
            if entry_price:
                try:
                    entry_price = float(entry_price)
                except Exception:
                    entry_price = None

            # Only sell if we're above entry (avoid selling at a loss unless your higher-level system wants that)
            if entry_price and current_price >= sell_level and current_price > entry_price:
                pnl_percent = ((current_price - entry_price) / entry_price) * 100
                return {
                    "action": "sell",
                    "reason": f"Grid sell at ${sell_level:.6f}",
                    "price": sell_level,
                    "grid_level": sell_level,
                    "pnl_percent": pnl_percent,
                    "lower_price": self.lower_price,
                    "upper_price": self.upper_price,
                    "grid_levels": self.grid_levels,
                }

        return {
            "action": "hold",
            "reason": "Waiting for grid level trigger",
            "lower_price": self.lower_price,
            "upper_price": self.upper_price,
            "grid_levels": self.grid_levels,
        }
