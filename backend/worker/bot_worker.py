import asyncio
import logging
from decimal import Decimal
import time
import sys
from pathlib import Path
from motor.motor_asyncio import AsyncIOMotorClient
import os
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

# Ensure project root is importable ahead of any site-packages/other paths.
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from models import BotStatus, StrategyType, ScannerType
from services.kucoin_service import KuCoinService
from services.orchestrator import AdaptiveOrchestrator
from scanners.scanner_utils import (
    range_bound_low_trend_decision,
    volatility_contraction_decision,
)
from strategies.rsi_scalping import RSIScalpingStrategy
from strategies.grid_trading import GridTradingStrategy
from strategies.bollinger_bands import BollingerBandsStrategy
from strategies.ma_crossover import MACrossoverStrategy
from strategies.breakout_momentum import BreakoutMomentumStrategy
from strategies.new_listing_momentum import NewListingMomentumStrategy
from strategies.listing_event_breakout import ListingEventBreakoutStrategy
from encryption import decrypt_data
from services.push_service import send_expo_push

logger = logging.getLogger(__name__)


DEFAULT_TAKER_FEE_RATE = float(os.environ.get("KUCOIN_TAKER_FEE", "0.001"))

# Plan capability mapping for the Adaptive Orchestrator.
# NOTE: This is a runtime mirror of backend enforcement; keep aligned with routes/bots.py.
ORCHESTRATOR_PLAN_CAPS = {
    "starter": {
        "allowed_strategies": [StrategyType.RSI_SCALPING],
        "allowed_scanners": [ScannerType.RANGE_BOUND_LOW_TREND],
    },
    "entry": {
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.MA_CROSSOVER],
        "allowed_scanners": [ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS],
    },
    "performance_only": {
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.MA_CROSSOVER, StrategyType.BREAKOUT_MOMENTUM],
        "allowed_scanners": [ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS, ScannerType.BREAKOUT_WATCH],
    },
    "standard": {
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.MA_CROSSOVER, StrategyType.BREAKOUT_MOMENTUM, StrategyType.GRID_TRADING, StrategyType.BOLLINGER_BANDS],
        "allowed_scanners": [ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS, ScannerType.BREAKOUT_WATCH, ScannerType.VOLATILITY_CONTRACTION],
    },
    "professional": {
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.MA_CROSSOVER, StrategyType.BREAKOUT_MOMENTUM, StrategyType.GRID_TRADING, StrategyType.BOLLINGER_BANDS],
        "allowed_scanners": [ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS, ScannerType.BREAKOUT_WATCH, ScannerType.VOLATILITY_CONTRACTION],
    },
    "elite": {
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.MA_CROSSOVER, StrategyType.BREAKOUT_MOMENTUM, StrategyType.GRID_TRADING, StrategyType.BOLLINGER_BANDS],
        "allowed_scanners": [ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS, ScannerType.BREAKOUT_WATCH, ScannerType.VOLATILITY_CONTRACTION],
    },
}

def _get_orchestrator_caps(user: Dict[str, Any]) -> Dict[str, Any]:
    plan = (user.get("subscription_plan") or "starter")
    # normalize legacy/alt values
    if plan == "free":
        plan = "starter"
    if plan == "performance":
        plan = "performance_only"
    return ORCHESTRATOR_PLAN_CAPS.get(plan, ORCHESTRATOR_PLAN_CAPS["starter"])
DEFAULT_MAKER_FEE_RATE = float(os.environ.get("KUCOIN_MAKER_FEE", "0.0008"))


def _symbol_parts(symbol: str) -> tuple[str, str]:
    try:
        base, quote = symbol.split("-")
        return base.strip(), quote.strip()
    except Exception:
        return "", ""


def _fee_to_quote_equiv(fee: float, fee_currency: str, avg_price: float, base: str, quote: str) -> float:
    """Convert a fee amount into quote currency units (best-effort).

    KuCoin may charge fees in either base or quote depending on market and settings.
    We normalize into quote for consistent net PnL accounting.
    """
    try:
        f = float(fee)
    except Exception:
        return 0.0

    fc = (fee_currency or "").strip().upper()
    if not fc:
        return 0.0
    if fc == (quote or "").upper():
        return f
    if fc == (base or "").upper():
        return f * float(avg_price)
    # Unknown fee currency: best-effort assume base
    return f * float(avg_price)


