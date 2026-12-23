"""Privacy-safe, decision-time market data logging primitives.

The goal is to capture exactly what a strategy could see at decision time,
without storing secrets, email, account ids, or unnecessary personal data.

Design rules:
- Market observations, order intents, order states, and actual fills are
  separate records.
- Submitted / partial / filled / rejected / cancelled / unknown are distinct.
- Candle records are immutable and deduplicated by content hash.
- A decision snapshot references a candle by stable hash instead of copying
  candle values when deduplication is desired; copying exact values is also
  allowed for auditability.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class DataState(str, Enum):
    OK = "ok"
    MISSING = "missing"
    STALE = "stale"
    MALFORMED = "malformed"
    REORDERED = "reordered"
    DUPLICATE_TIMESTAMPS = "duplicate_timestamps"
    FAILED = "failed"
    INCOMPLETE_HISTORY = "incomplete_history"


class OrderStatus(str, Enum):
    SUBMITTED = "submitted"
    PARTIAL = "partial"
    FILLED = "filled"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class SignalAction(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


RESEARCH_ONLY = True


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _canonical_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def stable_hash(payload: Dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Candle:
    """Immutable, deduplicated record of one OHLCV bar as received."""

    symbol: str
    interval: str
    open_time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    turnover: Optional[float]
    receive_time: datetime
    source: str
    complete: bool
    content_hash: str = field(init=False)

    def __post_init__(self) -> None:
        # frozen dataclass: use object.__setattr__
        payload = {
            "symbol": self.symbol,
            "interval": self.interval,
            "open_time": iso(self.open_time),
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
            "turnover": self.turnover,
            "complete": self.complete,
        }
        object.__setattr__(self, "content_hash", stable_hash(payload))

    def is_malformed(self) -> bool:
        try:
            if self.high < self.low:
                return True
            if self.high < max(self.open, self.close):
                return True
            if self.low > min(self.open, self.close):
                return True
            if self.volume < 0:
                return True
            if self.open_time.tzinfo is None:
                return True
        except (TypeError, ValueError):
            return True
        return False

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["open_time"] = iso(self.open_time)
        d["receive_time"] = iso(self.receive_time)
        return d


@dataclass
class CandleRef:
    """Stable reference to an immutable candle record."""

    symbol: str
    interval: str
    open_time: datetime
    content_hash: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "interval": self.interval,
            "open_time": iso(self.open_time),
            "content_hash": self.content_hash,
        }


@dataclass(frozen=True)
class CandleWindowManifest:
    """Immutable reference to the complete candle window used by a decision.

    A decision must reference the whole window, not a single candle, unless
    that single reference is itself a manifest of the whole window.
    """

    symbol: str
    interval: str
    start_open_time: datetime
    end_open_time: datetime
    candle_hashes: tuple
    open_times: tuple
    latest_candle_complete: bool
    manifest_hash: str = field(init=False)

    def __post_init__(self) -> None:
        if len(self.candle_hashes) != len(self.open_times):
            raise ValueError("candle_hashes and open_times must have equal length")
        if len(self.candle_hashes) == 0:
            raise ValueError("candle window must not be empty")
        payload = {
            "symbol": self.symbol,
            "interval": self.interval,
            "start_open_time": iso(self.start_open_time),
            "end_open_time": iso(self.end_open_time),
            "candle_hashes": list(self.candle_hashes),
            "open_times": [iso(t) for t in self.open_times],
            "latest_candle_complete": self.latest_candle_complete,
        }
        object.__setattr__(self, "manifest_hash", stable_hash(payload))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "interval": self.interval,
            "start_open_time": iso(self.start_open_time),
            "end_open_time": iso(self.end_open_time),
            "candle_hashes": list(self.candle_hashes),
            "open_times": [iso(t) for t in self.open_times],
            "latest_candle_complete": self.latest_candle_complete,
            "manifest_hash": self.manifest_hash,
            "count": len(self.candle_hashes),
        }


def compute_candle_content_hash(candle: "Candle") -> str:
    """Independently recompute a candle's canonical content hash."""
    payload = {
        "symbol": candle.symbol,
        "interval": candle.interval,
        "open_time": iso(candle.open_time),
        "open": candle.open,
        "high": candle.high,
        "low": candle.low,
        "close": candle.close,
        "volume": candle.volume,
        "turnover": candle.turnover,
        "complete": candle.complete,
    }
    return stable_hash(payload)


