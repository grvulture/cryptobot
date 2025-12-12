# strategies/rsi_scalping.py
import logging
from typing import Optional, Dict, Any, List

import pandas as pd
import ta

logger = logging.getLogger(__name__)


class RSIScalpingStrategy:
    """
    Simple RSI scalping strategy.

    - Enters when RSI crosses up out of oversold.
    - Exits on take-profit, stop-loss, or overbought RSI.
    """

    def __init__(self, params: Dict[str, Any]):
        # NOTE: timeframe is used by the worker when fetching candles.
        # We keep it here for completeness, but we don't call KuCoin from here.
        self.timeframe: str = params.get("timeframe", "5min")

        self.rsi_period: int = params.get("rsi_period", 14)
        self.oversold_threshold: float = params.get("oversold_threshold", 30.0)
        self.overbought_threshold: float = params.get("overbought_threshold", 70.0)
        self.take_profit_percent: float = params.get("take_profit_percent", 2.0)
        self.stop_loss_percent: float = params.get("stop_loss_percent", 1.5)

        # This is used for "cross above oversold" logic.
        # Because the worker currently re-creates the strategy each cycle,
        # this will effectively behave like a basic "RSI < oversold" entry
        # unless you later add a cache in the worker.
        self.last_rsi: Optional[float] = None

    def calculate_rsi(self, candles: List[List]) -> Optional[float]:
        """
        candles: list of KuCoin kline rows:
        [timestamp, open, close, high, low, volume, turnover]
        """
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
            df["close"] = df["close"].astype(float)

            if len(df) < self.rsi_period + 1:
                logger.warning(
                    f"Not enough data for RSI calculation. "
                    f"Need {self.rsi_period + 1}, got {len(df)}"
                )
                return None

            rsi_indicator = ta.momentum.RSIIndicator(
                close=df["close"], window=self.rsi_period
            )
            return float(rsi_indicator.rsi().iloc[-1])
        except Exception as e:
            logger.error(f"Error calculating RSI: {e}")
            return None

    def should_enter(
        self,
        current_rsi: float,
        current_price: float,
        current_position: Optional[Dict[str, Any]],
    ) -> bool:
        """Enter only if flat and RSI has moved out of oversold."""
        if current_position is not None:
            return False

        enter = False

        if self.last_rsi is not None:
            # Classic "cross up from below oversold" condition
            if (
                self.last_rsi < self.oversold_threshold
                and current_rsi > self.oversold_threshold
            ):
                enter = True
        else:
            # If we have no history yet, allow immediate entry when very oversold
            if current_rsi <= self.oversold_threshold:
                enter = True

        self.last_rsi = current_rsi
        return enter

    def should_exit(
        self,
        current_rsi: float,
        current_price: float,
        current_position: Optional[Dict[str, Any]],
    ) -> bool:
        """Exit based on TP/SL or RSI overbought."""
        if not current_position:
            return False

        entry_price = current_position.get("entry_price")
        if not entry_price:
            return False

        try:
            entry_price = float(entry_price)
            current_price = float(current_price)
        except (TypeError, ValueError):
            logger.error("Invalid price values in should_exit")
            return False

        pnl_percent = ((current_price - entry_price) / entry_price) * 100.0

        if pnl_percent >= self.take_profit_percent:
            return True

        if pnl_percent <= -self.stop_loss_percent:
            return True

        if current_rsi >= self.overbought_threshold:
            return True

        return False

    def get_signal(
        self,
        candles: List[List],
        current_price: float,
        current_position: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Main entrypoint used by the worker.

        Returns a dict like:
        {
            "action": "buy" | "sell" | "hold",
            "reason": "...",
            "rsi": float,
            "price": float,
            "pnl_percent": float (for sells only)
        }
        """
        current_rsi = self.calculate_rsi(candles)

        if current_rsi is None:
            return {"action": "hold", "reason": "Unable to calculate RSI"}

        # Entry condition
        if self.should_enter(current_rsi, current_price, current_position):
            return {
                "action": "buy",
                "reason": f"RSI crossed above oversold level ({self.oversold_threshold})",
                "rsi": current_rsi,
                "price": current_price,
            }

        # Exit condition
        if self.should_exit(current_rsi, current_price, current_position):
            entry_price = current_position.get("entry_price")
            pnl_percent = ((current_price - entry_price) / entry_price) * 100.0

            if pnl_percent >= self.take_profit_percent:
                reason = f"Take profit hit ({pnl_percent:.2f}%)"
            elif pnl_percent <= -self.stop_loss_percent:
                reason = f"Stop loss hit ({pnl_percent:.2f}%)"
            else:
                reason = f"RSI overbought ({current_rsi:.2f})"

            return {
                "action": "sell",
                "reason": reason,
                "rsi": current_rsi,
                "price": current_price,
                "pnl_percent": pnl_percent,
            }

        # No action
        return {
            "action": "hold",
            "reason": f"RSI at {current_rsi:.2f}, waiting for signal",
            "rsi": current_rsi,
        }
