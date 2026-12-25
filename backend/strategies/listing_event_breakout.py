# strategies/listing_event_breakout.py
import logging
from typing import Optional, Dict, Any, List

import pandas as pd

logger = logging.getLogger(__name__)


class ListingEventBreakoutStrategy:
    """Event-driven breakout strategy for secondary listing events.

    Designed to be compatible with Breakout Momentum style execution, but adds
    *volume expansion confirmation* and a *max holding time* safety rail.
    """

    def __init__(self, params: Dict[str, Any]):
        self.timeframe: str = params.get("timeframe", "5m")
        self.lookback: int = int(params.get("lookback", 20))
        self.breakout_buffer_percent: float = float(params.get("breakout_buffer_percent", 0.0))

        # Entry filter: last-candle volume must exceed avg prior volume * multiplier.
        self.volume_multiplier: float = float(params.get("volume_multiplier", 2.0))

        # Risk controls
        self.take_profit_percent: float = float(params.get("take_profit_percent", 4.0))
        self.stop_loss_percent: float = float(params.get("stop_loss_percent", 2.0))
        self.exit_on_failed_breakout: bool = bool(params.get("exit_on_failed_breakout", True))
        self.max_holding_minutes: int = int(params.get("max_holding_minutes", 240))

    def _to_df(self, candles: List[List]) -> Optional[pd.DataFrame]:
        if not candles:
            return None
        try:
            df = pd.DataFrame(
                candles,
                columns=[
                    "timestamp",
                    "open",
                    "close",
                    "high",
                    "low",
                    "volume",
                    "turnover",
                ],
            )
            for col in ["open", "close", "high", "low", "volume"]:
                df[col] = df[col].astype(float)
            # KuCoin returns latest-first; normalize to chronological.
            df = df.sort_values("timestamp", ascending=True).reset_index(drop=True)
            return df
        except Exception as e:
            logger.warning(f"Failed to parse candles for listing event breakout: {e}")
            return None

    def _holding_too_long(self, current_position: Dict[str, Any]) -> bool:
        try:
            entry_time = current_position.get("entry_time")
            if not entry_time:
                return False
            entry_dt = pd.to_datetime(entry_time, utc=True)
            now = pd.Timestamp.utcnow()
            minutes = (now - entry_dt).total_seconds() / 60.0
            return minutes >= float(self.max_holding_minutes)
        except Exception:
            return False

    def get_signal(self, candles: List[List], current_price: float, current_position: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        df = self._to_df(candles)
        if df is None or len(df) < self.lookback + 2:
            return {"action": "hold", "reason": "Not enough candle data for breakout"}

        current_price = float(current_price)

        # Compute breakout level from prior candles (exclude the most recent).
        prior = df.iloc[-(self.lookback + 1):-1]
        highest_high = float(prior["high"].max())
        breakout_level = highest_high * (1.0 + (self.breakout_buffer_percent / 100.0))

        # Entry
        if current_position is None:
            # Volume expansion confirmation
            prior_vol = float(prior["volume"].mean()) if len(prior) else 0.0
            last_vol = float(df.iloc[-1]["volume"])
            if prior_vol > 0 and last_vol < (prior_vol * float(self.volume_multiplier)):
                return {"action": "hold", "reason": "No volume expansion"}

            if current_price > breakout_level:
                return {
                    "action": "buy",
                    "reason": f"Event breakout above prior {self.lookback} high with volume expansion",
                    "price": current_price,
                    "breakout_level": breakout_level,
                }
            return {"action": "hold", "reason": "No breakout"}

        # Exit
        entry_price = float(current_position.get("entry_price", 0) or 0)
        if entry_price <= 0:
            return {"action": "hold", "reason": "Invalid entry price"}

        pnl_percent = ((current_price - entry_price) / entry_price) * 100.0
        if pnl_percent >= self.take_profit_percent:
            return {"action": "sell", "reason": f"Take profit hit (+{pnl_percent:.2f}%)", "price": current_price, "pnl_percent": pnl_percent}
        if pnl_percent <= -abs(self.stop_loss_percent):
            return {"action": "sell", "reason": f"Stop loss hit ({pnl_percent:.2f}%)", "price": current_price, "pnl_percent": pnl_percent}

        if self._holding_too_long(current_position):
            return {"action": "sell", "reason": f"Max holding time reached ({self.max_holding_minutes}m)", "price": current_price, "pnl_percent": pnl_percent}

        if self.exit_on_failed_breakout and current_price < highest_high:
            return {"action": "sell", "reason": "Failed breakout: fell below prior high", "price": current_price, "pnl_percent": pnl_percent}

        return {"action": "hold", "reason": "Holding event breakout position", "price": current_price, "pnl_percent": pnl_percent}