def reconstruct_window(manifest: CandleWindowManifest, candle_store: Dict[str, "Candle"]) -> List["Candle"]:
    """Reconstruct and verify exact candle inputs from an immutable store."""
    if not isinstance(manifest, CandleWindowManifest):
        raise ValueError("manifest must be a CandleWindowManifest")

    # Recompute manifest hash.
    payload = {
        "symbol": manifest.symbol,
        "interval": manifest.interval,
        "start_open_time": iso(manifest.start_open_time),
        "end_open_time": iso(manifest.end_open_time),
        "candle_hashes": list(manifest.candle_hashes),
        "open_times": [iso(t) for t in manifest.open_times],
        "latest_candle_complete": manifest.latest_candle_complete,
    }
    recomputed = stable_hash(payload)
    if recomputed != manifest.manifest_hash:
        raise ValueError("manifest hash mismatch")

    out: List[Candle] = []
    previous_time = None
    for idx, h in enumerate(manifest.candle_hashes):
        if h not in candle_store:
            raise KeyError(f"missing candle for hash {h}")
        candle = candle_store[h]
        if candle.content_hash != h:
            raise ValueError("stored candle hash does not match manifest hash")
        if compute_candle_content_hash(candle) != h:
            raise ValueError("stored candle contents do not match manifest hash")
        if candle.symbol != manifest.symbol:
            raise ValueError("stored candle symbol does not match manifest")
        if candle.interval != manifest.interval:
            raise ValueError("stored candle interval does not match manifest")
        if candle.open_time != manifest.open_times[idx]:
            raise ValueError("stored candle timestamp does not match manifest")
        if previous_time is not None and candle.open_time <= previous_time:
            raise ValueError("stored candles are not strictly ordered")
        previous_time = candle.open_time
        out.append(candle)

    if not out:
        raise ValueError("empty candle window")
    if out[-1].complete != manifest.latest_candle_complete:
        raise ValueError("manifest latest_candle_complete does not match final candle")
    if out[0].open_time != manifest.start_open_time:
        raise ValueError("manifest start time does not match first candle")
    if out[-1].open_time != manifest.end_open_time:
        raise ValueError("manifest end time does not match last candle")
    if len(out) != len(manifest.candle_hashes):
        raise ValueError("reconstructed candle count mismatch")
    return out


@dataclass
class DataQuality:
    """Explicit data-state details for one decision."""

    state: DataState
    latest_candle_complete: bool
    candle_count: int
    missing_count: int = 0
    gap_count: int = 0
    stale: bool = False
    malformed: bool = False
    reordered: bool = False
    duplicate_timestamps: bool = False
    failed: bool = False
    age_seconds: Optional[float] = None
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state.value,
            "latest_candle_complete": self.latest_candle_complete,
            "candle_count": self.candle_count,
            "missing_count": self.missing_count,
            "gap_count": self.gap_count,
            "stale": self.stale,
            "malformed": self.malformed,
            "reordered": self.reordered,
            "duplicate_timestamps": self.duplicate_timestamps,
            "failed": self.failed,
            "age_seconds": self.age_seconds,
            "notes": self.notes,
        }


def classify_data_quality(
    candles: Optional[List[Candle]],
    *,
    now: Optional[datetime] = None,
    interval_seconds: int,
    stale_after_seconds: Optional[int] = None,
    expected_min_candles: int = 1,
) -> DataQuality:
    """Classify candle data without fetching anything new.

    ``candles`` must be in the order the strategy actually received them.
    The function does not reorder or repair data.
    """

    now = now or utc_now()
    if stale_after_seconds is None:
        stale_after_seconds = interval_seconds * 3

    if candles is None:
        return DataQuality(
            state=DataState.FAILED,
            latest_candle_complete=False,
            candle_count=0,
            failed=True,
            notes="fetch returned no data or raised",
        )

    if len(candles) == 0:
        return DataQuality(
            state=DataState.MISSING,
            latest_candle_complete=False,
            candle_count=0,
            missing_count=expected_min_candles,
            notes="empty candle list",
        )

    malformed = any(c.is_malformed() for c in candles)
    # Reordering check: timestamps must be strictly/weakly increasing as received.
    reordered = any(
        candles[i].open_time > candles[i + 1].open_time
        for i in range(len(candles) - 1)
    )
    duplicate_timestamps = len({c.open_time for c in candles}) != len(candles)
    # Gap check: consecutive opens should be one interval apart (allow last forming).
    gap_count = 0
    for i in range(len(candles) - 1):
        delta = (candles[i + 1].open_time - candles[i].open_time).total_seconds()
        if delta <= 0:
            continue
        if abs(delta - interval_seconds) > max(1, interval_seconds * 0.1):
            gap_count += 1

    latest = candles[-1]
    age = (now - latest.open_time).total_seconds() if latest.open_time <= now else 0.0
    stale = age > stale_after_seconds
    complete = bool(latest.complete)

    missing_count = 0
    if len(candles) < expected_min_candles:
        missing_count = expected_min_candles - len(candles)

    if malformed:
        state = DataState.MALFORMED
    elif duplicate_timestamps:
        state = DataState.DUPLICATE_TIMESTAMPS
    elif reordered:
        state = DataState.REORDERED
    elif gap_count > 0:
        state = DataState.MISSING
    elif missing_count > 0:
        state = DataState.INCOMPLETE_HISTORY
    elif stale:
        state = DataState.STALE
    else:
        state = DataState.OK

    return DataQuality(
        state=state,
        latest_candle_complete=complete,
        candle_count=len(candles),
        missing_count=missing_count,
        gap_count=gap_count,
        stale=stale,
        malformed=malformed,
        reordered=reordered,
        duplicate_timestamps=duplicate_timestamps,
        failed=False,
        age_seconds=age,
        notes="",
    )


