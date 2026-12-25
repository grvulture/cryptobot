# strategies/new_listing_momentum.py
import logging
from typing import Optional, Dict, Any, List

import pandas as pd

logger = logging.getLogger(__name__)


class NewListingMomentumStrategy:
    """Event-driven, indicator-free strategy for brand-new listings.

    Constraints enforced:
    - Fixed, small position size (via signal['funds']).
    - Mandatory hard stop (stop_loss_percent).
    - Mandatory max holding time (max_holding_minutes).
    - No indicator-based logic: price action + volume only.
    """

    def __init__(self, params: Dict[str, Any]):
        # Fast timeframe by default for first-minutes discovery.
        self.timeframe: str = params.get("timeframe", "1m")

        # Fixed, small position size.
        self.fixed_funds: float = float(params.get("fixed_funds", 20.0))

        # Entry conditions (pure price action + volume).
        self.entry_momentum_percent: float = float(params.get("entry_momentum_percent", 5.0))
        self.momentum_lookback: int = int(params.get("momentum_lookback", 3))
        self.volume_multiplier: float = float(params.get("volume_multiplier", 2.0))
        self.volume_lookback: int = int(params.get("volume_lookback", 20))

        # Risk controls (mandatory).
        self.stop_loss_percent: float = float(params.get("stop_loss_percent", 5.0))
        self.take_profit_percent: float = float(params.get("take_profit_percent", 12.0))
        self.max_holding_minutes: int = int(params.get("max_holding_minutes", 30))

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
            logger.warning(f"Failed to parse candles for new listing momentum: {e}")
            return None

    def _holding_too_long(self, current_position: Dict[str, Any], now_ts: Optional[float] = None) -> bool:
        try:
            entry_time = current_position.get("entry_time")
            if not entry_time:
                return False
            # entry_time stored as ISO8601 UTC string
            entry_dt = pd.to_datetime(entry_time, utc=True)
            now = pd.Timestamp.utcnow() if now_ts is None else pd.to_datetime(now_ts, unit="s", utc=True)
            minutes = (now - entry_dt).total_seconds() / 60.0
            return minutes >= float(self.max_holding_minutes)
        except Exception:
            return False

    def get_signal(
        self,
        candles: List[List],
        current_price: float,
        current_position: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        df = self._to_df(candles)
        if df is None or len(df) < max(self.volume_lookback, self.momentum_lookback) + 2:
            return {"action": "hold", "reason": "Not enough candle data for new listing momentum"}

        current_price = float(current_price)

        # Exit logic (hard stop + max holding time + optional take profit).
        if current_position:
            try:
                entry_price = float(current_position.get("entry_price") or 0.0)
            except Exception:
                entry_price = 0.0

            if entry_price > 0:
                pnl_percent = ((current_price - entry_price) / entry_price) * 100.0
            else:
                pnl_percent = 0.0

            if pnl_percent <= -abs(self.stop_loss_percent):
                return {
                    "action": "sell",
                    "reason": f"Hard stop hit ({pnl_percent:.2f}%)",
                    "price": current_price,
                    "pnl_percent": pnl_percent,
                }

            if pnl_percent >= abs(self.take_profit_percent):
                return {
                    "action": "sell",
                    "reason": f"Take profit hit (+{pnl_percent:.2f}%)",
                    "price": current_price,
                    "pnl_percent": pnl_percent,
                }

            if self._holding_too_long(current_position):
                return {
                    "action": "sell",
                    "reason": f"Max holding time reached ({self.max_holding_minutes}m)",
                    "price": current_price,
                    "pnl_percent": pnl_percent,
                }

            return {"action": "hold", "reason": "Holding event position", "price": current_price, "pnl_percent": pnl_percent}

        # Entry logic: momentum + volume expansion.
        closes = df["close"]
        vols = df["volume"]

        lb = max(2, int(self.momentum_lookback))
        past_price = float(closes.iloc[-lb])
        if past_price <= 0:
            return {"action": "hold", "reason": "Invalid past price"}

        mom = ((current_price - past_price) / past_price) * 100.0

        vol_window = vols.iloc[-int(self.volume_lookback):]
        vol_ref = float(vol_window.median()) if len(vol_window) > 0 else 0.0
        vol_now = float(vols.iloc[-1])

        if vol_ref > 0 and vol_now < (vol_ref * float(self.volume_multiplier)):
            return {"action": "hold", "reason": "No volume expansion"}

        if mom >= float(self.entry_momentum_percent):
            return {
                "action": "buy",
                "reason": f"Listing momentum: +{mom:.2f}% over last {lb} candles with volume expansion",
                "price": current_price,
                "funds": float(self.fixed_funds),
            }

        return {"action": "hold", "reason": "No momentum entry"}
