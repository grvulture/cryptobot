from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import logging

import pandas as pd
import ta

logger = logging.getLogger(__name__)


@dataclass
class ScannerDecision:
    passed: bool
    metrics: Dict[str, Any]


def _candles_to_df(candles: List[List]) -> Optional[pd.DataFrame]:
    """Convert KuCoin candles into a typed DataFrame.

    The backend consistently requests candles as:
      ['timestamp','open','close','high','low','volume','turnover']
    """
    try:
        df = pd.DataFrame(
            candles,
            columns=["timestamp", "open", "close", "high", "low", "volume", "turnover"],
        )
        for col in ("open", "close", "high", "low"):
            df[col] = df[col].astype(float)
        return df
    except Exception as e:
        logger.debug("Failed to parse candles into DataFrame: %s", e)
        return None


def range_bound_low_trend_decision(
    candles: List[List],
    *,
    adx_period: int = 14,
    adx_threshold: float = 20.0,
    ema_period: int = 50,
    ema_slope_lookback: int = 5,
    ema_slope_threshold_percent: float = 0.20,
) -> ScannerDecision:
    """Range-Bound / Low-Trend filter.

    Pass criteria (simple, stable, low cognitive overhead):
      - ADX below threshold (weak trend)
      - EMA slope near-flat over recent candles
    """
    df = _candles_to_df(candles)
    if df is None or len(df) < max(adx_period, ema_period) + ema_slope_lookback + 5:
        return ScannerDecision(False, {"reason": "insufficient_data"})

    try:
        adx = ta.trend.ADXIndicator(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            window=int(adx_period),
        ).adx().iloc[-1]

        ema_series = ta.trend.EMAIndicator(close=df["close"], window=int(ema_period)).ema_indicator()
        ema_now = float(ema_series.iloc[-1])
        ema_prev = float(ema_series.iloc[-1 - int(ema_slope_lookback)])

        ema_slope_pct = 0.0
        if ema_prev != 0:
            ema_slope_pct = ((ema_now - ema_prev) / abs(ema_prev)) * 100.0

        passed = (float(adx) < float(adx_threshold)) and (abs(float(ema_slope_pct)) <= float(ema_slope_threshold_percent))

        return ScannerDecision(
            passed,
            {
                "adx": float(adx),
                "adx_threshold": float(adx_threshold),
                "ema_slope_pct": float(ema_slope_pct),
                "ema_slope_threshold_percent": float(ema_slope_threshold_percent),
            },
        )
    except Exception as e:
        logger.debug("Range-bound decision failed: %s", e)
        return ScannerDecision(False, {"reason": "calc_error"})


def volatility_contraction_decision(
    candles: List[List],
    *,
    atr_period: int = 14,
    atr_lookback: int = 50,
    atr_compression_ratio: float = 0.70,
    bb_period: int = 20,
    bb_std_dev: float = 2.0,
    bb_squeeze_bandwidth_percent: float = 2.0,
) -> ScannerDecision:
    """Volatility Contraction filter.

    Pass criteria:
      - ATR is compressed vs its recent average (atr_now / atr_avg <= ratio)
      - Bollinger bandwidth is below a threshold ("squeeze")
    """
    df = _candles_to_df(candles)
    need = max(atr_period + atr_lookback + 5, bb_period + 5)
    if df is None or len(df) < need:
        return ScannerDecision(False, {"reason": "insufficient_data"})

    try:
        atr_ind = ta.volatility.AverageTrueRange(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            window=int(atr_period),
        )
        atr_series = atr_ind.average_true_range()
        atr_now = float(atr_series.iloc[-1])
        atr_avg = float(atr_series.iloc[-int(atr_lookback):].mean())
        atr_ratio = (atr_now / atr_avg) if atr_avg and atr_avg > 0 else 999.0

        bb = ta.volatility.BollingerBands(
            close=df["close"],
            window=int(bb_period),
            window_dev=float(bb_std_dev),
        )
        bandwidth = float(bb.bollinger_wband().iloc[-1])  # percent

        passed = (atr_ratio <= float(atr_compression_ratio)) and (bandwidth <= float(bb_squeeze_bandwidth_percent))

        return ScannerDecision(
            passed,
            {
                "atr_now": float(atr_now),
                "atr_avg": float(atr_avg),
                "atr_ratio": float(atr_ratio),
                "atr_compression_ratio": float(atr_compression_ratio),
                "bb_bandwidth_percent": float(bandwidth),
                "bb_squeeze_bandwidth_percent": float(bb_squeeze_bandwidth_percent),
            },
        )
    except Exception as e:
        logger.debug("Volatility contraction decision failed: %s", e)
        return ScannerDecision(False, {"reason": "calc_error"})
