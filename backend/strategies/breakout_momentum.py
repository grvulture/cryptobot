
# strategies/breakout_momentum.py
import logging
from typing import Optional, Dict, Any, List

import pandas as pd

logger = logging.getLogger(__name__)

class BreakoutMomentumStrategy:
    """
    Simple breakout momentum strategy.

    Entry:
      - Buy when the latest close breaks above the highest high of the prior N candles
        by at least `breakout_buffer_percent`.

    Exit:
      - Take profit at `take_profit_percent`
      - Stop loss at `stop_loss_percent`
      - Optional: exit if close falls back below the breakout_level (false breakout)
    """

    def __init__(self, params: Dict[str, Any]):
        self.timeframe: str = params.get("timeframe", "5m")
        self.lookback: int = int(params.get("lookback", 20))
        self.breakout_buffer_percent: float = float(params.get("breakout_buffer_percent", 0.0))
        self.take_profit_percent: float = float(params.get("take_profit_percent", 2.0))
        self.stop_loss_percent: float = float(params.get("stop_loss_percent", 1.5))
        self.exit_on_failed_breakout: bool = bool(params.get("exit_on_failed_breakout", True))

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
            for col in ["open", "close", "high", "low"]:
                df[col] = df[col].astype(float)
            return df
        except Exception as e:
            logger.warning(f"Failed to parse candles for breakout strategy: {e}")
            return None

    def get_signal(self, candles: List[List], current_price: float, current_position: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        df = self._to_df(candles)
        if df is None or len(df) < self.lookback + 2:
            return {"action": "hold", "reason": "Not enough candle data for breakout"}

        # Use prior N candles (exclude the most recent) to compute breakout level.
        prior = df.iloc[-(self.lookback+1):-1]
        highest_high = float(prior["high"].max())

        breakout_level = highest_high * (1.0 + (self.breakout_buffer_percent / 100.0))

        # Entry
        if current_position is None:
            if current_price > breakout_level:
                return {
                    "action": "buy",
                    "reason": f"Breakout above prior {self.lookback} high ({highest_high:.6g})",
                    "price": current_price,
                    "breakout_level": breakout_level,
                }
            return {"action": "hold", "reason": "No breakout"}

        # Exit logic
        entry_price = float(current_position.get("entry_price", 0) or 0)
        if entry_price <= 0:
            return {"action": "hold", "reason": "Invalid entry price"}

        pnl_percent = ((current_price - entry_price) / entry_price) * 100.0
        if pnl_percent >= self.take_profit_percent:
            return {"action": "sell", "reason": f"Take profit hit (+{pnl_percent:.2f}%)", "price": current_price, "pnl_percent": pnl_percent}
        if pnl_percent <= -abs(self.stop_loss_percent):
            return {"action": "sell", "reason": f"Stop loss hit ({pnl_percent:.2f}%)", "price": current_price, "pnl_percent": pnl_percent}

        if self.exit_on_failed_breakout:
            # Exit if price drops back below highest_high (not buffered), i.e. failed breakout
            if current_price < highest_high:
                return {"action": "sell", "reason": "Failed breakout: fell below prior high", "price": current_price, "pnl_percent": pnl_percent}

        return {"action": "hold", "reason": "Holding breakout position", "price": current_price, "pnl_percent": pnl_percent}
