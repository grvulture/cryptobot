"""Manually invoked, research-only shadow runner for CryptoTrader."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Protocol

from backend.research.decision_log import (
    Candle,
    CandleWindowManifest,
    DataQuality,
    DataState,
    DecisionSnapshot,
    SignalAction,
    classify_data_quality,
    stable_hash,
    utc_now,
)
from backend.research.kucoin_public import KuCoinPublicClient, SUPPORTED_INTERVALS

logger = logging.getLogger(__name__)

RESEARCH_ONLY = True

SUPPORTED_STRATEGIES = ("rsi_scalping", "grid_trading", "bollinger_bands", "ma_crossover")
EXCLUDED_STRATEGIES = ("breakout_momentum",)


def _imp(mod, attr):
    try:
        m = __import__(mod, fromlist=[attr])
    except ModuleNotFoundError:
        m = __import__("backend." + mod, fromlist=[attr])
    return getattr(m, attr)


def _warmup_requirement(name: str, params: Dict[str, Any]) -> int:
    if name == "rsi_scalping":
        return int(params.get("rsi_period", 14)) + 1
    if name == "bollinger_bands":
        return int(params.get("period", 20)) + 1
    if name == "ma_crossover":
        return int(params.get("slow_period", 21)) + 1
    return 1


def _parse_timestamp(value: Any, timestamp_unit: str = "unverified") -> datetime:
    if isinstance(value, datetime):
        dt = value
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    if isinstance(value, bool):
        raise ValueError("timestamp must not be bool")
    if isinstance(value, (int, float)):
        if timestamp_unit == "seconds":
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        if timestamp_unit == "milliseconds":
            return datetime.fromtimestamp(float(value) / 1000.0, tz=timezone.utc)
        raise ValueError("numeric timestamp unit is unverified; set timestamp_unit explicitly")
    if isinstance(value, str):
        s = value.strip()
        if s.isdigit():
            if timestamp_unit == "seconds":
                return datetime.fromtimestamp(float(s), tz=timezone.utc)
            if timestamp_unit == "milliseconds":
                return datetime.fromtimestamp(float(s) / 1000.0, tz=timezone.utc)
            raise ValueError("numeric timestamp unit is unverified; set timestamp_unit explicitly")
        txt = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(txt)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise ValueError(f"unsupported timestamp value: {value!r}")


def _to_float(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} must not be bool")
    return float(value)


def _interval_seconds(interval: str) -> int:
    if interval not in SUPPORTED_INTERVALS:
        raise ValueError(f"unsupported interval {interval!r}; expected one of {sorted(SUPPORTED_INTERVALS)}")
    return SUPPORTED_INTERVALS[interval]


def _build_strategy(name: str, params: Dict[str, Any], interval: str):
    if "timeframe" in params and params.get("timeframe") is not None:
        if params["timeframe"] != interval:
            raise ValueError(f"strategy {name} timeframe {params['timeframe']!r} does not match configured interval {interval!r}")
    params = dict(params)
    params.setdefault("timeframe", interval)

    if name == "rsi_scalping":
        RSIScalpingStrategy = _imp("strategies.rsi_scalping", "RSIScalpingStrategy")
        return RSIScalpingStrategy(params)
    if name == "grid_trading":
        GridTradingStrategy = _imp("strategies.grid_trading", "GridTradingStrategy")
        lower = params.get("lower_price")
        upper = params.get("upper_price")
        if lower is None or upper is None:
            raise ValueError("grid_trading requires explicit lower_price and upper_price")
        lo = _to_float(lower, "lower_price")
        hi = _to_float(upper, "upper_price")
        if not math.isfinite(lo) or not math.isfinite(hi):
            raise ValueError("grid_trading bounds must be finite")
        if not (lo < hi):
            raise ValueError("grid_trading lower_price must be < upper_price")
        levels = params.get("grid_levels", 10)
        if not isinstance(levels, int) or isinstance(levels, bool) or levels <= 0:
            raise ValueError("grid_trading grid_levels must be a positive int")
        return GridTradingStrategy(params)
    if name == "bollinger_bands":
        BollingerBandsStrategy = _imp("strategies.bollinger_bands", "BollingerBandsStrategy")
        period = params.get("period", 20)
        if not isinstance(period, int) or isinstance(period, bool) or period <= 0:
            raise ValueError("bollinger_bands period must be a positive int")
        return BollingerBandsStrategy(params)
    if name == "ma_crossover":
        MACrossoverStrategy = _imp("strategies.ma_crossover", "MACrossoverStrategy")
        fast = params.get("fast_period", 9)
        slow = params.get("slow_period", 21)
        if not isinstance(fast, int) or isinstance(fast, bool) or fast <= 0:
            raise ValueError("ma_crossover fast_period must be a positive int")
        if not isinstance(slow, int) or isinstance(slow, bool) or slow <= 0:
            raise ValueError("ma_crossover slow_period must be a positive int")
        if fast >= slow:
            raise ValueError("ma_crossover fast_period must be < slow_period")
        return MACrossoverStrategy(params)
    raise ValueError(f"unsupported strategy {name!r}")


def _row_to_candle(row, symbol, interval, receive_time, source, interval_sec, now, timestamp_unit="unverified"):
    if not isinstance(row, (list, tuple)) or len(row) < 7:
        raise ValueError("candle row must have at least 7 fields")
    open_time = _parse_timestamp(row[0], timestamp_unit)
    o = _to_float(row[1], "open")
    c = _to_float(row[2], "close")
    h = _to_float(row[3], "high")
    l = _to_float(row[4], "low")
    v = _to_float(row[5], "volume")
    if not all(math.isfinite(x) for x in (o, c, h, l, v)):
        raise ValueError("non-finite OHLCV value")
    turnover_raw = row[6]
    turnover = None if turnover_raw is None else _to_float(turnover_raw, "turnover")
    period_end = open_time.timestamp() + interval_sec
    complete = now.timestamp() >= period_end
    return Candle(
        symbol=symbol,
        interval=interval,
        open_time=open_time,
        open=o,
        high=h,
        low=l,
        close=c,
        volume=v,
        turnover=turnover,
        receive_time=receive_time,
        source=source,
        complete=complete,
    )


def _convert_rows(rows, symbol, interval, receive_time, source, interval_sec, now, timestamp_unit="unverified"):
    if rows is None:
        return None, None, "fetch returned no data"
    if not isinstance(rows, list):
        return None, None, "fetch returned non-list data"
    if len(rows) == 0:
        return None, None, "empty candle list"
    raw_rows = []
    for row in rows:
        try:
            raw_rows.append(list(row))
        except Exception:
            raw_rows.append(row)
    candles = []
    for idx, row in enumerate(rows):
        try:
            candle = _row_to_candle(row, symbol, interval, receive_time, source, interval_sec, now, timestamp_unit)
        except (TypeError, ValueError) as exc:
            return None, raw_rows, f"malformed candle row at index {idx}: {exc}"
        candles.append(candle)
    return candles, raw_rows, None


def _raw_monotonic_order(candles):
    if len(candles) < 2:
        return "ascending"
    ascending = all(candles[i].open_time < candles[i + 1].open_time for i in range(len(candles) - 1))
    descending = all(candles[i].open_time > candles[i + 1].open_time for i in range(len(candles) - 1))
    if ascending:
        return "ascending"
    if descending:
        return "descending"
    return None


def _raw_gap_count(candles, interval_seconds):
    count = 0
    for i in range(len(candles) - 1):
        delta = abs((candles[i + 1].open_time - candles[i].open_time).total_seconds())
        if abs(delta - interval_seconds) > max(1, interval_seconds * 0.1):
            count += 1
    return count


def _newest_candle_index(candles):
    if not candles:
        return None
    best = 0
    for i in range(1, len(candles)):
        if candles[i].open_time > candles[best].open_time:
            best = i
    return best


@dataclass
class ShadowPosition:
    position_id: str
    strategy: str
    session_id: str
    symbol: str
    entry_reference_price: float
    entry_time: str
    quantity: float = 1.0
    hypothetical: bool = True
    closed: bool = False
    close_reference_price: Optional[float] = None
    hypothetical_pnl: Optional[float] = None

    def to_strategy_position(self):
        return {
            "entry_price": self.entry_reference_price,
            "entry_time": self.entry_time,
            "quantity": self.quantity,
            "shadow": True,
            "hypothetical": True,
        }

    def to_dict(self):
        return {
            "position_id": self.position_id,
            "strategy": self.strategy,
            "session_id": self.session_id,
            "symbol": self.symbol,
            "entry_reference_price": self.entry_reference_price,
            "entry_time": self.entry_time,
            "quantity": self.quantity,
            "hypothetical": True,
            "closed": self.closed,
            "close_reference_price": self.close_reference_price,
            "hypothetical_pnl": self.hypothetical_pnl,
        }


@dataclass
class ShadowRunnerConfig:
    symbol: str = "BTC-USDT"
    interval: str = "5min"
    strategy_params: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    cycles: int = 1
    poll_interval_seconds: Optional[float] = None
    storage_path: str = "backend/research/data/shadow_decisions.jsonl"
    max_file_bytes: int = 10 * 1024 * 1024
    candle_limit: int = 100
    source: str = "kucoin_public"
    timestamp_unit: str = "unverified"
    capture_only: bool = False
    session_id: Optional[str] = None

    def __post_init__(self):
        if not self.symbol or not isinstance(self.symbol, str):
            raise ValueError("symbol must be a non-empty string")
        if self.interval not in SUPPORTED_INTERVALS:
            raise ValueError(f"unsupported interval {self.interval!r}")
        if not isinstance(self.cycles, int) or isinstance(self.cycles, bool) or self.cycles <= 0:
            raise ValueError("cycles must be a positive integer")
        if self.poll_interval_seconds is not None:
            if isinstance(self.poll_interval_seconds, bool) or not isinstance(self.poll_interval_seconds, (int, float)):
                raise ValueError("poll_interval_seconds must be numeric")
            if self.poll_interval_seconds < 0:
                raise ValueError("poll_interval_seconds must be >= 0")
        if not isinstance(self.candle_limit, int) or isinstance(self.candle_limit, bool) or self.candle_limit <= 0:
            raise ValueError("candle_limit must be a positive integer")
        if self.timestamp_unit not in ("seconds", "milliseconds", "unverified"):
            raise ValueError("timestamp_unit must be seconds, milliseconds, or unverified")
        if not isinstance(self.capture_only, bool):
            raise ValueError("capture_only must be bool")
        if self.session_id is None:
            self.session_id = str(uuid.uuid4())
        for name in SUPPORTED_STRATEGIES:
            self.strategy_params.setdefault(name, {})


class ShadowResearchSink:
    def __init__(self, path: str, max_bytes: int = 10 * 1024 * 1024):
        self.path = path
        self.max_bytes = max_bytes

    def _rotate_if_needed(self):
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) >= self.max_bytes:
                rotated = f"{self.path}.{utc_now().strftime('%Y%m%dT%H%M%SZ')}"
                os.replace(self.path, rotated)
        except OSError as exc:
            logger.warning("research sink rotation failed: %s", exc)

    def append(self, record):
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        self._rotate_if_needed()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str, sort_keys=True) + "\n")
            f.flush()


class PublicDataClient(Protocol):
    async def get_candles(self, symbol: str, interval: str, limit: Optional[int] = None) -> List[List[Any]]: ...
    async def get_ticker(self, symbol: str) -> Dict[str, Any]: ...


class ShadowRunner:
    def __init__(self, config, data_client=None, sink=None, clock=utc_now):
        self.config = config
        self.data_client = data_client or KuCoinPublicClient()
        self.sink = sink or ShadowResearchSink(config.storage_path, config.max_file_bytes)
        self.clock = clock
        self.session_id = config.session_id
        self.interval_seconds = _interval_seconds(config.interval)

        self.strategies = {}
        self.positions = {}
        self.strategy_config_errors = {}
        if not config.capture_only:
            for name in SUPPORTED_STRATEGIES:
                params = config.strategy_params.get(name, {})
                try:
                    self.strategies[name] = _build_strategy(name, params, config.interval)
                    self.strategy_config_errors[name] = None
                except (ValueError, ImportError) as exc:
                    self.strategies[name] = None
                    self.strategy_config_errors[name] = str(exc)
                self.positions[name] = None

        self._cycle_count = 0

    def _expected_min_candles(self):
        values = []
        for name in SUPPORTED_STRATEGIES:
            if self.strategy_config_errors.get(name):
                continue
            params = self.config.strategy_params.get(name, {})
            values.append(_warmup_requirement(name, params))
        return max(values) if values else 1

    async def run_cycle(self):
        self._cycle_count += 1
        cycle_id = str(uuid.uuid4())
        cycle_start = self.clock()
        fetch_start = self.clock()

        if self.config.capture_only:
            raw_candles = None
            raw_rows = None
            fetch_error = None
            receive_time = fetch_start
            try:
                raw_candles = await self.data_client.get_candles(
                    self.config.symbol, self.config.interval, limit=self.config.candle_limit
                )
                receive_time = self.clock()
                if raw_candles is None:
                    fetch_error = "fetch returned no data"
                elif not isinstance(raw_candles, list):
                    fetch_error = "fetch returned non-list data"
                else:
                    raw_rows = []
                    for row in raw_candles:
                        try:
                            raw_rows.append(list(row))
                        except Exception:
                            raw_rows.append(row)
                    if len(raw_rows) == 0:
                        fetch_error = "empty candle list"
            except Exception as exc:
                fetch_error = f"candle fetch failed: {exc}"
                receive_time = self.clock()

            capture_record = {
                "record_type": "shadow_capture",
                "session_id": self.session_id,
                "cycle_id": cycle_id,
                "cycle_index": self._cycle_count,
                "cycle_start": cycle_start.isoformat(),
                "fetch_start": fetch_start.isoformat(),
                "receive_time": receive_time.isoformat(),
                "symbol": self.config.symbol,
                "interval": self.config.interval,
                "source": self.config.source,
                "raw_candle_rows": raw_rows if raw_rows is not None else [],
                "raw_candle_count": len(raw_rows) if raw_rows else 0,
                "fetch_error": fetch_error,
                "capture_only": True,
                "strategies_evaluated": False,
                "not_orders": True,
            }
            self.sink.append(capture_record)
            return {
                "session_id": self.session_id,
                "cycle_id": cycle_id,
                "capture_record": capture_record,
                "capture_only": True,
                "decisions": [],
            }

        candles = None
        raw_rows = None
        fetch_error = None
        receive_time = fetch_start
        ticker = None
        reference_price = None
        ticker_error = None

        try:
            raw_candles = await self.data_client.get_candles(
                self.config.symbol, self.config.interval, limit=self.config.candle_limit
            )
            receive_time = self.clock()
            candles, raw_rows, conv_error = _convert_rows(
                raw_candles, self.config.symbol, self.config.interval, receive_time, self.config.source, self.interval_seconds, receive_time, self.config.timestamp_unit
            )
            if conv_error:
                fetch_error = conv_error
                candles = None
        except Exception as exc:
            fetch_error = f"candle fetch failed: {exc}"
            receive_time = self.clock()

        try:
            ticker = await self.data_client.get_ticker(self.config.symbol)
            if isinstance(ticker, dict):
                rp = ticker.get("price")
                if rp is not None:
                    reference_price = float(rp)
        except Exception as exc:
            ticker_error = f"ticker fetch failed: {exc}"

        if candles is None and fetch_error is None:
            fetch_error = "candle fetch failed"

        if candles is None:
            data_quality = classify_data_quality(
                None,
                now=self.clock(),
                interval_seconds=self.interval_seconds,
                expected_min_candles=self._expected_min_candles(),
            )
        else:
            data_quality = classify_data_quality(
                candles,
                now=self.clock(),
                interval_seconds=self.interval_seconds,
                expected_min_candles=self._expected_min_candles(),
            )

        abstain = False
        abstain_reasons = []
        raw_order = None
        validation_error = None
        if fetch_error:
            abstain = True
            abstain_reasons.append(fetch_error)
        if candles is None:
            abstain = True
            abstain_reasons.append("no candles available")
        if candles is not None:
            if any(c.is_malformed() for c in candles):
                validation_error = "malformed OHLCV values"
            raw_order = _raw_monotonic_order(candles)
            if raw_order is None:
                validation_error = "mixed or duplicate timestamp order"
            gaps = _raw_gap_count(candles, self.interval_seconds) if raw_order is not None else 0
            if gaps > 0:
                validation_error = "inconsistent interval spacing (gaps)"
            if validation_error:
                abstain = True
                abstain_reasons.append(validation_error)
        if data_quality.state != DataState.OK and candles is not None:
            # Data quality is evaluated on the normalized strategy window below;
            # raw validation errors are already recorded above.
            pass
        if reference_price is None:
            abstain = True
            abstain_reasons.append("reference price unavailable")
        if ticker_error:
            abstain = True
            abstain_reasons.append(ticker_error)

        # Normalize only after strict raw validation. A separate copy is used;
        # raw rows/candles are never overwritten.
        normalized_candles = []
        normalized_rows = []
        normalized = False
        normalization_reasons = []
        newest_index = _newest_candle_index(candles) if candles else None
        forming_excluded = False
        if candles is not None and raw_order is not None and not validation_error:
            if newest_index is not None and not candles[newest_index].complete:
                forming_excluded = True
                normalization_reasons.append("newest forming candle excluded from strategy input")
            selected_indices = [
                i for i in range(len(candles))
                if not (forming_excluded and i == newest_index)
            ]
            if raw_order == "descending":
                selected_indices = list(reversed(selected_indices))
                normalized = True
                normalization_reasons.append("strictly descending raw window reversed to chronological order")
            if forming_excluded:
                normalized = True
            if not selected_indices:
                abstain = True
                abstain_reasons.append("no strategy input after forming-candle exclusion")
            else:
                normalized_candles = [candles[i] for i in selected_indices]
                normalized_rows = [raw_rows[i] for i in selected_indices]

        # Data quality on the actual strategy input window.
        if abstain or not normalized_candles:
            data_quality = classify_data_quality(
                None if abstain else (normalized_candles or None),
                now=self.clock(),
                interval_seconds=self.interval_seconds,
                expected_min_candles=self._expected_min_candles(),
            )
        else:
            data_quality = classify_data_quality(
                normalized_candles,
                now=self.clock(),
                interval_seconds=self.interval_seconds,
                expected_min_candles=self._expected_min_candles(),
            )
        if not abstain and data_quality.state != DataState.OK:
            abstain = True
            abstain_reasons.append(f"data quality {data_quality.state.value}")

        manifest = None
        if not abstain and normalized_candles:
            try:
                manifest = CandleWindowManifest(
                    symbol=self.config.symbol,
                    interval=self.config.interval,
                    start_open_time=normalized_candles[0].open_time,
                    end_open_time=normalized_candles[-1].open_time,
                    candle_hashes=tuple(c.content_hash for c in normalized_candles),
                    open_times=tuple(c.open_time for c in normalized_candles),
                    latest_candle_complete=bool(normalized_candles[-1].complete),
                )
            except Exception as exc:
                abstain = True
                abstain_reasons.append(f"manifest build failed: {exc}")
                manifest = None

        normalization_reason = "; ".join(normalization_reasons) if normalization_reasons else "none; raw window already chronological and complete"

        raw_newest_index = _newest_candle_index(candles) if candles else None
        raw_newest_candle = candles[raw_newest_index] if (candles and raw_newest_index is not None) else None
        strategy_last_candle = normalized_candles[-1] if normalized_candles else None
        strategy_first_candle = normalized_candles[0] if normalized_candles else None
        decision_candle_open_time = strategy_last_candle.open_time if strategy_last_candle else None
        raw_newest_raw_timestamp = raw_rows[raw_newest_index][0] if (raw_rows and raw_newest_index is not None and raw_newest_index < len(raw_rows)) else None
        strategy_last_raw_timestamp = normalized_rows[-1][0] if normalized_rows else None

        decision_time = self.clock()
        strategy_rows = [list(r) for r in normalized_rows] if (not abstain and normalized_rows) else None
        decisions = []

        # Persist the exact raw and strategy-input windows durably.
        window_record = {
            "record_type": "candle_window",
            "session_id": self.session_id,
            "cycle_id": cycle_id,
            "symbol": self.config.symbol,
            "interval": self.config.interval,
            "timestamp_unit": self.config.timestamp_unit,
            "raw_candle_rows": raw_rows if raw_rows is not None else [],
            "raw_candle_count": len(raw_rows) if raw_rows else 0,
            "raw_candle_hashes": [c.content_hash for c in candles] if candles else [],
            "raw_order": raw_order,
            "normalized": normalized,
            "normalization_reason": normalization_reason,
            "forming_candle_excluded": forming_excluded,
            "raw_newest_open_time": raw_newest_raw_timestamp,
            "raw_newest_complete": bool(raw_newest_candle.complete) if raw_newest_candle else None,
            "strategy_window_first_open_time": normalized_rows[0][0] if normalized_rows else None,
            "strategy_window_last_open_time": strategy_last_raw_timestamp,
            "strategy_window_latest_complete": bool(strategy_last_candle.complete) if strategy_last_candle else None,
            "strategy_input_hashes": [c.content_hash for c in normalized_candles] if normalized_candles else [],
            "strategy_input_rows": strategy_rows if strategy_rows is not None else [],
            "strategy_input_count": len(strategy_rows) if strategy_rows else 0,
            "strategy_input_is_raw_copy": strategy_rows is not None and strategy_rows == (raw_rows or []),
            "strategy_input_identical_to_raw": strategy_rows is not None and strategy_rows == (raw_rows or []),
            "normalization": normalization_reason,
            "manifest_hash": manifest.manifest_hash if manifest else None,
        }
        self.sink.append(window_record)

        for name in SUPPORTED_STRATEGIES:
            strategy = self.strategies[name]
            params = self.config.strategy_params.get(name, {})
            params_fingerprint = stable_hash({"strategy": name, "params": params})
            position_before = self.positions[name]
            strategy_position = position_before.to_strategy_position() if (position_before is not None and not position_before.closed) else None

            strategy_abstain_reasons = list(abstain_reasons)
            config_error = self.strategy_config_errors.get(name)
            if config_error:
                strategy_abstain_reasons.append(f"strategy configuration invalid: {config_error}")
            strategy_abstained = abstain or bool(config_error)

            if strategy_abstained:
                signal = {"action": "hold", "reason": "shadow_abstention: " + "; ".join(strategy_abstain_reasons)}
                action = SignalAction.HOLD
            else:
                try:
                    signal = strategy.get_signal(strategy_rows, reference_price, strategy_position)
                    action_str = str(signal.get("action", "hold")).lower()
                    action = SignalAction(action_str) if action_str in ("buy", "sell", "hold") else SignalAction.HOLD
                except Exception as exc:
                    signal = {"action": "hold", "reason": f"strategy error: {exc}"}
                    action = SignalAction.HOLD
                    abstain_reasons.append(f"{name}: {exc}")

            reason = str(signal.get("reason", ""))

            position_after = position_before
            hypothetical_trade = None
            if (not strategy_abstained) and action == SignalAction.BUY and position_after is None:
                pos = ShadowPosition(
                    position_id=str(uuid.uuid4()),
                    strategy=name,
                    session_id=self.session_id,
                    symbol=self.config.symbol,
                    entry_reference_price=float(reference_price),
                    entry_time=decision_time.isoformat(),
                    quantity=1.0,
                )
                self.positions[name] = pos
                position_after = pos
                hypothetical_trade = {
                    "type": "shadow_buy_open",
                    "assumed_entry_reference_price": float(reference_price),
                    "hypothetical": True,
                    "exchange_order_created": False,
                }
            elif (not strategy_abstained) and action == SignalAction.SELL and position_after is not None and not position_after.closed:
                pos = position_after
                pos.closed = True
                pos.close_reference_price = float(reference_price)
                pos.hypothetical_pnl = (float(reference_price) - pos.entry_reference_price) * pos.quantity
                hypothetical_trade = {
                    "type": "shadow_sell_close",
                    "assumed_exit_reference_price": float(reference_price),
                    "hypothetical_pnl": pos.hypothetical_pnl,
                    "hypothetical": True,
                    "exchange_order_created": False,
                }
                self.positions[name] = None
                position_after = None

            extra = {
                "session_id": self.session_id,
                "cycle_id": cycle_id,
                "cycle_index": self._cycle_count,
                "abstained": strategy_abstained,
                "abstention_reasons": list(strategy_abstain_reasons) if strategy_abstained else [],
                "signal": signal,
                "virtual_position_before": position_before.to_dict() if position_before else None,
                "virtual_position_after": position_after.to_dict() if position_after else None,
                "hypothetical_trade": hypothetical_trade,
                "raw_candle_count": len(raw_rows) if raw_rows else 0,
                "raw_candle_rows": raw_rows if raw_rows is not None else [],
                "strategy_input_rows": strategy_rows if strategy_rows is not None else [],
                "raw_preserved": True,
                "raw_order": raw_order,
                "normalized": normalized,
                "normalization_reason": normalization_reason,
                "forming_candle_excluded": forming_excluded,
                "newest_candle_index": newest_index,
                "raw_newest_open_time": raw_newest_raw_timestamp,
                "raw_newest_complete": bool(raw_newest_candle.complete) if raw_newest_candle else None,
                "strategy_window_first_open_time": normalized_rows[0][0] if normalized_rows else None,
                "strategy_window_last_open_time": strategy_last_raw_timestamp,
                "strategy_window_latest_complete": bool(strategy_last_candle.complete) if strategy_last_candle else None,
                "strategy_input_hashes": [c.content_hash for c in normalized_candles] if normalized_candles else [],
                "raw_first_open_time": raw_rows[0][0] if raw_rows else None,
                "raw_last_open_time": raw_rows[-1][0] if raw_rows else None,
                "strategy_input_count": len(strategy_rows) if strategy_rows else 0,
                "strategy_input_is_raw_copy": strategy_rows is not None and strategy_rows == (raw_rows or []),
                "raw_candle_hashes": [c.content_hash for c in candles] if candles else [],
                "reference_price": reference_price,
                "fetch_error": fetch_error,
                "ticker_error": ticker_error,
                "hypothetical": True,
                "shadow": True,
                "not_an_executed_trade": True,
            }

            snapshot = DecisionSnapshot(
                decision_id=str(uuid.uuid4()),
                decision_time=decision_time,
                data_receive_time=receive_time,
                candle_open_time=decision_candle_open_time,
                symbol=self.config.symbol,
                interval=self.config.interval,
                strategy=name,
                strategy_version=f"existing:{name}",
                params_fingerprint=params_fingerprint,
                action=action,
                reason=reason,
                candle_window=manifest,
                data_quality=data_quality,
                bot_ref=None,
                last_price=reference_price,
                provenance=f"{self.config.source}:public_market_data",
                extra=extra,
            )
            decisions.append(snapshot)

            record = snapshot.to_dict()
            record["session_id"] = self.session_id
            record["cycle_id"] = cycle_id
            record["raw_candle_rows"] = raw_rows if raw_rows is not None else []
            record["raw_order"] = raw_order
            record["raw_newest_open_time"] = raw_newest_raw_timestamp
            record["raw_newest_complete"] = bool(raw_newest_candle.complete) if raw_newest_candle else None
            record["strategy_window_last_open_time"] = strategy_last_raw_timestamp
            record["normalized"] = normalized
            record["normalization_reason"] = normalization_reason
            record["strategy_input_rows"] = strategy_rows if strategy_rows is not None else []
            record["candle_window_record"] = "candle_window"
            self.sink.append(record)

        cycle_record = {
            "record_type": "shadow_cycle",
            "session_id": self.session_id,
            "cycle_id": cycle_id,
            "cycle_index": self._cycle_count,
            "cycle_start": cycle_start.isoformat(),
            "decision_time": decision_time.isoformat(),
            "symbol": self.config.symbol,
            "interval": self.config.interval,
            "data_quality": data_quality.to_dict(),
            "abstained": abstain,
            "abstention_reasons": abstain_reasons,
            "reference_price": reference_price,
            "candle_count": len(candles) if candles else 0,
            "decision_ids": [d.decision_id for d in decisions],
            "shadow": True,
            "not_orders": True,
        }
        self.sink.append(cycle_record)

        return {
            "session_id": self.session_id,
            "cycle_id": cycle_id,
            "decisions": decisions,
            "data_quality": data_quality,
            "abstained": abstain,
            "abstention_reasons": abstain_reasons,
        }

    async def run_session(self):
        results = []
        for i in range(self.config.cycles):
            if i > 0 and self.config.poll_interval_seconds:
                await asyncio.sleep(self.config.poll_interval_seconds)
            res = await self.run_cycle()
            results.append(res)
        return results


def _default_params():
    return {
        "rsi_scalping": {
            "timeframe": "5min",
            "rsi_period": 14,
            "oversold_threshold": 30.0,
            "overbought_threshold": 70.0,
            "take_profit_percent": 2.0,
            "stop_loss_percent": 1.5,
        },
        "grid_trading": {
            "timeframe": "5min",
            "lower_price": None,
            "upper_price": None,
            "grid_levels": 10,
        },
        "bollinger_bands": {
            "timeframe": "5min",
            "period": 20,
            "std_dev": 2.0,
            "take_profit_percent": 2.0,
            "stop_loss_percent": 1.5,
        },
        "ma_crossover": {
            "timeframe": "5min",
            "fast_period": 9,
            "slow_period": 21,
            "take_profit_percent": 2.0,
            "stop_loss_percent": 1.5,
        },
    }


def _load_params_file(path, interval):
    base = _default_params()
    for name in base:
        base[name]["timeframe"] = interval
    if not path:
        return base
    with open(path, "r", encoding="utf-8") as f:
        user = json.load(f)
    if not isinstance(user, dict):
        raise ValueError("params file must contain a JSON object")
    merged = dict(base)
    for name, params in user.items():
        if name not in SUPPORTED_STRATEGIES:
            raise ValueError(f"unknown strategy in params file: {name}")
        if not isinstance(params, dict):
            raise ValueError(f"params for {name} must be an object")
        merged[name] = params
    return merged


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Research-only shadow runner (manual)")
    parser.add_argument("--symbol", default="BTC-USDT")
    parser.add_argument("--interval", default="5min")
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--poll-interval-seconds", type=float, default=None)
    parser.add_argument("--storage-path", default="backend/research/data/shadow_decisions.jsonl")
    parser.add_argument("--params-file", default=None)
    parser.add_argument("--candle-limit", type=int, default=100)
    parser.add_argument("--max-file-bytes", type=int, default=10 * 1024 * 1024)
    parser.add_argument("--capture-only", action="store_true", default=False)
    parser.add_argument("--timestamp-unit", choices=("unverified", "seconds", "milliseconds"), default="unverified")
    return parser.parse_args(argv)


async def _main_async(args, data_client=None):
    params = {} if args.capture_only else _load_params_file(args.params_file, args.interval)
    config = ShadowRunnerConfig(
        symbol=args.symbol,
        interval=args.interval,
        strategy_params=params,
        cycles=args.cycles,
        poll_interval_seconds=args.poll_interval_seconds,
        storage_path=args.storage_path,
        candle_limit=args.candle_limit,
        max_file_bytes=args.max_file_bytes,
        timestamp_unit=args.timestamp_unit,
        capture_only=args.capture_only,
    )
    runner = ShadowRunner(config, data_client=data_client)
    results = await runner.run_session()
    print(f"session_id={runner.session_id}")
    print(f"cycles={len(results)}")
    for r in results:
        if r.get("capture_only"):
            capture = r.get("capture_record", {})
            print(
                "cycle={} capture_completed=true captured_rows={} fetch_error={}".format(
                    r.get("cycle_id"),
                    capture.get("raw_candle_count", 0),
                    capture.get("fetch_error"),
                )
            )
        else:
            print(
                "cycle={} abstained={} decisions={}".format(
                    r.get("cycle_id"),
                    r.get("abstained"),
                    len(r.get("decisions", [])),
                )
            )
    return 0


def main(argv=None, data_client=None):
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    return asyncio.run(_main_async(args, data_client=data_client))


if __name__ == "__main__":
    raise SystemExit(main())