@dataclass
class DecisionSnapshot:
    """One strategy decision and the exact data available to it."""

    decision_id: str
    decision_time: datetime
    data_receive_time: datetime
    candle_open_time: Optional[datetime]
    symbol: str
    interval: str
    strategy: str
    strategy_version: str
    params_fingerprint: str
    action: SignalAction
    reason: str
    candle_window: Optional[CandleWindowManifest]
    data_quality: DataQuality
    bot_ref: Optional[str] = None  # opaque, non-PII hash only
    last_price: Optional[float] = None
    provenance: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "decision_time": iso(self.decision_time),
            "data_receive_time": iso(self.data_receive_time),
            "candle_open_time": iso(self.candle_open_time),
            "symbol": self.symbol,
            "interval": self.interval,
            "strategy": self.strategy,
            "strategy_version": self.strategy_version,
            "params_fingerprint": self.params_fingerprint,
            "action": self.action.value,
            "reason": self.reason,
            "candle_window": self.candle_window.to_dict() if self.candle_window else None,
            "data_quality": self.data_quality.to_dict(),
            "bot_ref": self.bot_ref,
            "last_price": self.last_price,
            "provenance": self.provenance,
            "extra": self.extra,
        }

    @staticmethod
    def new_id() -> str:
        return str(uuid.uuid4())


@dataclass
class OrderIntent:
    """Intent to trade produced by a decision. Separate from market data."""

    intent_id: str
    decision_id: str
    symbol: str
    side: str
    order_type: str
    requested_quantity: Optional[float] = None
    requested_funds: Optional[float] = None
    reference_price: Optional[float] = None
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent_id": self.intent_id,
            "decision_id": self.decision_id,
            "symbol": self.symbol,
            "side": self.side,
            "order_type": self.order_type,
            "requested_quantity": self.requested_quantity,
            "requested_funds": self.requested_funds,
            "reference_price": self.reference_price,
            "created_at": iso(self.created_at),
        }


@dataclass
class OrderState:
    """Mutable order state. Status is one of the distinct outcomes.

    RESEARCH-ONLY: this model stores labels and values but does not implement
    transition validation, duplicate-fill handling, or exchange reconciliation.
    """

    order_id: str
    intent_id: str
    status: OrderStatus
    submitted_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    filled_quantity: float = 0.0
    avg_fill_price: Optional[float] = None
    fee_paid: float = 0.0
    reject_reason: Optional[str] = None
    unknown_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "order_id": self.order_id,
            "intent_id": self.intent_id,
            "status": self.status.value,
            "submitted_at": iso(self.submitted_at),
            "updated_at": iso(self.updated_at),
            "filled_quantity": self.filled_quantity,
            "avg_fill_price": self.avg_fill_price,
            "fee_paid": self.fee_paid,
            "reject_reason": self.reject_reason,
            "unknown_reason": self.unknown_reason,
        }


@dataclass
class Fill:
    """Actual fill record. Separate from order state and market data."""

    fill_id: str
    order_id: str
    quantity: float
    price: float
    fee: float
    timestamp: datetime
    source: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fill_id": self.fill_id,
            "order_id": self.order_id,
            "quantity": self.quantity,
            "price": self.price,
            "fee": self.fee,
            "timestamp": iso(self.timestamp),
            "source": self.source,
        }