async def _wait_order_execution_summary(
    kucoin: "KuCoinService",
    order_id: str,
    symbol: str,
    timeout_s: float = 12.0,
    poll_s: float = 0.6,
) -> tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Poll KuCoin for order completion and compute avg price + fees.

    Returns a dict:
      {
        "deal_size": float,
        "deal_funds": float,
        "avg_price": float,
        "fee": float,
        "fee_currency": str,
        "fee_quote_equiv": float,
        "is_active": bool,
      }
    """
    base, quote = _symbol_parts(symbol)
    start = time.time()
    last_err: Optional[Dict[str, Any]] = None

    while (time.time() - start) < timeout_s:
        details, err = await kucoin.get_order_details(order_id)
        if err:
            last_err = err
            await asyncio.sleep(poll_s)
            continue
        if not details:
            await asyncio.sleep(poll_s)
            continue

        try:
            deal_size = float(details.get("dealSize") or 0.0)
            deal_funds = float(details.get("dealFunds") or 0.0)
            fee = float(details.get("fee") or 0.0)
            fee_currency = details.get("feeCurrency") or ""
            is_active = bool(details.get("isActive"))
        except Exception:
            deal_size, deal_funds, fee, fee_currency, is_active = 0.0, 0.0, 0.0, "", True

        avg_price = (deal_funds / deal_size) if deal_size > 0 else 0.0
        fee_quote_equiv = _fee_to_quote_equiv(fee, fee_currency, avg_price or 0.0, base, quote)

        # Some KuCoin market orders may finish quickly; for limit orders, we may be waiting.
        if deal_size > 0 and (not is_active):
            return {
                "deal_size": deal_size,
                "deal_funds": deal_funds,
                "avg_price": avg_price,
                "fee": fee,
                "fee_currency": fee_currency,
                "fee_quote_equiv": fee_quote_equiv,
                "is_active": is_active,
                "raw": details,
            }, None

        # If it's still active, caller may be placing a resting LIMIT order.
        if is_active:
            return {
                "deal_size": deal_size,
                "deal_funds": deal_funds,
                "avg_price": avg_price,
                "fee": fee,
                "fee_currency": fee_currency,
                "fee_quote_equiv": fee_quote_equiv,
                "is_active": is_active,
                "raw": details,
            }, None

        await asyncio.sleep(poll_s)

    return None, last_err or {"error": "Timed out waiting for order details"}

mongo_url = os.environ['MONGO_URI']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Rate limit for HOLD/decision logs so user sees activity but you don’t spam MongoDB
HOLD_LOG_EVERY_SECONDS = 300  # 5 minutes

# Runtime status updates (NOT persisted as logs). The UI can display these as
# "live" bot activity without bloating the trade_logs collection.
STATUS_UPDATE_EVERY_SECONDS = 15  # throttles bot document writes when poll_seconds is small


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def set_runtime_status(
    bot: Dict[str, Any],
    *,
    message: str,
    stage: str = "status",
    bot_pair: Optional[str] = None,
) -> None:
    """Persist a *single* runtime status message on the bot document.

    This is intentionally *not* written to trade_logs. It allows the UI to show
    high-frequency diagnostics (scanning, waiting, indicators, grid state, etc.)
    without creating log spam or MongoDB write amplification.
    """

    now = datetime.now(timezone.utc)
    bot_filter = {"_id": bot.get("_id")} if bot.get("_id") is not None else {
        "user_email": bot.get("user_email"),
        "strategy": bot.get("strategy"),
        "scanner": bot.get("scanner"),
    }

    # Throttle writes if the worker loop frequency is low.
    last_iso = bot.get("last_status_at")
    if last_iso:
        try:
            last_dt = datetime.fromisoformat(str(last_iso).replace("Z", "+00:00"))
            if (now - last_dt).total_seconds() < STATUS_UPDATE_EVERY_SECONDS:
                return
        except Exception:
            pass

    payload: Dict[str, Any] = {
        "runtime_status": {
            "message": (message or "").strip(),
            "stage": stage,
            "bot_pair": bot_pair,
            "timestamp": now.isoformat(),
        },
        "last_status_at": now.isoformat(),
    }

    try:
        await db.bots.update_one(bot_filter, {"$set": payload})
        # Update in-memory bot dict to reduce needless writes in the same cycle.
        bot["runtime_status"] = payload["runtime_status"]
        bot["last_status_at"] = payload["last_status_at"]
    except Exception:
        return


async def trim_trade_logs(*, user_email: str, strategy: str, scanner: Optional[str], keep: int = 100) -> None:
    """Delete older trade log entries beyond `keep` for the given bot identity.

    Uses an aggregation to collect ids to delete (fast when the compound index exists).
    """
    if not keep or keep < 1:
        return
    if not scanner:
        # We key logs by scanner; if it's missing, skip trimming to avoid accidental deletes.
        return

    match = {
        "bot_user_email": user_email,
        "bot_strategy": strategy,
        "bot_scanner": scanner,
    }

    # Only perform the heavier aggregation if we are likely to exceed the cap.
    try:
        cnt = await db.trade_logs.count_documents(match)
        if cnt <= keep:
            return
    except Exception:
        # If count fails, do not block logging.
        return

    cursor = db.trade_logs.aggregate(
        [
            {"$match": match},
            {"$sort": {"created_at": -1}},
            {"$skip": int(keep)},
            {"$project": {"_id": 1}},
        ],
        allowDiskUse=False,
    )

    ids = []
    try:
        async for doc in cursor:
            ids.append(doc.get("_id"))
    except Exception:
        return

    if ids:
        try:
            await db.trade_logs.delete_many({"_id": {"$in": ids}})
        except Exception:
            return


async def insert_log(
    *,
    bot_id: Optional[str] = None,
    user_email: str,
    strategy: str,
    scanner: Optional[str],
    bot_pair: Optional[str],
    action: str,
    side: str = "none",
    price: float = 0.0,
    quantity: float = 0.0,
    message: str = "",
    pnl: Optional[float] = None,
    order_id: Optional[str] = None,
):
    now = datetime.now(timezone.utc)
    doc: Dict[str, Any] = {
        "bot_id": bot_id,
        "bot_user_email": user_email,
        "bot_strategy": strategy,
        "bot_scanner": scanner,
        "bot_pair": bot_pair,
        "created_at": now,
        "timestamp": now.isoformat(),
        "action": action,
        "side": side,
        "price": float(price or 0.0),
        "quantity": float(quantity or 0.0),
        "message": message or "",
    }
    if pnl is not None:
        doc["pnl"] = float(pnl)
    if order_id:
        doc["order_id"] = order_id

    await db.trade_logs.insert_one(doc)

    # Push notifications (best-effort): BUY/SELL + error / rejected / insufficient funds.
    # The native app registers Expo push tokens + notification prefs via /api/notifications/register.
    # If the user is within quiet hours, notifications are queued and delivered afterwards.
    try:
        from services.notification_policy import is_within_quiet_hours, is_event_enabled  # local import to avoid cycles
        from services.notification_queue import enqueue_notification

        normalized_action = str(action or "").lower()
        normalized_side = str(side or "").lower()
        msg_lc = str(message or "").lower()

        is_trade = normalized_action in ("buy", "sell") or normalized_side in ("buy", "sell")
        is_error = normalized_action in ("error", "rejected", "fail", "failed", "blocked") or (
            "insufficient" in msg_lc
            or "not enough" in msg_lc
            or "insufficient funds" in msg_lc
            or "order rejected" in msg_lc
            or "rejected" in msg_lc
            or ("balance" in msg_lc and "insufficient" in msg_lc)
            or "overdue" in msg_lc
            or "invoice" in msg_lc
        )

        if is_trade or is_error:
            u = await db.users.find_one(
                {"email": user_email},
                {"_id": 0, "expo_push_tokens": 1, "notification_prefs": 1},
            )
            tokens = (u or {}).get("expo_push_tokens") or []
            if isinstance(tokens, str):
                tokens = [tokens]
            prefs = (u or {}).get("notification_prefs") or {}

            event_type = "trade" if is_trade else "error"
            if not is_event_enabled(prefs, event_type):
                # do not send / queue
                raise RuntimeError("event disabled")

            pair_txt = f" {bot_pair}" if bot_pair else ""
            if is_trade:
                verb = normalized_action.upper() if normalized_action in ("buy", "sell") else "TRADE"
                title = f"{verb} executed"
                body = f"{strategy}{pair_txt}: {verb} executed".strip()
                ntype = "trade"
            else:
                if "insufficient" in msg_lc or "not enough" in msg_lc:
                    title = "Insufficient funds"
                elif "rejected" in msg_lc:
                    title = "Order rejected"
                elif "invoice" in msg_lc or "overdue" in msg_lc:
                    title = "Commission overdue"
                else:
                    title = "Bot alert"
                body = f"{strategy}{pair_txt}: {message}".strip()
                ntype = "error"

            data_payload = {
                "type": ntype,
                "bot_id": bot_id,
                "strategy": strategy,
                "scanner": scanner,
                "pair": bot_pair,
                "action": normalized_action,
                "side": normalized_side,
                "url": f"crybo://bot/{bot_id}" if bot_id else None,
            }

            now = datetime.now(timezone.utc)
            if is_within_quiet_hours(prefs, now):
                await enqueue_notification(
                    db,
                    user_email=user_email,
                    event_type=event_type,
                    title=title,
                    body=body,
                    data=data_payload,
                    prefs=prefs,
                    now_utc=now,
                )
            else:
                if tokens:
                    await send_expo_push(expo_tokens=tokens, title=title, body=body, data=data_payload)
    except Exception:
        # Never let push failures break trading.
        pass

    # Keep the collection bounded per bot to prevent unbounded growth.
    # We retain the newest N logs per (user,strategy,scanner).
    try:
        await trim_trade_logs(
            user_email=user_email,
            strategy=strategy,
            scanner=scanner,
            keep=100,
        )
    except Exception:
        pass


SCAN_LOG_EVERY_SECONDS = 60  # set to 300 (5m) once you’re confident

async def resolve_trading_pair(
    bot: Dict[str, Any],
    kucoin: KuCoinService,
    strategy_obj: Any,
    scanner_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resolve the symbol to trade for this cycle when the bot has NO open position.

    For dynamic scanners (Top-10 Volume, Top-10 Movers, New Listings, Breakout Watchlist):
      - Evaluate the candidate universe in a rotating order
      - Pick the first symbol that generates a BUY signal for the bot's active strategy
      - If no BUY signal exists, rotate the "considered" symbol so we don't stick to #1

    Returns:
      {
        "symbol": Optional[str],
        "candles": Optional[List[List]],
        "price": Optional[float],
        "pre_signal": Optional[Dict[str, Any]],
        "universe": List[str]
      }
    """
    # The Adaptive Orchestrator can route a single bot-cycle using an effective
    # scanner without mutating the persisted bot.scanner (which remains "auto").
    scanner = scanner_override or bot.get("scanner")
    current_pair = bot.get("trading_pair")

    bot_id = str(bot.get("_id")) if bot.get("_id") is not None else None

    # Candidate universe
    symbols: List[str] = []
    # Optional predicate (candles -> bool) used for condition-based scanners.
    scanner_filter = None

    if scanner == ScannerType.TOP_VOLUME.value:
        symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=10) or []
    elif scanner == ScannerType.TOP_MOVERS.value:
        symbols = await kucoin.get_top_movers_symbols(quote_currency="USDT", limit=10, mode="abs_percent") or []
    elif scanner == ScannerType.NEW_LISTINGS.value:
        symbols = await kucoin.get_new_listings_symbols(quote_currency="USDT", limit=10) or []
    elif scanner == ScannerType.EVENT_DETECTION.value:
        # Event Detection is a locked scanner used only by event-driven strategies.
        # KuCoin does not expose a single "event feed" endpoint, so we approximate
        # detection with newly listed symbols/pairs and an optional user-provided
        # event watchlist.
        params = bot.get("params", {}) or {}
        limit = int(params.get("event_limit", 10))

        watchlist = params.get("event_watchlist") or []
        if not isinstance(watchlist, list):
            watchlist = []

        detected = await kucoin.get_new_listings_symbols(quote_currency="USDT", limit=limit) or []

        # De-duplicate while preserving order.
        seen = set()
        symbols = []
        for s in list(watchlist) + list(detected):
            if isinstance(s, str) and s and s not in seen:
                seen.add(s)
                symbols.append(s)
    elif scanner == ScannerType.BREAKOUT_WATCH.value:
        # If the UI doesn't provide a watchlist yet, fall back to a sensible default.
        # Users can still override by setting params.watchlist as a list of symbols.
        watchlist = []
        try:
            watchlist = bot.get("params", {}).get("watchlist") or []
        except Exception:
            watchlist = []
        if not isinstance(watchlist, list) or not watchlist:
            watchlist = [
                "BTC-USDT", "ETH-USDT", "SOL-USDT", "BNB-USDT", "XRP-USDT",
                "DOGE-USDT", "ADA-USDT", "AVAX-USDT", "LINK-USDT", "TRX-USDT",
            ]
        # De-duplicate while preserving order
        seen = set()
        symbols = []
        for s in watchlist:
            if isinstance(s, str) and s and s not in seen:
                seen.add(s)
                symbols.append(s)

    elif scanner == ScannerType.RANGE_BOUND_LOW_TREND.value:
        # Liquidity first: start from a larger Top-Volume universe and filter
        # for range-bound / weak-trend conditions.
        symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=30) or []

        params = bot.get("params", {}) or {}
        adx_period = int(params.get("scanner_adx_period", 14))
        adx_threshold = float(params.get("scanner_adx_threshold", 20.0))
        ema_period = int(params.get("scanner_ema_period", 50))
        ema_lookback = int(params.get("scanner_ema_slope_lookback", 5))
        ema_slope_thr = float(params.get("scanner_ema_slope_threshold_percent", 0.20))

        def _filter(candles: List[List]) -> bool:
            decision = range_bound_low_trend_decision(
                candles,
                adx_period=adx_period,
                adx_threshold=adx_threshold,
                ema_period=ema_period,
                ema_slope_lookback=ema_lookback,
                ema_slope_threshold_percent=ema_slope_thr,
            )
            return bool(decision.passed)

        scanner_filter = _filter

    elif scanner == ScannerType.VOLATILITY_CONTRACTION.value:
        # Liquidity first: start from Top-Volume and filter for volatility squeeze.
        symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=30) or []

        params = bot.get("params", {}) or {}
        atr_period = int(params.get("scanner_atr_period", 14))
        atr_lookback = int(params.get("scanner_atr_lookback", 50))
        atr_ratio = float(params.get("scanner_atr_compression_ratio", 0.70))
        bb_period = int(params.get("scanner_bb_period", 20))
        bb_std = float(params.get("scanner_bb_std_dev", 2.0))
        bb_bw = float(params.get("scanner_bb_squeeze_bandwidth_percent", 2.0))

        def _filter(candles: List[List]) -> bool:
            decision = volatility_contraction_decision(
                candles,
                atr_period=atr_period,
                atr_lookback=atr_lookback,
                atr_compression_ratio=atr_ratio,
                bb_period=bb_period,
                bb_std_dev=bb_std,
                bb_squeeze_bandwidth_percent=bb_bw,
            )
            return bool(decision.passed)

        scanner_filter = _filter

    elif scanner == ScannerType.RANGE_BOUND_LOW_TREND.value:
        # Start from a liquid universe and filter down to low-trend/range-bound candidates.
        # We keep the UI cognitive load low by offering sensible defaults, while still
        # allowing power users to override via bot.params.
        symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=30) or []

        params = bot.get("params", {}) or {}
        adx_period = int(params.get("adx_period", 14))
        adx_threshold = float(params.get("adx_threshold", 20.0))
        ema_period = int(params.get("ema_period", 50))
        ema_slope_lookback = int(params.get("ema_slope_lookback", 5))
        ema_slope_threshold_percent = float(params.get("ema_slope_threshold_percent", 0.20))

        def _filter(candles: List[List]) -> bool:
            d = range_bound_low_trend_decision(
                candles,
                adx_period=adx_period,
                adx_threshold=adx_threshold,
                ema_period=ema_period,
                ema_slope_lookback=ema_slope_lookback,
                ema_slope_threshold_percent=ema_slope_threshold_percent,
            )
            return bool(d.passed)

        scanner_filter = _filter

    elif scanner == ScannerType.VOLATILITY_CONTRACTION.value:
        symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=30) or []

        params = bot.get("params", {}) or {}
        atr_period = int(params.get("atr_period", 14))
        atr_lookback = int(params.get("atr_lookback", 50))
        atr_compression_ratio = float(params.get("atr_compression_ratio", 0.70))

        bb_period = int(params.get("bb_period", 20))
        bb_std_dev = float(params.get("bb_std_dev", 2.0))
        bb_squeeze_bandwidth_percent = float(params.get("bb_squeeze_bandwidth_percent", 2.0))

        def _filter(candles: List[List]) -> bool:
            d = volatility_contraction_decision(
                candles,
                atr_period=atr_period,
                atr_lookback=atr_lookback,
                atr_compression_ratio=atr_compression_ratio,
                bb_period=bb_period,
                bb_std_dev=bb_std_dev,
                bb_squeeze_bandwidth_percent=bb_squeeze_bandwidth_percent,
            )
            return bool(d.passed)

        scanner_filter = _filter

    elif scanner == ScannerType.RANGE_BOUND_LOW_TREND.value:
        # High-value but still simple: start from liquid markets, then filter by low-trend conditions.
        # We keep the raw universe a bit larger so the filter has room.
        symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=30) or []

        def scanner_filter(candles: List[List]) -> bool:
            p = bot.get("params", {}) or {}
            d = range_bound_low_trend_decision(
                candles,
                adx_period=int(p.get("adx_period", 14)),
                adx_threshold=float(p.get("adx_threshold", 20.0)),
                ema_period=int(p.get("ema_period", 50)),
                ema_slope_lookback=int(p.get("ema_slope_lookback", 5)),
                ema_slope_threshold_percent=float(p.get("ema_slope_threshold_percent", 0.20)),
            )
            return bool(d.passed)

    elif scanner == ScannerType.VOLATILITY_CONTRACTION.value:
        symbols = await kucoin.get_top_volume_symbols(base_currency="USDT", limit=30) or []

        def scanner_filter(candles: List[List]) -> bool:
            p = bot.get("params", {}) or {}
            d = volatility_contraction_decision(
                candles,
                atr_period=int(p.get("atr_period", 14)),
                atr_lookback=int(p.get("atr_lookback", 50)),
                atr_compression_ratio=float(p.get("atr_compression_ratio", 0.70)),
                bb_period=int(p.get("bb_period", 20)),
                bb_std_dev=float(p.get("bb_std_dev", 2.0)),
                bb_squeeze_bandwidth_percent=float(p.get("bb_squeeze_bandwidth_percent", 2.0)),
            )
            return bool(d.passed)

    # For unknown scanners, stick to current pair (no dynamic selection)
    if not symbols:
        return {"symbol": current_pair, "candles": None, "price": None, "pre_signal": None, "universe": []}

    # Rotate the evaluation order so we don't always start at #1
    n = len(symbols)
    start_idx = int(bot.get("scan_index", 0) or 0) % n
    rotated = symbols[start_idx:] + symbols[:start_idx]

    timeframe = bot.get("params", {}).get("timeframe", "5m")

    selected_symbol: Optional[str] = None
    selected_candles = None
    selected_price: Optional[float] = None
    selected_signal: Optional[Dict[str, Any]] = None
    considered = 0
    picked_offset = 0

    # Evaluate until we find the first BUY signal
    for i, sym in enumerate(rotated):
        considered += 1
        try:
            ticker = await kucoin.get_ticker(sym)
            if not ticker or "price" not in ticker:
                continue
            price = float(ticker["price"])

            candles = await kucoin.get_candles(sym, timeframe=timeframe, limit=200)
            if not candles:
                continue

            # Optional scanner-level filter (range-bound, volatility contraction, etc.)
            if scanner_filter is not None:
                try:
                    if not scanner_filter(candles):
                        continue
                except Exception:
                    continue

            signal = strategy_obj.get_signal(candles, price, None)
            if signal and signal.get("action") == "buy":
                # Ensure the bot's allocation can produce a base size >= baseMinSize after rounding.
                # Otherwise we can BUY but later be unable to SELL ("dust" position).
                try:
                    est_qty = float(bot.get("allocation_amount", 0.0)) / float(price)
                except Exception:
                    est_qty = 0.0

                normalized, norm_err = await kucoin.normalize_size(sym, est_qty)
                if norm_err or normalized is None or float(normalized) <= 0:
                    continue

                selected_symbol = sym
                selected_candles = candles
                selected_price = price
                selected_signal = signal
                picked_offset = i
                break
        except Exception:
            continue

    # If no BUY signal found, still rotate "considered" symbol to avoid sticking
    if not selected_symbol:
        # No BUY signal found. Still rotate selection to avoid sticking.
        # For condition-based scanners, prefer the first symbol that matches
        # the scanner regime; otherwise fall back to the first rotated symbol.
        selected_symbol = rotated[0]
        picked_offset = 0
        if scanner_filter is not None:
            for j, sym in enumerate(rotated):
                try:
                    candles_j = await kucoin.get_candles(sym, timeframe=timeframe, limit=200)
                    if candles_j and scanner_filter(candles_j):
                        selected_symbol = sym
                        picked_offset = j
                        break
                except Exception:
                    continue
        try:
            ticker = await kucoin.get_ticker(selected_symbol)
            if ticker and "price" in ticker:
                selected_price = float(ticker["price"])
            selected_candles = await kucoin.get_candles(selected_symbol, timeframe=timeframe, limit=200)
            if selected_candles and selected_price is not None:
                if scanner_filter is None or scanner_filter(selected_candles):
                    selected_signal = strategy_obj.get_signal(selected_candles, selected_price, None)
        except Exception:
            pass

    # Persist updated bot state
    now = datetime.now(timezone.utc)
    new_index = (start_idx + picked_offset + 1) % n
    update_doc = {"last_scan_log_at": now.isoformat(), "scan_index": new_index}

    if selected_symbol and selected_symbol != current_pair:
        update_doc["trading_pair"] = selected_symbol

    bot_filter = {"_id": bot.get("_id")} if bot.get("_id") is not None else {"user_email": bot["user_email"], "strategy": bot["strategy"], "scanner": bot.get("scanner")}
    await db.bots.update_one(bot_filter, {"$set": update_doc})
    bot["last_scan_log_at"] = now.isoformat()
    bot["scan_index"] = new_index
    if update_doc.get("trading_pair"):
        bot["trading_pair"] = update_doc["trading_pair"]

    # Rate-limited scan log
    last = bot.get("last_scan_log_at")
    # last_scan_log_at has just been set; to avoid double logging, reuse SCAN_LOG_EVERY_SECONDS via a separate field
    # We'll keep it simple and log every cycle only for selection events.
    msg_extra = ""
    if selected_signal and selected_signal.get("action") == "buy":
        msg_extra = f" | BUY candidate found: {selected_signal.get('reason', '')}"
    else:
        msg_extra = " | No BUY signal in universe; rotating"

    await set_runtime_status(
        bot,
        message=f"Scanning {scanner}… considering: {selected_symbol} (checked {considered}/{n}){msg_extra}",
        stage="scan",
        bot_pair=selected_symbol,
    )

    return {
        "symbol": selected_symbol,
        "candles": selected_candles,
        "price": selected_price,
        "pre_signal": selected_signal,
        "universe": symbols,
    }


