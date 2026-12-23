"""Offline replay harness for alternative exit policies.

This module never touches live exchanges or databases. It evaluates exit
policies on historical price bars and reports metrics. Historical entry
decisions are held fixed by the caller.

Important limitations:
- Latency is not modeled; supplied bars are assumed to be aligned to the
  decision time available to the strategy.
- Spread is modeled as a transaction cost on both entry and exit.
- Partial fills are scenario assumptions, not realistic exchange behavior.
- End-of-window liquidation is an explicit assumption and is reported
  separately from policy-triggered exits.
- Intrabar order is unknown; trailing-stop state is updated only after a bar
  closes, and ambiguous stop/target bars use the fixed conservative stop-first
  rule (the removed configuration option is not supported).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol


class ExitReason(str, Enum):
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    TRAILING_STOP = "trailing_stop"
    TIME_EXIT = "time_exit"
    MAX_LOSS = "max_loss"
    SIGNAL = "signal"
    END_OF_DATA = "end_of_data"
    END_OF_WINDOW = "end_of_window"
    REJECTED = "rejected"
    UNKNOWN = "unknown"


def _require_tz(dt: datetime, name: str) -> None:
    if dt.tzinfo is None:
        raise ValueError(f"{name} must be timezone-aware")


def _finite(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


@dataclass(frozen=True)
class PriceBar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    def __post_init__(self) -> None:
        _require_tz(self.timestamp, "PriceBar.timestamp")
        for name in ("open", "high", "low", "close", "volume"):
            _finite(getattr(self, name), f"PriceBar.{name}")
        if self.high < self.low:
            raise ValueError("PriceBar.high must be >= PriceBar.low")
        if self.high < max(self.open, self.close):
            raise ValueError("PriceBar.high must be >= open and close")
        if self.low > min(self.open, self.close):
            raise ValueError("PriceBar.low must be <= open and close")
        if self.volume < 0:
            raise ValueError("PriceBar.volume must be >= 0")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
        }


@dataclass
class TradeEntry:
    """A fixed historical entry decision."""

    entry_id: str
    symbol: str
    entry_time: datetime
    entry_price: float
    quantity: float
    side: str = "long"

    def __post_init__(self) -> None:
        if not self.entry_id:
            raise ValueError("TradeEntry.entry_id must not be empty")
        if not self.symbol:
            raise ValueError("TradeEntry.symbol must not be empty")
        _require_tz(self.entry_time, "TradeEntry.entry_time")
        _finite(self.entry_price, "TradeEntry.entry_price")
        _finite(self.quantity, "TradeEntry.quantity")
        if self.entry_price <= 0:
            raise ValueError("TradeEntry.entry_price must be > 0")
        if self.quantity <= 0:
            raise ValueError("TradeEntry.quantity must be > 0")
        if self.side != "long":
            raise ValueError("only long entries are supported")


@dataclass
class ReplayConfig:
    fee_rate: float = 0.001
    fixed_fee: float = 0.0
    slippage_pct: float = 0.0005
    spread_pct: float = 0.0005
    fill_ratio: float = 1.0
    entry_fill_ratio: Optional[float] = None
    exit_fill_ratio: Optional[float] = None
    rejected: bool = False

    def __post_init__(self) -> None:
        for name in ("fee_rate", "fixed_fee", "slippage_pct", "spread_pct", "fill_ratio"):
            _finite(getattr(self, name), f"ReplayConfig.{name}")
        if self.entry_fill_ratio is not None:
            _finite(self.entry_fill_ratio, "ReplayConfig.entry_fill_ratio")
        if self.exit_fill_ratio is not None:
            _finite(self.exit_fill_ratio, "ReplayConfig.exit_fill_ratio")
        if self.fill_ratio < 0 or self.fill_ratio > 1:
            raise ValueError("ReplayConfig.fill_ratio must be in [0, 1]")
        if self.entry_fill_ratio is None:
            self.entry_fill_ratio = self.fill_ratio
        if self.exit_fill_ratio is None:
            self.exit_fill_ratio = self.fill_ratio
        for value, name in (
            (self.entry_fill_ratio, "entry_fill_ratio"),
            (self.exit_fill_ratio, "exit_fill_ratio"),
        ):
            if value < 0 or value > 1:
                raise ValueError(f"ReplayConfig.{name} must be in [0, 1]")
        for name in ("fee_rate", "slippage_pct", "spread_pct"):
            if getattr(self, name) < 0:
                raise ValueError(f"ReplayConfig.{name} must be >= 0")
        if self.fixed_fee < 0:
            raise ValueError("ReplayConfig.fixed_fee must be >= 0")
        pass


@dataclass
class ExitResult:
    entry_id: str
    policy: str
    exit_reason: ExitReason
    exit_bar_index: Optional[int]
    exit_time: Optional[datetime]
    exit_price: Optional[float]
    quantity_filled: float
    gross_pnl: float
    fees: float
    net_pnl: float
    holding_bars: int
    status: str  # policy_exit / partial_exit / end_of_window / open / rejected / unknown
    ambiguous_bar: bool = False
    remaining_quantity: float = 0.0
    remaining_value: Optional[float] = None
    remaining_entry_costs: float = 0.0
    residual_unrealized_pnl: float = 0.0
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "policy": self.policy,
            "exit_reason": self.exit_reason.value,
            "exit_bar_index": self.exit_bar_index,
            "exit_time": self.exit_time.isoformat() if self.exit_time else None,
            "exit_price": self.exit_price,
            "quantity_filled": self.quantity_filled,
            "gross_pnl": self.gross_pnl,
            "fees": self.fees,
            "net_pnl": self.net_pnl,
            "holding_bars": self.holding_bars,
            "status": self.status,
            "ambiguous_bar": self.ambiguous_bar,
            "remaining_quantity": self.remaining_quantity,
            "remaining_value": self.remaining_value,
            "remaining_entry_costs": self.remaining_entry_costs,
            "residual_unrealized_pnl": self.residual_unrealized_pnl,
            "notes": self.notes,
        }


class ExitPolicy(Protocol):
    name: str

    def triggered(self, entry: TradeEntry, bar: PriceBar, state: Dict[str, Any]) -> tuple[bool, ExitReason, float]:
        ...


def _validate_policy(policy: ExitPolicy) -> None:
    if not hasattr(policy, "name") or not hasattr(policy, "triggered"):
        raise ValueError("invalid exit policy")
    thresholds = getattr(policy, "threshold_pct", None)
    if thresholds is not None:
        _finite(thresholds, f"{policy.name}.threshold_pct")
        if thresholds < 0:
            raise ValueError(f"{policy.name}.threshold_pct must be >= 0")
    for attr in ("trail_pct", "max_loss_pct"):
        value = getattr(policy, attr, None)
        if value is not None:
            _finite(value, f"{policy.name}.{attr}")
            if value < 0:
                raise ValueError(f"{policy.name}.{attr} must be >= 0")
    max_bars = getattr(policy, "max_bars", None)
    if max_bars is not None:
        if not isinstance(max_bars, int) or isinstance(max_bars, bool) or max_bars <= 0:
            raise ValueError(f"{policy.name}.max_bars must be a positive integer")


class StopLossPolicy:
    def __init__(self, threshold_pct: float):
        _finite(threshold_pct, "StopLossPolicy.threshold_pct")
        if threshold_pct < 0:
            raise ValueError("StopLossPolicy.threshold_pct must be >= 0")
        self.threshold_pct = threshold_pct
        self.name = f"stop_loss_{threshold_pct:.4f}"

    def triggered(self, entry, bar, state):
        level = entry.entry_price * (1 - self.threshold_pct / 100.0)
        return bar.low <= level, ExitReason.STOP_LOSS, level


class TakeProfitPolicy:
    def __init__(self, threshold_pct: float):
        _finite(threshold_pct, "TakeProfitPolicy.threshold_pct")
        if threshold_pct < 0:
            raise ValueError("TakeProfitPolicy.threshold_pct must be >= 0")
        self.threshold_pct = threshold_pct
        self.name = f"take_profit_{threshold_pct:.4f}"

    def triggered(self, entry, bar, state):
        level = entry.entry_price * (1 + self.threshold_pct / 100.0)
        return bar.high >= level, ExitReason.TAKE_PROFIT, level


class TrailingStopPolicy:
    def __init__(self, trail_pct: float):
        _finite(trail_pct, "TrailingStopPolicy.trail_pct")
        if trail_pct < 0:
            raise ValueError("TrailingStopPolicy.trail_pct must be >= 0")
        self.trail_pct = trail_pct
        self.name = f"trailing_stop_{trail_pct:.4f}"

    def triggered(self, entry, bar, state):
        # Use the peak from bars that have already closed. The current bar's
        # high cannot be assumed to occur before its low.
        peak = state.get("peak", entry.entry_price)
        level = peak * (1 - self.trail_pct / 100.0)
        return bar.low <= level, ExitReason.TRAILING_STOP, level


class TimeExitPolicy:
    def __init__(self, max_bars: int):
        if not isinstance(max_bars, int) or isinstance(max_bars, bool) or max_bars <= 0:
            raise ValueError("TimeExitPolicy.max_bars must be a positive integer")
        self.max_bars = max_bars
        self.name = f"time_exit_{max_bars}"

    def triggered(self, entry, bar, state):
        return state.get("bar_index", 0) + 1 >= self.max_bars, ExitReason.TIME_EXIT, bar.close


class MaxLossPolicy:
    def __init__(self, max_loss_pct: float):
        _finite(max_loss_pct, "MaxLossPolicy.max_loss_pct")
        if max_loss_pct < 0:
            raise ValueError("MaxLossPolicy.max_loss_pct must be >= 0")
        self.max_loss_pct = max_loss_pct
        self.name = f"max_loss_{max_loss_pct:.4f}"

    def triggered(self, entry, bar, state):
        level = entry.entry_price * (1 - self.max_loss_pct / 100.0)
        return bar.low <= level, ExitReason.MAX_LOSS, level


class SignalExitPolicy:
    """Signals are aligned to the filtered future-bar sequence, not original
    input bars. Pre-entry bars are removed before indexing, so callers must
    provide one signal per post-entry bar.
    """

    def __init__(self, signals: List[bool]):
        if not isinstance(signals, list):
            raise ValueError("SignalExitPolicy.signals must be a list")
        self.signals = list(signals)
        self.name = "signal_exit"

    def triggered(self, entry, bar, state):
        idx = state.get("bar_index", 0)
        sig = self.signals[idx] if idx < len(self.signals) else False
        return bool(sig), ExitReason.SIGNAL, bar.close


def _apply_slippage_sell(price: float, cfg: ReplayConfig) -> float:
    return price * (1 - cfg.slippage_pct)


def _entry_notional(entry: TradeEntry) -> float:
    return entry.entry_price * entry.quantity


def _future_bars(entry: TradeEntry, bars: List[PriceBar]) -> List[PriceBar]:
    # Deterministic, documented filtering: only bars strictly after entry can
    # influence a replay. Bars at or before entry are discarded from analysis.
    if not isinstance(bars, list):
        raise ValueError("bars must be a list")
    validated: List[PriceBar] = []
    previous: Optional[datetime] = None
    for bar in bars:
        if not isinstance(bar, PriceBar):
            raise ValueError("bars must contain PriceBar instances")
        if previous is not None and bar.timestamp <= previous:
            raise ValueError("bars must be strictly chronologically ordered")
        previous = bar.timestamp
        validated.append(bar)
    return [b for b in validated if b.timestamp > entry.entry_time]


def _execution_price(reason: ExitReason, level: float, bar: PriceBar) -> float:
    if reason in (ExitReason.STOP_LOSS, ExitReason.TRAILING_STOP, ExitReason.MAX_LOSS):
        return bar.open if bar.open < level else level
    if reason == ExitReason.TAKE_PROFIT:
        return bar.open if bar.open > level else level
    return level


def _cost_components(entry, cfg, exit_price, held_qty, exit_qty):
    """Return (realized_fees, residual_entry_costs).

    Entry-side percentage costs and the entry fixed fee are allocated pro rata
    to the exited quantity for realized P&L. The residual entry costs remain
    attached to the unsold quantity and are reported separately.
    """
    entry_rate = cfg.fee_rate + cfg.spread_pct
    exit_rate = cfg.fee_rate + cfg.spread_pct

    allocated_entry_cost = entry.entry_price * exit_qty * entry_rate
    residual_entry_pct = entry.entry_price * (held_qty - exit_qty) * entry_rate

    if held_qty > 0:
        allocated_entry_fixed = cfg.fixed_fee * (exit_qty / held_qty)
        residual_entry_fixed = cfg.fixed_fee * ((held_qty - exit_qty) / held_qty)
    else:
        allocated_entry_fixed = 0.0
        residual_entry_fixed = 0.0

    realized_entry_cost = allocated_entry_cost + allocated_entry_fixed
    exit_cost = exit_price * exit_qty * exit_rate
    if exit_qty > 0:
        exit_cost += cfg.fixed_fee

    realized_fees = realized_entry_cost + exit_cost
    residual_entry_costs = residual_entry_pct + residual_entry_fixed
    return realized_fees, residual_entry_costs


def simulate_exit(policy, entry, bars, cfg):
    _validate_policy(policy)
    if not isinstance(entry, TradeEntry):
        raise ValueError("entry must be a TradeEntry")
    if not isinstance(cfg, ReplayConfig):
        raise ValueError("cfg must be a ReplayConfig")
    future = _future_bars(entry, bars)

    held_qty = entry.quantity * cfg.entry_fill_ratio

    if cfg.rejected or cfg.entry_fill_ratio <= 0:
        return ExitResult(
            entry_id=entry.entry_id,
            policy=getattr(policy, "name", "unknown"),
            exit_reason=ExitReason.REJECTED,
            exit_bar_index=None,
            exit_time=None,
            exit_price=None,
            quantity_filled=0.0,
            gross_pnl=0.0,
            fees=0.0,
            net_pnl=0.0,
            holding_bars=0,
            status="rejected",
            remaining_quantity=0.0,
            remaining_value=0.0,
            notes="entry rejected or unfilled",
        )

    if cfg.exit_fill_ratio <= 0:
        last_close = future[-1].close if future else entry.entry_price
        return ExitResult(
            entry_id=entry.entry_id,
            policy=getattr(policy, "name", "unknown"),
            exit_reason=ExitReason.UNKNOWN,
            exit_bar_index=None,
            exit_time=None,
            exit_price=None,
            quantity_filled=0.0,
            gross_pnl=0.0,
            fees=0.0,
            net_pnl=0.0,
            holding_bars=len(future),
            status="open",
            remaining_quantity=held_qty,
            remaining_value=held_qty * last_close,
            remaining_entry_costs=entry.entry_price * held_qty * (cfg.fee_rate + cfg.spread_pct) + (cfg.fixed_fee if held_qty > 0 else 0.0),
            residual_unrealized_pnl=held_qty * (last_close - entry.entry_price),
            notes="exit not filled",
        )

    exit_qty = held_qty * cfg.exit_fill_ratio
    state = {"peak": entry.entry_price, "bar_index": 0}

    for i, bar in enumerate(future):
        state["bar_index"] = i
        trig, reason, level = policy.triggered(entry, bar, state)

        if not trig:
            state["peak"] = max(state["peak"], bar.high)
            continue

        base_exit = _execution_price(reason, level, bar)
        exit_price = _apply_slippage_sell(base_exit, cfg)
        fees, remaining_entry_costs = _cost_components(entry, cfg, exit_price, held_qty, exit_qty)
        gross_pnl = (exit_price - entry.entry_price) * exit_qty
        net_pnl = gross_pnl - fees
        remaining = held_qty - exit_qty
        status = "partial_exit" if remaining > 0 else "policy_exit"
        return ExitResult(
            entry_id=entry.entry_id,
            policy=getattr(policy, "name", "unknown"),
            exit_reason=reason,
            exit_bar_index=i,
            exit_time=bar.timestamp,
            exit_price=exit_price,
            quantity_filled=exit_qty,
            gross_pnl=gross_pnl,
            fees=fees,
            net_pnl=net_pnl,
            holding_bars=i + 1,
            status=status,
            ambiguous_bar=False,
            remaining_quantity=remaining,
            remaining_value=remaining * exit_price if remaining > 0 else 0.0,
            remaining_entry_costs=remaining_entry_costs,
            residual_unrealized_pnl=remaining * (exit_price - entry.entry_price) if remaining > 0 else 0.0,
            notes="",
        )

    if not future:
        return ExitResult(
            entry_id=entry.entry_id,
            policy=getattr(policy, "name", "unknown"),
            exit_reason=ExitReason.UNKNOWN,
            exit_bar_index=None,
            exit_time=None,
            exit_price=None,
            quantity_filled=0.0,
            gross_pnl=0.0,
            fees=0.0,
            net_pnl=0.0,
            holding_bars=0,
            status="open",
            remaining_quantity=held_qty,
            remaining_value=held_qty * entry.entry_price,
            remaining_entry_costs=entry.entry_price * held_qty * (cfg.fee_rate + cfg.spread_pct) + (cfg.fixed_fee if held_qty > 0 else 0.0),
            residual_unrealized_pnl=0.0,
            notes="no future bars",
        )

    last = future[-1]
    exit_price = _apply_slippage_sell(last.close, cfg)
    fees, remaining_entry_costs = _cost_components(entry, cfg, exit_price, held_qty, exit_qty)
    gross_pnl = (exit_price - entry.entry_price) * exit_qty
    net_pnl = gross_pnl - fees
    remaining = held_qty - exit_qty
    status = "partial_end_of_window" if remaining > 0 else "end_of_window"
    return ExitResult(
        entry_id=entry.entry_id,
        policy=getattr(policy, "name", "unknown"),
        exit_reason=ExitReason.END_OF_WINDOW,
        exit_bar_index=len(future) - 1,
        exit_time=last.timestamp,
        exit_price=exit_price,
        quantity_filled=exit_qty,
        gross_pnl=gross_pnl,
        fees=fees,
        net_pnl=net_pnl,
        holding_bars=len(future),
        status=status,
        ambiguous_bar=False,
        remaining_quantity=remaining,
        remaining_value=remaining * exit_price if remaining > 0 else 0.0,
        remaining_entry_costs=remaining_entry_costs,
        notes="end-of-window liquidation assumption",
    )


REASON_PRIORITY = {
    ExitReason.STOP_LOSS: 0,
    ExitReason.TRAILING_STOP: 0,
    ExitReason.MAX_LOSS: 0,
    ExitReason.TAKE_PROFIT: 1,
    ExitReason.TIME_EXIT: 2,
    ExitReason.SIGNAL: 2,
}


def simulate_combined_exit(policies, entry, bars, cfg):
    if not isinstance(policies, list) or not policies:
        raise ValueError("policies must be a non-empty list")
    for p in policies:
        _validate_policy(p)
    if not isinstance(entry, TradeEntry):
        raise ValueError("entry must be a TradeEntry")
    if not isinstance(cfg, ReplayConfig):
        raise ValueError("cfg must be a ReplayConfig")
    future = _future_bars(entry, bars)

    held_qty = entry.quantity * cfg.entry_fill_ratio

    if cfg.rejected or cfg.entry_fill_ratio <= 0:
        held_qty = 0.0
        return ExitResult(
            entry_id=entry.entry_id,
            policy="combined",
            exit_reason=ExitReason.REJECTED,
            exit_bar_index=None,
            exit_time=None,
            exit_price=None,
            quantity_filled=0.0,
            gross_pnl=0.0,
            fees=0.0,
            net_pnl=0.0,
            holding_bars=0,
            status="rejected",
            remaining_quantity=0.0,
            remaining_value=0.0,
            notes="entry rejected or unfilled",
        )

    if cfg.exit_fill_ratio <= 0:
        last_close = future[-1].close if future else entry.entry_price
        return ExitResult(
            entry_id=entry.entry_id,
            policy="combined",
            exit_reason=ExitReason.UNKNOWN,
            exit_bar_index=None,
            exit_time=None,
            exit_price=None,
            quantity_filled=0.0,
            gross_pnl=0.0,
            fees=0.0,
            net_pnl=0.0,
            holding_bars=len(future),
            status="open",
            remaining_quantity=held_qty,
            remaining_value=held_qty * last_close,
            remaining_entry_costs=entry.entry_price * held_qty * (cfg.fee_rate + cfg.spread_pct) + (cfg.fixed_fee if held_qty > 0 else 0.0),
            residual_unrealized_pnl=held_qty * (last_close - entry.entry_price),
            notes="exit not filled",
        )

    exit_qty = held_qty * cfg.exit_fill_ratio
    state = {"peak": entry.entry_price, "bar_index": 0}
    chosen_policy = None
    chosen_reason = None
    chosen_level = None
    chosen_index = None
    ambiguous = False

    for i, bar in enumerate(future):
        state["bar_index"] = i
        triggered = []
        for p in policies:
            trig, reason, level = p.triggered(entry, bar, state)
            if trig:
                triggered.append((p, reason, level))
        if not triggered:
            state["peak"] = max(state["peak"], bar.high)
            continue
        triggered.sort(key=lambda x: (REASON_PRIORITY.get(x[1], 9), getattr(x[0], "name", "")))
        chosen_policy, chosen_reason, chosen_level = triggered[0]
        chosen_index = i
        stop_like = any(r in (ExitReason.STOP_LOSS, ExitReason.TRAILING_STOP, ExitReason.MAX_LOSS) for _, r, _ in triggered)
        target_like = any(r == ExitReason.TAKE_PROFIT for _, r, _ in triggered)
        ambiguous = stop_like and target_like
        break

    if chosen_policy is None:
        if not future:
            return ExitResult(
                entry_id=entry.entry_id,
                policy="combined",
                exit_reason=ExitReason.UNKNOWN,
                exit_bar_index=None,
                exit_time=None,
                exit_price=None,
                quantity_filled=0.0,
                gross_pnl=0.0,
                fees=0.0,
                net_pnl=0.0,
                holding_bars=0,
                status="open",
                remaining_quantity=held_qty,
                remaining_value=held_qty * entry.entry_price,
                remaining_entry_costs=entry.entry_price * held_qty * (cfg.fee_rate + cfg.spread_pct) + (cfg.fixed_fee if held_qty > 0 else 0.0),
                residual_unrealized_pnl=0.0,
                notes="no future bars",
            )
        if cfg.exit_fill_ratio <= 0:
            last_close = future[-1].close
            return ExitResult(
                entry_id=entry.entry_id,
                policy="combined",
                exit_reason=ExitReason.UNKNOWN,
                exit_bar_index=None,
                exit_time=None,
                exit_price=None,
                quantity_filled=0.0,
                gross_pnl=0.0,
                fees=0.0,
                net_pnl=0.0,
                holding_bars=len(future),
                status="open",
                remaining_quantity=held_qty,
                remaining_value=held_qty * last_close,
                remaining_entry_costs=entry.entry_price * held_qty * (cfg.fee_rate + cfg.spread_pct) + (cfg.fixed_fee if held_qty > 0 else 0.0),
                residual_unrealized_pnl=held_qty * (last_close - entry.entry_price),
                notes="exit not filled",
            )
        last = future[-1]
        exit_price = _apply_slippage_sell(last.close, cfg)
        fees, remaining_entry_costs = _cost_components(entry, cfg, exit_price, held_qty, exit_qty)
        gross_pnl = (exit_price - entry.entry_price) * exit_qty
        net_pnl = gross_pnl - fees
        remaining = held_qty - exit_qty
        status = "partial_end_of_window" if remaining > 0 else "end_of_window"
        return ExitResult(
            entry_id=entry.entry_id,
            policy="combined",
            exit_reason=ExitReason.END_OF_WINDOW,
            exit_bar_index=len(future) - 1,
            exit_time=last.timestamp,
            exit_price=exit_price,
            quantity_filled=exit_qty,
            gross_pnl=gross_pnl,
            fees=fees,
            net_pnl=net_pnl,
            holding_bars=len(future),
            status=status,
            ambiguous_bar=False,
            remaining_quantity=remaining,
            remaining_value=remaining * exit_price if remaining > 0 else 0.0,
            remaining_entry_costs=remaining_entry_costs,
            residual_unrealized_pnl=remaining * (exit_price - entry.entry_price) if remaining > 0 else 0.0,
            notes="end-of-window liquidation assumption",
        )

    bar = future[chosen_index]
    base_exit = _execution_price(chosen_reason, chosen_level, bar)
    exit_price = _apply_slippage_sell(base_exit, cfg)
    fees, remaining_entry_costs = _cost_components(entry, cfg, exit_price, held_qty, exit_qty)
    gross_pnl = (exit_price - entry.entry_price) * exit_qty
    net_pnl = gross_pnl - fees
    remaining = held_qty - exit_qty
    status = "partial_exit" if remaining > 0 else "policy_exit"
    return ExitResult(
        entry_id=entry.entry_id,
        policy=getattr(chosen_policy, "name", "combined"),
        exit_reason=chosen_reason,
        exit_bar_index=chosen_index,
        exit_time=bar.timestamp,
        exit_price=exit_price,
        quantity_filled=exit_qty,
        gross_pnl=gross_pnl,
        fees=fees,
        net_pnl=net_pnl,
        holding_bars=chosen_index + 1,
        status=status,
        ambiguous_bar=ambiguous,
        remaining_quantity=remaining,
        remaining_value=remaining * exit_price if remaining > 0 else 0.0,
        remaining_entry_costs=remaining_entry_costs,
        residual_unrealized_pnl=remaining * (exit_price - entry.entry_price) if remaining > 0 else 0.0,
        notes="",
    )


def detect_ambiguous_bar(future_bars, stop_level, target_level):
    out = []
    for i, b in enumerate(future_bars):
        if b.low <= stop_level and b.high >= target_level:
            out.append(i)
    return out


def run_policy_comparison(entries, bars_by_entry, policies, cfg):
    results = {p.name: [] for p in policies}
    for entry in entries:
        bars = bars_by_entry.get(entry.entry_id, [])
        for policy in policies:
            results[policy.name].append(simulate_exit(policy, entry, bars, cfg))
    return results


def summarize_results(results, cfg=None):
    full_policy = [r for r in results if r.status == "policy_exit"]
    partial_policy = [r for r in results if r.status == "partial_exit"]
    full_eow = [r for r in results if r.status == "end_of_window"]
    partial_eow = [r for r in results if r.status == "partial_end_of_window"]
    rejected = [r for r in results if r.status == "rejected"]
    open_positions = [r for r in results if r.status == "open"]
    unknown = [r for r in results if r.status == "unknown"]

    completed_pnl = [r.net_pnl for r in full_policy]
    partial_pnl = [r.net_pnl for r in partial_policy]
    eow_pnl = [r.net_pnl for r in full_eow]
    partial_eow_pnl = [r.net_pnl for r in partial_eow]

    wins = [r for r in full_policy if r.net_pnl > 0]
    losses = [r for r in full_policy if r.net_pnl <= 0]
    count = len(full_policy)

    total_fees = sum(r.fees for r in results if r.status != "rejected")

    ordered = sorted(full_policy, key=lambda r: r.exit_time or datetime.min.replace(tzinfo=timezone.utc))
    if any(r.exit_time is None for r in full_policy):
        ordered = sorted(full_policy, key=lambda r: r.holding_bars)

    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    for r in ordered:
        cum += r.net_pnl
        peak = max(peak, cum)
        max_dd = max(max_dd, peak - cum)

    sorted_losses = sorted(completed_pnl)
    tail_n = max(1, int(len(sorted_losses) * 0.05)) if sorted_losses else 0
    tail_loss = (sum(sorted_losses[:tail_n]) / tail_n) if tail_n else 0.0

    avg_hold = (sum(r.holding_bars for r in full_policy) / count) if count else 0.0
    exposure_bars = sum(r.holding_bars for r in full_policy) + sum(r.holding_bars for r in partial_policy)

    win_rate = (len(wins) / count) if count else 0.0
    std_err = math.sqrt(win_rate * (1 - win_rate) / count) if count else 0.0

    warning = None
    if count < 30:
        warning = "sample size below 30; do not treat as evidence of an edge"

    return {
        "scope": "per_trade_non_portfolio",
        "completed_trade_count": count,
        "partial_exit_count": len(partial_policy),
        "full_end_of_window_count": len(full_eow),
        "partial_end_of_window_count": len(partial_eow),
        "end_of_window_count": len(full_eow) + len(partial_eow),
        "rejected_count": len(rejected),
        "open_count": len(open_positions),
        "unknown_count": len(unknown),
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate": win_rate,
        "win_rate_std_error": std_err,
        "net_expectancy": (sum(completed_pnl) / count) if count else 0.0,
        "total_net_pnl_completed": sum(completed_pnl),
        "total_net_pnl_partial_exit": sum(partial_pnl),
        "total_net_pnl_end_of_window": sum(eow_pnl),
        "total_net_pnl_partial_end_of_window": sum(partial_eow_pnl),
        "total_realized_pnl": sum(r.net_pnl for r in results if r.status not in ("open", "rejected", "unknown")),        "average_win": (sum(r.net_pnl for r in wins) / len(wins)) if wins else 0.0,
        "average_loss": (sum(r.net_pnl for r in losses) / len(losses)) if losses else 0.0,
        "largest_loss": min(completed_pnl) if completed_pnl else 0.0,
        "tail_loss_avg": tail_loss,
        "max_drawdown_per_trade_sequence": max_dd,
        "drawdown_scope": "per_trade_sequence_not_portfolio",
        "total_fees": total_fees,
        "average_holding_bars": avg_hold,
        "exposure_bars": exposure_bars,
        "ambiguous_bars": sum(1 for r in full_policy + partial_policy if r.ambiguous_bar),
        "residual_quantity": sum(r.remaining_quantity for r in results),
        "residual_mark_to_market_value": sum(r.remaining_value or 0.0 for r in results),
        "residual_unrealized_pnl": sum(r.residual_unrealized_pnl for r in results),
        "total_remaining_entry_costs": sum(r.remaining_entry_costs for r in results),
        "fill_ratio_assumed": {
            "entry": cfg.entry_fill_ratio if cfg else None,
            "exit": cfg.exit_fill_ratio if cfg else None,
        },
        "sample_size_warning": warning,
    }


def chronological_split(results, entry_times, holdout_start, exit_times=None, label_end_times=None, embargo=None):
    """Split by entry time, purging trades whose holding period crosses boundary.

    Actual ``ExitResult.exit_time`` is preferred. Caller-supplied ``exit_times``
    are used next. Open/unknown records without a reliable end time are excluded
    from development unless ``label_end_times`` supplies a conservative end.
    """
    if embargo is None:
        embargo = timedelta(0)
    if not isinstance(embargo, timedelta) or embargo.total_seconds() < 0:
        raise ValueError("embargo must be a non-negative timedelta")
    _require_tz(holdout_start, "holdout_start")
    if exit_times is None:
        exit_times = {}
    if label_end_times is None:
        label_end_times = {}

    dev = []
    holdout = []
    for r in results:
        entry_time = entry_times[r.entry_id]
        _require_tz(entry_time, "entry_time")
        if r.exit_time is not None:
            end_time = r.exit_time
        elif r.entry_id in exit_times:
            end_time = exit_times[r.entry_id]
        elif r.entry_id in label_end_times:
            end_time = label_end_times[r.entry_id]
        else:
            end_time = None
        if end_time is not None:
            _require_tz(end_time, "exit_time")
            if end_time < entry_time:
                raise ValueError("exit_time must not be earlier than entry_time")

        if entry_time >= holdout_start:
            holdout.append(r)
        elif end_time is None:
            # Conservative: unknown horizon cannot be safely used for development.
            continue
        elif end_time >= holdout_start:
            # Purge overlapping holding period.
            continue
        elif entry_time >= holdout_start - embargo:
            # Embargo.
            continue
        else:
            dev.append(r)
    return dev, holdout