async def maybe_log_hold(bot: Dict[str, Any], *, bot_pair: str, current_price: float, signal: Dict[str, Any]):
    """Update runtime status for HOLD/decision at most once per HOLD_LOG_EVERY_SECONDS.

    This avoids spamming trade_logs while still giving the UI a useful
    high-level indication of what the bot is doing.
    """
    now = datetime.now(timezone.utc)
    last_iso = bot.get("last_hold_log_at")
    should_log = True

    if last_iso:
        try:
            last_dt = datetime.fromisoformat(last_iso.replace("Z", "+00:00"))
            delta = (now - last_dt).total_seconds()
            should_log = delta >= HOLD_LOG_EVERY_SECONDS
        except Exception:
            should_log = True

    if not should_log:
        return

    bot_id = str(bot.get("_id")) if bot.get("_id") is not None else None
    bot_filter = {"_id": bot.get("_id")} if bot.get("_id") is not None else {"user_email": bot["user_email"], "strategy": bot["strategy"], "scanner": bot.get("scanner")}

    # Persist the new timestamp to rate-limit future holds
    await db.bots.update_one(bot_filter, {"$set": {"last_hold_log_at": now.isoformat()}})

    await set_runtime_status(
        bot,
        message=signal.get("reason", "No action"),
        stage="hold",
        bot_pair=bot_pair,
    )


async def process_bot(bot: Dict[str, Any]):
    try:
        bot_id = str(bot.get("_id")) if bot.get("_id") is not None else None
        bot_filter = {"_id": bot.get("_id")} if bot.get("_id") is not None else {"user_email": bot["user_email"], "strategy": bot["strategy"], "scanner": bot.get("scanner")}

        async def log(**kwargs):
            return await insert_log(bot_id=bot_id, **kwargs)

        user = await db.users.find_one({"email": bot["user_email"]}, {"_id": 0})
        if user and bool(user.get("commission_blocked", False)):
            now = datetime.now(timezone.utc)
            await db.bots.update_one({"_id": bot_id}, {"$set": {"status": "stopped", "stopped_at": now.isoformat()}})
            await insert_log(
                bot_id=bot_id,
                user_email=bot["user_email"],
                strategy=bot["strategy"],
                scanner=bot.get("scanner"),
                bot_pair=bot.get("symbol"),
                action="blocked",
                side="system",
                message="Commission invoice overdue. Bot paused until payment.",
            )
            return

        if not user or not user.get("kucoin_api_key"):
            logger.warning(f"User {bot['user_email']} has no API keys configured")
            return

        api_key = decrypt_data(user["kucoin_api_key"])
        api_secret = decrypt_data(user["kucoin_api_secret"])
        api_passphrase = decrypt_data(user["kucoin_api_passphrase"])

        kucoin = KuCoinService(api_key, api_secret, api_passphrase)

        # ------------------------------------------------------------------
        # Adaptive (Auto) routing
        # ------------------------------------------------------------------
        effective_strategy_key: str = str(bot.get("strategy") or "")
        effective_scanner_key: Optional[str] = bot.get("scanner")

        # If we're already in a position, keep using the same effective strategy/scanner
        # that opened the position. This prevents strategy-flips mid-trade.
        position = bot.get("current_position")
        if isinstance(position, dict):
            if position.get("effective_strategy"):
                effective_strategy_key = str(position.get("effective_strategy"))
            if position.get("effective_scanner"):
                effective_scanner_key = str(position.get("effective_scanner"))

        # If the bot is configured as Adaptive, choose an effective (strategy, scanner)
        # for this cycle based on plan allowances.
        if (
            str(bot.get("strategy")) == StrategyType.ADAPTIVE_ORCHESTRATOR.value
            or str(bot.get("scanner")) == ScannerType.AUTO.value
        ):
            # Only decide if we are NOT already in a position (otherwise we preserve).
            if not (isinstance(position, dict) and position.get("symbol")):
                caps = _get_orchestrator_caps(user)
                orch = AdaptiveOrchestrator(
                    allowed_strategies=list(caps.get("allowed_strategies") or []),
                    allowed_scanners=list(caps.get("allowed_scanners") or []),
                )
                decision = orch.decide()
                effective_strategy_key = decision.strategy.value
                effective_scanner_key = decision.scanner.value

                # Persist the most recent decision for debugging/observability.
                await db.bots.update_one(
                    bot_filter,
                    {
                        "$set": {
                            "orchestrator_last_decision": {
                                "strategy": decision.strategy.value,
                                "scanner": decision.scanner.value,
                                "reason": decision.reason,
                                "timestamp": decision.timestamp.isoformat(),
                            }
                        }
                    },
                )
                await set_runtime_status(
                    bot,
                    message=(
                        f"Adaptive routing: strategy={decision.strategy.value}, "
                        f"scanner={decision.scanner.value} | {decision.reason}"
                    ),
                    stage="orchestrator",
                )

        # Select the trading strategy
        if effective_strategy_key == StrategyType.RSI_SCALPING.value:
            strategy = RSIScalpingStrategy(bot["params"])
        elif effective_strategy_key == StrategyType.GRID_TRADING.value:
            strategy = GridTradingStrategy(bot["params"])
        elif effective_strategy_key == StrategyType.BOLLINGER_BANDS.value:
            strategy = BollingerBandsStrategy(bot["params"])
        elif effective_strategy_key == StrategyType.MA_CROSSOVER.value:
            strategy = MACrossoverStrategy(bot["params"])
        elif effective_strategy_key == StrategyType.BREAKOUT_MOMENTUM.value:
            strategy = BreakoutMomentumStrategy(bot["params"])
        elif effective_strategy_key == StrategyType.NEW_LISTING_MOMENTUM.value:
            strategy = NewListingMomentumStrategy(bot["params"])
        elif effective_strategy_key == StrategyType.LISTING_EVENT_BREAKOUT.value:
            strategy = ListingEventBreakoutStrategy(bot["params"])
        else:
            logger.warning(f"Strategy {bot['strategy']} not implemented yet")
            return

        # IMPORTANT: If we are in a position, we MUST keep trading that same symbol.
        # Otherwise a scanner could rotate the pair and we’d sell the wrong asset.
        # NOTE: position may have been read above; refresh local reference for safety.
        position = bot.get("current_position")

        # ------------------------------------------------------------------
        # Pending LIMIT order reconciliation (Grid Trading is LIMIT-only).
        # ------------------------------------------------------------------
        if isinstance(position, dict) and position.get("pending_order_id") and position.get("symbol"):
            pending_symbol = str(position.get("symbol"))
            pending_order_id = str(position.get("pending_order_id"))
            pending_side = str(position.get("pending_side") or "").lower()

            summary, serr = await _wait_order_execution_summary(
                kucoin,
                order_id=pending_order_id,
                symbol=pending_symbol,
                timeout_s=6.0,
                poll_s=0.8,
            )

            if not summary:
                await set_runtime_status(
                    bot,
                    message=f"Pending {pending_side.upper()} LIMIT order: waiting for execution (order_id={pending_order_id})",
                    stage="order",
                    bot_pair=pending_symbol,
                )
                return

            # If order is still active, we remain pending.
            if summary.get("is_active") is True:
                await set_runtime_status(
                    bot,
                    message=f"Pending {pending_side.upper()} LIMIT order still open (order_id={pending_order_id})",
                    stage="order",
                    bot_pair=pending_symbol,
                )
                return

            deal_size = float(summary.get("deal_size") or 0.0)
            deal_funds = float(summary.get("deal_funds") or 0.0)
            avg_price = float(summary.get("avg_price") or 0.0)
            fee = float(summary.get("fee") or 0.0)
            fee_currency = str(summary.get("fee_currency") or "")
            fee_quote_equiv = float(summary.get("fee_quote_equiv") or 0.0)

            # Order is no longer active. If nothing executed, clear pending flags.
            if deal_size <= 0:
                await db.bots.update_one(
                    bot_filter,
                    {"$set": {"current_position.pending_order_id": None, "current_position.pending_side": None}},
                )
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=pending_symbol,
                    action="error",
                    side=pending_side or "none",
                    message=f"LIMIT order closed without execution (order_id={pending_order_id})",
                )
                return

            base, quote = _symbol_parts(pending_symbol)

            if pending_side == "buy":
                entry_quote_spent_total = deal_funds + fee_quote_equiv
                new_position = {
                    "symbol": pending_symbol,
                    "effective_strategy": effective_strategy_key,
                    "effective_scanner": effective_scanner_key,
                    "entry_price": avg_price or position.get("entry_price"),
                    "entry_time": utc_now_iso(),
                    "quantity": deal_size,
                    "order_id": pending_order_id,
                    "entry_deal_funds": deal_funds,
                    "entry_fee": fee,
                    "entry_fee_currency": fee_currency,
                    "entry_fee_quote_equiv": fee_quote_equiv,
                    "entry_quote_spent_total": entry_quote_spent_total,
                    "dust": False,
                }
                await db.bots.update_one(
                    bot_filter,
                    {"$set": {"current_position": new_position, "trading_pair": pending_symbol}},
                )
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=pending_symbol,
                    action="buy",
                    side="buy",
                    price=avg_price,
                    quantity=deal_size,
                    order_id=pending_order_id,
                    message=(
                        f"BUY executed (LIMIT): avg_price={avg_price:.8f}, size={deal_size:.8f}, "
                        f"fee={fee} {fee_currency} (~{fee_quote_equiv:.6f} {quote})"
                    ),
                )
                return

            if pending_side == "sell":
                entry_quote_spent_total = float(position.get("entry_quote_spent_total") or 0.0)
                quote_received_total = deal_funds - fee_quote_equiv
                pnl = quote_received_total - entry_quote_spent_total
                pnl_percent = (pnl / entry_quote_spent_total * 100.0) if entry_quote_spent_total > 0 else 0.0

                # Apply hybrid commission on positive realized PnL (charged on SELL close).
                commission = 0.0
                commission_rate = 0.0
                gross_pnl = pnl
                try:
                    user_doc = await db.users.find_one({"email": bot["user_email"]}, {"_id": 0})
                    pricing_model = (user_doc or {}).get("pricing_model", "hybrid")
                    commission_rate = float((user_doc or {}).get("commission_rate") or 0.0)
                    if pricing_model == "hybrid" and gross_pnl > 0 and commission_rate > 0:
                        commission = gross_pnl * commission_rate
                        pnl = gross_pnl - commission
                        await db.users.update_one(
                            {"email": bot["user_email"]},
                            {"$inc": {"commission_accrued": commission}},
                        )
                except Exception:
                    # Never block trade processing due to commission bookkeeping.
                    pass


                await db.bots.update_one(
                    bot_filter,
                    {
                        "$set": {"current_position": None},
                        "$inc": {
                            "realized_pnl": pnl,
                            "realized_pnl_gross": gross_pnl,
                            "winning_trades": 1 if pnl > 0 else 0,
                            "losing_trades": 1 if pnl < 0 else 0,
                        },
                    },
                )

                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=pending_symbol,
                    action="sell",
                    side="sell",
                    price=avg_price,
                    quantity=deal_size,
                    pnl=pnl,
                    gross_pnl=gross_pnl,
                    commission=commission,
                    commission_rate=commission_rate,
                    order_id=pending_order_id,
                    message=(
                        f"SELL executed (LIMIT): avg_price={avg_price:.8f}, size={deal_size:.8f}, "
                        f"fee={fee} {fee_currency} (~{fee_quote_equiv:.6f} {quote}) | "
                        f"Net PnL: {pnl:.4f} {quote} ({pnl_percent:.2f}%)"
                    ),
                )
                return

            # Unknown pending side
            await db.bots.update_one(
                bot_filter,
                {"$set": {"current_position.pending_order_id": None, "current_position.pending_side": None}},
            )
            await log(
                user_email=bot["user_email"],
                strategy=bot["strategy"],
                scanner=bot.get("scanner"),
                bot_pair=pending_symbol,
                action="error",
                side="none",
                message=f"Unknown pending order side '{pending_side}' (order_id={pending_order_id})",
            )
            return

        # Scanner context (only populated when we are not already in a position).
        pre_candles = None
        pre_price = None
        pre_signal = None

        if position and position.get("symbol"):
            bot_pair = position["symbol"]
        else:
            entry_ctx = await resolve_trading_pair(bot, kucoin, strategy, scanner_override=effective_scanner_key)
            bot_pair = entry_ctx.get("symbol")
            pre_candles = entry_ctx.get("candles")
            pre_price = entry_ctx.get("price")
            pre_signal = entry_ctx.get("pre_signal")

        if not bot_pair:
            logger.error(
                f"Could not resolve trading pair for bot user={bot['user_email']} "
                f"strategy={bot['strategy']} scanner={bot.get('scanner')}"
            )
            return

        timeframe = bot["params"].get("timeframe", "5min")

        # If the scanner already evaluated a BUY candidate using fresh candles/ticker,
        # do not immediately re-fetch/recompute a different signal in the same cycle.
        # Otherwise the UI will show "BUY candidate found" followed by "waiting for signal",
        # and the bot will never place an order.
        if (
            not bot.get("current_position")
            and isinstance(pre_signal, dict)
            and pre_signal.get("action") == "buy"
            and pre_candles
            and pre_price is not None
        ):
            candles = pre_candles
            current_price = float(pre_price)
            signal = pre_signal
            await log(
                user_email=bot["user_email"],
                strategy=bot["strategy"],
                scanner=bot.get("scanner"),
                bot_pair=bot_pair,
                action="info",
                side="none",
                price=current_price,
                message=f"EXEC: Using scanner BUY candidate for {bot_pair} (price={current_price})",
            )
        else:
            candles = await kucoin.get_candles(bot_pair, timeframe)
            if not candles:
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="error",
                    side="none",
                    message=f"Failed to fetch candles for {bot_pair} (timeframe={timeframe})",
                )
                return

            ticker = await kucoin.get_ticker(bot_pair)
            if not ticker:
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="error",
                    side="none",
                    message=f"Failed to fetch ticker for {bot_pair}",
                )
                return

            current_price = float(ticker["price"])
            signal = strategy.get_signal(candles, current_price, bot.get("current_position"))

        # HOLD logging (rate-limited)
        if signal.get("action") == "hold":
            await maybe_log_hold(bot, bot_pair=bot_pair, current_price=current_price, signal=signal)
            return

        # BUY
        if signal.get("action") == "buy":
            # Some strategies (notably event-driven) enforce a fixed, small position size.
            # If provided, override the bot allocation_amount for this specific entry.
            try:
                funds_to_use = float(signal.get("funds") or bot.get("allocation_amount") or 0.0)
            except Exception:
                funds_to_use = float(bot.get("allocation_amount") or 0.0)

            balance = await kucoin.get_balance("USDT")
            if not balance:
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="error",
                    side="none",
                    price=current_price,
                    message="BUY signal but unable to fetch USDT balance",
                )
                return

            if balance < funds_to_use:
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="error",
                    side="none",
                    price=current_price,
                    message=f"BUY signal but insufficient USDT balance ({balance:.2f} < {funds_to_use:.2f})",
                )
                return

            # Grid Trading is LIMIT-only (maker) to avoid fee grinding.
            if bot["strategy"] == StrategyType.GRID_TRADING.value:
                limit_price = float(signal.get("price") or current_price)
                size_est = float(funds_to_use) / float(limit_price)

                await set_runtime_status(
                    bot,
                    message=f"Placing LIMIT BUY (price={limit_price}, size~{size_est})",
                    stage="order",
                    bot_pair=bot_pair,
                )

                order, order_err = await kucoin.place_limit_order(
                    symbol=bot_pair,
                    side="buy",
                    price=limit_price,
                    size=size_est,
                    post_only=True,
                )

                if not order:
                    await log(
                        user_email=bot["user_email"],
                        strategy=bot["strategy"],
                        scanner=bot.get("scanner"),
                        bot_pair=bot_pair,
                        action="error",
                        side="buy",
                        price=limit_price,
                        message=f"BUY signal but LIMIT order failed: {order_err or 'unknown error'}",
                    )
                    return

                pending_position = {
                    "symbol": bot_pair,
                    "pending_order_id": order.get("orderId") if isinstance(order, dict) else None,
                    "pending_side": "buy",
                    "entry_price": limit_price,
                }

                await db.bots.update_one(
                    bot_filter,
                    {"$set": {"current_position": pending_position, "trading_pair": bot_pair}},
                )

                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="buy",
                    side="buy",
                    price=limit_price,
                    order_id=pending_position.get("pending_order_id"),
                    message=f"ORDER: placing LIMIT BUY (price={limit_price}, size~{size_est}) | {signal.get('reason','')}",
                )
                return

            # Bollinger Bands: LIMIT postOnly entry to avoid taker fee churn.
            if bot["strategy"] == StrategyType.BOLLINGER_BANDS.value:
                # Use the strategy's suggested limit price when available.
                suggested = float(signal.get("limit_price") or current_price)

                # For postOnly BUY, price must be <= bestBid to ensure maker placement.
                best_bid = None
                try:
                    t = await kucoin.get_ticker(bot_pair)
                    if t and t.get("bestBid") is not None:
                        best_bid = float(t.get("bestBid"))
                except Exception:
                    best_bid = None

                limit_price = min(suggested, best_bid) if best_bid and best_bid > 0 else suggested
                size_est = float(funds_to_use) / float(limit_price) if float(limit_price) > 0 else 0.0

                await set_runtime_status(
                    bot,
                    message=f"Placing LIMIT BUY (postOnly) (price={limit_price}, size~{size_est})",
                    stage="order",
                    bot_pair=bot_pair,
                )

                order, order_err = await kucoin.place_limit_order(
                    symbol=bot_pair,
                    side="buy",
                    price=limit_price,
                    size=size_est,
                    post_only=True,
                )

                if not order:
                    await log(
                        user_email=bot["user_email"],
                        strategy=bot["strategy"],
                        scanner=bot.get("scanner"),
                        bot_pair=bot_pair,
                        action="error",
                        side="buy",
                        price=limit_price,
                        message=f"BUY signal but LIMIT (postOnly) order failed: {order_err or 'unknown error'}",
                    )
                    return

                pending_position = {
                    "symbol": bot_pair,
                    "pending_order_id": order.get("orderId") if isinstance(order, dict) else None,
                    "pending_side": "buy",
                    # Keep the intended entry price for UI visibility; actual avg fill is reconciled on fill.
                    "entry_price": limit_price,
                    "dust": False,
                }

                await db.bots.update_one(
                    bot_filter,
                    {"$set": {"current_position": pending_position, "trading_pair": bot_pair}},
                )

                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="buy",
                    side="buy",
                    price=limit_price,
                    order_id=pending_position.get("pending_order_id"),
                    message=f"ORDER: placing LIMIT BUY (postOnly) (price={limit_price}, size~{size_est}) | {signal.get('reason','')}",
                )
                return

            # Default: MARKET buy for other strategies
            await set_runtime_status(
                bot,
                message=f"Placing MARKET BUY (funds={funds_to_use})",
                stage="order",
                bot_pair=bot_pair,
            )


            # Dust-prevention guard (market BUY by funds):
            # Estimate the base quantity that `funds_to_use` would purchase, then apply KuCoin size rules.
            # If the estimated, normalized size is below baseMinSize, do not place the order (prevents unsellable dust).
            try:
                est_base_qty = (Decimal(str(funds_to_use)) / Decimal(str(current_price))) * (Decimal("1") - Decimal(str(DEFAULT_TAKER_FEE_RATE)))
                est_base_qty_f = float(est_base_qty)
            except Exception:
                est_base_qty_f = None

            if est_base_qty_f is not None:
                _norm_est, _est_err = await kucoin.normalize_size(bot_pair, est_base_qty_f)
                if _est_err:
                    await set_runtime_status(
                        bot,
                        message=(
                            "BUY blocked to prevent dust: estimated_size~{:.8f} base would violate size rules. ".format(est_base_qty_f)
                            + f"details={_est_err}"
                        ),
                        stage="risk",
                        bot_pair=bot_pair,
                    )
                    await log(
                        user_email=bot["user_email"],
                        strategy=bot["strategy"],
                        scanner=bot.get("scanner"),
                        bot_pair=bot_pair,
                        action="blocked",
                        side="buy",
                        price=current_price,
                        message=(
                            "BUY blocked to prevent dust: estimated_size~{:.8f} base would violate size rules. ".format(est_base_qty_f)
                            + f"details={_est_err}"
                        ),
                    )
                    return

            order, order_err = await kucoin.place_market_order(
                symbol=bot_pair,
                side="buy",
                funds=funds_to_use,
            )

            if not order:
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="error",
                    side="buy",
                    price=current_price,
                    message=f"BUY signal but order failed: {order_err or 'unknown error'}",
                )
                return

            order_id = order.get("orderId") if isinstance(order, dict) else None
            summary = None
            if order_id:
                summary, _ = await _wait_order_execution_summary(kucoin, order_id=order_id, symbol=bot_pair)

            if summary and float(summary.get("deal_size") or 0.0) > 0:
                deal_size = float(summary.get("deal_size") or 0.0)
                deal_funds = float(summary.get("deal_funds") or 0.0)
                avg_price = float(summary.get("avg_price") or current_price)
                fee = float(summary.get("fee") or 0.0)
                fee_currency = str(summary.get("fee_currency") or "")
                fee_quote_equiv = float(summary.get("fee_quote_equiv") or 0.0)
                base, quote = _symbol_parts(bot_pair)
                entry_quote_spent_total = deal_funds + fee_quote_equiv
                qty = deal_size

                new_position = {
                    "symbol": bot_pair,
                    "effective_strategy": effective_strategy_key,
                    "effective_scanner": effective_scanner_key,
                    "entry_price": avg_price,
                    "entry_time": utc_now_iso(),
                    "quantity": qty,
                    "order_id": order_id,
                    "entry_deal_funds": deal_funds,
                    "entry_fee": fee,
                    "entry_fee_currency": fee_currency,
                    "entry_fee_quote_equiv": fee_quote_equiv,
                    "entry_quote_spent_total": entry_quote_spent_total,
                }
            else:
                # Fallback (best-effort): keep prior behavior.
                qty = float(funds_to_use) / float(current_price) if float(current_price) > 0 else 0.0
                new_position = {
                    "symbol": bot_pair,
                    "effective_strategy": effective_strategy_key,
                    "effective_scanner": effective_scanner_key,
                    "entry_price": current_price,
                    "entry_time": utc_now_iso(),
                    "quantity": qty,
                    "order_id": order_id,
                }

            # Update this specific bot (avoid cross-bot writes when multiple bots share strategy+scanner).
            await db.bots.update_one(
                bot_filter,
                {
                    "$set": {
                        "current_position": new_position,
                        "trading_pair": bot_pair,  # for UI visibility
                    },
                    "$inc": {"total_trades": 1},
                },
            )

            await log(
                user_email=bot["user_email"],
                strategy=bot["strategy"],
                scanner=bot.get("scanner"),
                bot_pair=bot_pair,
                action="buy",
                side="buy",
                price=float(new_position.get("entry_price") or current_price),
                quantity=qty,
                order_id=order.get("orderId") if isinstance(order, dict) else None,
                message=(
                    f"BUY executed: {signal.get('reason', '')}"
                    + (
                        f" | avg_price={float(new_position.get('entry_price')):.8f}, "
                        f"fee_quote~{float(new_position.get('entry_fee_quote_equiv', 0.0)):.6f}"
                        if new_position.get("entry_fee_quote_equiv") is not None
                        else ""
                    )
                ).strip(),
            )

            logger.info(f"Bot {bot_pair} - BUY executed at {current_price}")

            return

        # SELL
        if signal.get("action") == "sell":
            position = bot.get("current_position")
            if not position or not position.get("quantity") or not position.get("entry_price"):
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=bot_pair,
                    action="error",
                    side="sell",
                    price=current_price,
                    message="SELL signal but no valid current_position found",
                )
                return

            # If we previously determined this position is too small to sell (exchange minimum),
            # do not keep retrying every cycle.
            if isinstance(position, dict) and position.get("dust") is True:
                return

            position_symbol = position.get("symbol") or bot_pair

            # Fee-aware minimum expectancy filter (non-negotiable):
            # Do not close a position for a tiny gain that is likely to be consumed by fees.
            # We still allow stop-loss exits.
            try:
                entry_price_for_filter = float(position.get("entry_price") or current_price)
            except Exception:
                entry_price_for_filter = float(current_price)

            gross_pct = ((float(current_price) - entry_price_for_filter) / entry_price_for_filter) * 100.0 if entry_price_for_filter > 0 else 0.0
            reason_txt = str(signal.get("reason") or "")
            is_stop_loss = "stop loss" in reason_txt.lower()

            if effective_strategy_key == StrategyType.RSI_SCALPING.value:
                min_net_pct = float(bot.get("params", {}).get("min_profit_after_fees_percent", 0.6))
                fee_est_pct = DEFAULT_TAKER_FEE_RATE * 2.0 * 100.0
                if (not is_stop_loss) and gross_pct < (min_net_pct + fee_est_pct):
                    await set_runtime_status(
                        bot,
                        message=(
                            f"SELL blocked by fee-aware filter: gross={gross_pct:.2f}% < "
                            f"min_net={min_net_pct:.2f}% + est_fees={fee_est_pct:.2f}%"
                        ),
                        stage="risk",
                        bot_pair=position_symbol,
                    )
                    return

            if bot["strategy"] == StrategyType.GRID_TRADING.value:
                min_net_pct = float(bot.get("params", {}).get("min_profit_after_fees_percent", 0.3))
                fee_est_pct = DEFAULT_MAKER_FEE_RATE * 2.0 * 100.0
                if (not is_stop_loss) and gross_pct < (min_net_pct + fee_est_pct):
                    await set_runtime_status(
                        bot,
                        message=(
                            f"Grid SELL blocked by fee-aware filter: gross={gross_pct:.2f}% < "
                            f"min_net={min_net_pct:.2f}% + est_fees={fee_est_pct:.2f}%"
                        ),
                        stage="risk",
                        bot_pair=position_symbol,
                    )
                    return

            if bot["strategy"] == StrategyType.BOLLINGER_BANDS.value:
                # Bollinger strategies often target small mean-reversion moves.
                # Enforce a fee-aware minimum net threshold to avoid fee-churn exits
                # when price merely tags the middle band.
                min_net_pct = float(bot.get("params", {}).get("min_profit_after_fees_percent", 0.7))
                fee_est_pct = DEFAULT_TAKER_FEE_RATE * 2.0 * 100.0
                if (not is_stop_loss) and gross_pct < (min_net_pct + fee_est_pct):
                    await set_runtime_status(
                        bot,
                        message=(
                            f"Bollinger SELL blocked by fee-aware filter: gross={gross_pct:.2f}% < "
                            f"min_net={min_net_pct:.2f}% + est_fees={fee_est_pct:.2f}%"
                        ),
                        stage="risk",
                        bot_pair=position_symbol,
                    )
                    return

            # KuCoin MARKET SELL expects `size` in the base asset.
            # We previously stored an estimated quantity on BUY (allocation/price), which can be
            # slightly higher than the actually filled base amount due to slippage/fees.
            # Before selling, cap size to the *currently available* base balance to avoid:
            # 200004 "Balance insufficient!".
            desired_size = float(position["quantity"])
            sell_size = desired_size

            try:
                base_currency = (position_symbol.split("-")[0] or "").strip()
            except Exception:
                base_currency = ""

            if base_currency:
                available_base = await kucoin.get_balance(base_currency)
                if available_base is not None:
                    # Leave a small safety buffer to account for rounding and fees.
                    buffered_available = max(0.0, float(available_base) * 0.999)
                    sell_size = min(desired_size, buffered_available)

                    normalized, norm_err = await kucoin.normalize_size(position_symbol, sell_size)
                    if norm_err or normalized is None or float(normalized) <= 0:
                        # If the available base is below exchange minimum size, we cannot sell this position.
                        # Mark as dust to avoid spamming repeated SELL attempts every cycle.
                        try:
                            await db.bots.update_one(
                                bot_filter,
                                {"$set": {"current_position.dust": True, "current_position.dust_reason": norm_err}},
                            )
                        except Exception:
                            pass

                        await log(
                            user_email=bot["user_email"],
                            strategy=bot["strategy"],
                            scanner=bot.get("scanner"),
                            bot_pair=position_symbol,
                            action="error",
                            side="sell",
                            price=current_price,
                            quantity=desired_size,
                            message=(
                                "SELL signal but insufficient base balance after rounding. "
                                f"desired={desired_size} {base_currency}, available={available_base} {base_currency}, "
                                f"attempted={sell_size} {base_currency}. details={norm_err}"
                            ),
                        )
                        return

                    sell_size = float(normalized)

            # Grid Trading is LIMIT-only (maker).
            if bot["strategy"] == StrategyType.GRID_TRADING.value:
                limit_price = float(signal.get("price") or current_price)

                await set_runtime_status(
                    bot,
                    message=(
                        f"Placing LIMIT SELL (price={limit_price}, size={sell_size})"
                        + (f" | desired={desired_size}" if desired_size != sell_size else "")
                    ),
                    stage="order",
                    bot_pair=position_symbol,
                )

                order, order_err = await kucoin.place_limit_order(
                    symbol=position_symbol,
                    side="sell",
                    price=limit_price,
                    size=float(sell_size),
                    post_only=True,
                )

                if not order:
                    await log(
                        user_email=bot["user_email"],
                        strategy=bot["strategy"],
                        scanner=bot.get("scanner"),
                        bot_pair=position_symbol,
                        action="error",
                        side="sell",
                        price=current_price,
                        quantity=float(sell_size),
                        message=f"SELL signal but LIMIT order failed: {order_err or 'unknown error'}",
                    )
                    return

                # Keep entry details; add pending order markers.
                await db.bots.update_one(
                    bot_filter,
                    {
                        "$set": {
                            "current_position.pending_order_id": order.get("orderId") if isinstance(order, dict) else None,
                            "current_position.pending_side": "sell",
                            "current_position.exit_target_price": limit_price,
                        }
                    },
                )

                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=position_symbol,
                    action="sell",
                    side="sell",
                    price=limit_price,
                    quantity=float(sell_size),
                    order_id=order.get("orderId") if isinstance(order, dict) else None,
                    message=f"ORDER: placing LIMIT SELL (price={limit_price}, size={sell_size}) | {signal.get('reason','')}",
                )
                return

            # Bollinger Bands: LIMIT postOnly exit for non-stop-loss exits.
            # This keeps the strategy economically viable by avoiding taker churn.
            if bot["strategy"] == StrategyType.BOLLINGER_BANDS.value and (not is_stop_loss):
                # For postOnly SELL, price must be >= bestAsk to ensure maker placement.
                best_ask = None
                try:
                    t = await kucoin.get_ticker(position_symbol)
                    if t and t.get("bestAsk") is not None:
                        best_ask = float(t.get("bestAsk"))
                except Exception:
                    best_ask = None

                # Prefer exiting near current price; elevate to bestAsk when available.
                limit_price = max(float(current_price), float(best_ask)) if best_ask and best_ask > 0 else float(current_price)

                await set_runtime_status(
                    bot,
                    message=(
                        f"Placing LIMIT SELL (postOnly) (price={limit_price}, size={sell_size})"
                        + (f" | desired={desired_size}" if desired_size != sell_size else "")
                    ),
                    stage="order",
                    bot_pair=position_symbol,
                )

                order, order_err = await kucoin.place_limit_order(
                    symbol=position_symbol,
                    side="sell",
                    price=limit_price,
                    size=float(sell_size),
                    post_only=True,
                )

                if not order:
                    await log(
                        user_email=bot["user_email"],
                        strategy=bot["strategy"],
                        scanner=bot.get("scanner"),
                        bot_pair=position_symbol,
                        action="error",
                        side="sell",
                        price=current_price,
                        quantity=float(sell_size),
                        message=f"SELL signal but LIMIT (postOnly) order failed: {order_err or 'unknown error'}",
                    )
                    return

                # Keep entry details; add pending order markers.
                await db.bots.update_one(
                    bot_filter,
                    {
                        "$set": {
                            "current_position.pending_order_id": order.get("orderId") if isinstance(order, dict) else None,
                            "current_position.pending_side": "sell",
                            "current_position.exit_target_price": limit_price,
                        }
                    },
                )

                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=position_symbol,
                    action="sell",
                    side="sell",
                    price=limit_price,
                    quantity=float(sell_size),
                    order_id=order.get("orderId") if isinstance(order, dict) else None,
                    message=f"ORDER: placing LIMIT SELL (postOnly) (price={limit_price}, size={sell_size}) | {signal.get('reason','')}",
                )
                return

            # Default: MARKET sell
            await set_runtime_status(
                bot,
                message=(
                    f"Placing MARKET SELL (size={sell_size})"
                    + (f" | desired={desired_size}" if desired_size != sell_size else "")
                ),
                stage="order",
                bot_pair=position_symbol,
            )

            order, order_err = await kucoin.place_market_order(
                symbol=position_symbol,
                side="sell",
                size=sell_size,
            )

            if not order:
                await log(
                    user_email=bot["user_email"],
                    strategy=bot["strategy"],
                    scanner=bot.get("scanner"),
                    bot_pair=position_symbol,
                    action="error",
                    side="sell",
                    price=current_price,
                    quantity=float(sell_size),
                    message=f"SELL signal but order failed: {order_err or 'unknown error'}",
                )
                return

            entry_quote_spent_total = float(position.get("entry_quote_spent_total") or 0.0)
            if entry_quote_spent_total <= 0:
                # Best-effort fallback if we don't have execution-aware entry funds.
                entry_quote_spent_total = float(position.get("entry_price") or current_price) * float(position.get("quantity") or sell_size)

            order_id = order.get("orderId") if isinstance(order, dict) else None
            summary = None
            if order_id:
                summary, _ = await _wait_order_execution_summary(kucoin, order_id=order_id, symbol=position_symbol)

            if summary and float(summary.get("deal_funds") or 0.0) > 0:
                deal_size = float(summary.get("deal_size") or float(sell_size))
                deal_funds = float(summary.get("deal_funds") or 0.0)
                avg_price = float(summary.get("avg_price") or current_price)
                fee_quote_equiv = float(summary.get("fee_quote_equiv") or 0.0)
                quote_received_total = deal_funds - fee_quote_equiv
            else:
                deal_size = float(sell_size)
                avg_price = float(current_price)
                quote_received_total = float(current_price) * float(sell_size)

            pnl = quote_received_total - entry_quote_spent_total
            pnl_percent = (pnl / entry_quote_spent_total) * 100.0 if entry_quote_spent_total > 0 else 0.0
            qty = float(deal_size)

            await db.bots.update_one(
                bot_filter,
                {
                    "$set": {"current_position": None},
                    "$inc": {
                        "realized_pnl": pnl,
                        "winning_trades": 1 if pnl > 0 else 0,
                        "losing_trades": 1 if pnl < 0 else 0,
                    },
                },
            )

            await log(
                user_email=bot["user_email"],
                strategy=bot["strategy"],
                scanner=bot.get("scanner"),
                bot_pair=position_symbol,
                action="sell",
                side="sell",
                price=avg_price,
                quantity=qty,
                pnl=pnl,
                order_id=order_id,
                message=f"SELL executed: {signal.get('reason', '')} | Net PnL: {pnl:.4f} USDT ({pnl_percent:.2f}%)".strip(),
            )

            logger.info(f"Bot {position_symbol} - SELL executed at {current_price}, PnL: {pnl:.2f} USDT")
            return

        # Any unexpected action: log it once (rare)
        await set_runtime_status(
            bot,
            message=f"Unhandled signal action: {signal.get('action')}",
            stage="info",
            bot_pair=bot_pair,
        )

    except Exception as e:
        logger.error(f"Error processing bot {bot.get('trading_pair')}: {str(e)}")

        err_filter = {"_id": bot.get("_id")} if bot.get("_id") is not None else {"user_email": bot["user_email"], "strategy": bot["strategy"], "scanner": bot.get("scanner")}
        await db.bots.update_one(
            err_filter,
            {"$set": {"status": BotStatus.ERROR.value, "error_message": str(e)}},
        )

        # Also log the error for the UI
        try:
            await log(
                user_email=bot["user_email"],
                strategy=bot.get("strategy"),
                scanner=bot.get("scanner"),
                bot_pair=bot.get("trading_pair"),
                action="error",
                side="none",
                message=f"Worker error: {str(e)}",
            )
        except Exception:
            pass


async def run_bot_cycle():
    # Include _id so we can persist logs and updates unambiguously per bot.
    running_bots = await db.bots.find({"status": BotStatus.RUNNING.value}).to_list(100)
    logger.info(f"Processing {len(running_bots)} active bots")

    for bot in running_bots:
        await process_bot(bot)


async def worker_loop(poll_seconds: int = 60):
    """
    Runs forever inside ONE event loop.
    This eliminates 'Event loop is closed' issues caused by creating/closing loops repeatedly.
    """
    logger.info(f"Worker loop started (poll_seconds={poll_seconds})")
    while True:
        try:
            await run_bot_cycle()
        except Exception as e:
            logger.error(f"Error in bot cycle: {str(e)}")
        await asyncio.sleep(poll_seconds)


def start_worker():
    """
    Entry point called from server.py thread.
    Create exactly one event loop and keep it alive.
    """
    logger.info("Starting bot worker (async loop)...")
    asyncio.run(worker_loop(60))