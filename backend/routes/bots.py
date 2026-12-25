from fastapi import APIRouter, HTTPException, status, Depends
from models import User, BotConfig, BotCreate, BotResponse, BotStatus, StrategyType, ScannerType, SubscriptionPlan, TradeLog
from routes.auth import get_current_user
from database import get_database
from datetime import datetime, timezone
from typing import List, Any, Dict, Optional
import logging
from services.kucoin_service import KuCoinService
from encryption import decrypt_data
from pymongo.errors import DuplicateKeyError
from bson import ObjectId
import hashlib
import json

router = APIRouter()

def _ensure_not_commission_blocked(current_user: User):
    if bool(getattr(current_user, "commission_blocked", False)):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Commission invoice overdue. Bots are paused until payment is completed.",
        )

logger = logging.getLogger(__name__)


def _stable_json_dumps(obj: Any) -> str:
    """Stable serialization for hashing (sorted keys, no whitespace)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _compute_config_fingerprint(*, user_email: str, strategy: StrategyType, scanner: ScannerType,
                                allocation_amount: float, params: Dict[str, Any]) -> str:
    """Compute a fingerprint for the bot's effective trading behavior.

    Any field included here becomes part of the 'exact duplicate' definition.
    """
    # Remove ephemeral / UI-only keys if present.
    cleaned_params = dict(params or {})
    for k in ("created_at", "started_at", "stopped_at", "status", "runtime_status", "last_status_at"):
        cleaned_params.pop(k, None)

    payload = {
        "user_email": user_email,
        "strategy": strategy.value,
        "scanner": scanner.value,
        "allocation_amount": float(allocation_amount or 0.0),
        "params": cleaned_params,
    }
    raw = _stable_json_dumps(payload).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def _normalize_plan(plan: SubscriptionPlan) -> SubscriptionPlan:
    """Map legacy plan values to the current tiers."""
    # Older DB values used "free". The product now calls this tier "starter".
    if plan == SubscriptionPlan.FREE:
        return SubscriptionPlan.STARTER
    return plan


STRATEGY_LIMITS = {
    # 1) Starter (Free / Trial) – commission-only
    SubscriptionPlan.STARTER: {
        "max_bots": 1,
        "allowed_strategies": [StrategyType.RSI_SCALPING],
        "allowed_scanners": [
            ScannerType.AUTO,ScannerType.RANGE_BOUND_LOW_TREND],
        "max_allocation": 100.0,
    },

    # 2) Entry
    SubscriptionPlan.ENTRY: {
        "max_bots": 2,
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.MA_CROSSOVER],
        "allowed_scanners": [
            ScannerType.AUTO,ScannerType.AUTO,
            ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_MOVERS],
        "max_allocation": 250.0,
    },

    # 3) Performance-Only (highlighted)
    SubscriptionPlan.PERFORMANCE_ONLY: {
        "max_bots": 2,
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.MA_CROSSOVER, StrategyType.BREAKOUT_MOMENTUM],
        "allowed_scanners": [
            ScannerType.AUTO,ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_MOVERS, ScannerType.BREAKOUT_WATCH],
        "max_allocation": 500.0,
    },

    # 4) Standard (Most Popular)
    SubscriptionPlan.STANDARD: {
        "max_bots": 4,
        "allowed_strategies": [
            StrategyType.RSI_SCALPING,
            StrategyType.MA_CROSSOVER,
            StrategyType.BREAKOUT_MOMENTUM,
            StrategyType.ADAPTIVE_ORCHESTRATOR,
            StrategyType.GRID_TRADING,
        ],
        "allowed_scanners": [
            ScannerType.AUTO,
            ScannerType.RANGE_BOUND_LOW_TREND,
            ScannerType.TOP_MOVERS,
            ScannerType.BREAKOUT_WATCH,
            ScannerType.TOP_VOLUME,
        ],
        "max_allocation": 1000.0,
    },

    # 5) Professional (Bronze / Silver / Gold badge tiers)
    SubscriptionPlan.PROFESSIONAL: {
        "max_bots": 10,
        "allowed_strategies": [
            StrategyType.RSI_SCALPING,
            StrategyType.MA_CROSSOVER,
            StrategyType.BREAKOUT_MOMENTUM,
            StrategyType.ADAPTIVE_ORCHESTRATOR,
            StrategyType.GRID_TRADING,
            StrategyType.BOLLINGER_BANDS,
            # Event-driven (Gold badge tier in the product UI)
            StrategyType.NEW_LISTING_MOMENTUM,
        ],
        "allowed_scanners": [
            ScannerType.AUTO,
            ScannerType.RANGE_BOUND_LOW_TREND,
            ScannerType.TOP_MOVERS,
            ScannerType.BREAKOUT_WATCH,
            ScannerType.TOP_VOLUME,
            # Volatility Contraction is Silver/Gold in the product UI.
            # Backend currently enforces at plan-level only.
            ScannerType.VOLATILITY_CONTRACTION,
            # Locked scanner when an event-driven strategy is selected.
            ScannerType.EVENT_DETECTION,
        ],
        "max_allocation": 10000.0,
    },

    # 6) Elite
    SubscriptionPlan.ELITE: {
        "max_bots": 50,
        "allowed_strategies": [
            StrategyType.RSI_SCALPING,
            StrategyType.MA_CROSSOVER,
            StrategyType.BREAKOUT_MOMENTUM,
            StrategyType.ADAPTIVE_ORCHESTRATOR,
            StrategyType.GRID_TRADING,
            StrategyType.BOLLINGER_BANDS,
            # Event-driven (isolated) strategies
            StrategyType.NEW_LISTING_MOMENTUM,
            StrategyType.LISTING_EVENT_BREAKOUT,
        ],
        "allowed_scanners": [
            ScannerType.AUTO,
            ScannerType.RANGE_BOUND_LOW_TREND,
            ScannerType.TOP_MOVERS,
            ScannerType.BREAKOUT_WATCH,
            ScannerType.TOP_VOLUME,
            ScannerType.VOLATILITY_CONTRACTION,
            # Locked scanner when an event-driven strategy is selected.
            ScannerType.EVENT_DETECTION,
        ],
        "max_allocation": 100000.0,
    },
}

EVENT_STRATEGIES = {
    StrategyType.NEW_LISTING_MOMENTUM,
    StrategyType.LISTING_EVENT_BREAKOUT,
}

async def insert_activity_log(
    db,
    *,
    bot_id: Optional[str] = None,
    user_email: str,
    strategy: str,
    scanner: str,
    message: str,
    action: str = "info",
    side: str = "none",
    price: float = 0.0,
    quantity: float = 0.0,
    pnl: Optional[float] = None,
    bot_pair: Optional[str] = None,
):
    now = datetime.now(timezone.utc)
    doc: Dict[str, Any] = {
        "bot_id": bot_id,
        "bot_user_email": user_email,
        "bot_strategy": strategy,
        "bot_scanner": scanner,
        "created_at": now,
        "timestamp": now.isoformat(),
        "action": action,
        "side": side,
        "price": float(price or 0.0),
        "quantity": float(quantity or 0.0),
        "message": message,
    }
    if pnl is not None:
        doc["pnl"] = float(pnl)
    if bot_pair:
        doc["bot_pair"] = bot_pair

    await db.trade_logs.insert_one(doc)

    # Prevent unbounded growth: keep only the newest N logs per bot.
    # Uses an aggregation to collect ids to delete (works well with the compound index).
    try:
        keep = 100
        # Prefer bot_id scoping if available; fall back to legacy strategy/scanner.
        flt = {"bot_user_email": user_email}
        if bot_id:
            flt["bot_id"] = bot_id
        else:
            flt["bot_strategy"] = strategy
            flt["bot_scanner"] = scanner

        cnt = await db.trade_logs.count_documents(flt)
        if cnt > keep:
            cursor = db.trade_logs.aggregate(
                [
                    {"$match": flt},
                    {"$sort": {"created_at": -1}},
                    {"$skip": int(keep)},
                    {"$project": {"_id": 1}},
                ]
            )
            ids = [d["_id"] async for d in cursor]
            if ids:
                await db.trade_logs.delete_many({"_id": {"$in": ids}})
    except Exception:
        # Never let log trimming break the primary code path.
        pass

def check_subscription_limits(user: User, bot_data: BotCreate, current_bot_count: int):
    plan = _normalize_plan(user.subscription_plan)
    limits = STRATEGY_LIMITS.get(plan)
    if not limits:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unknown subscription plan '{user.subscription_plan.value}'",
        )


def _canonicalize_for_fingerprint(obj: Any) -> Any:
    """Return a JSON-serializable, stable representation suitable for hashing."""
    if isinstance(obj, dict):
        return {str(k): _canonicalize_for_fingerprint(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (list, tuple)):
        return [_canonicalize_for_fingerprint(v) for v in obj]
    # Enums (StrategyType/ScannerType) will appear as strings by the time we call this,
    # but keep a safe fallback.
    if hasattr(obj, "value"):
        try:
            return obj.value
        except Exception:
            pass
    # Datetimes / ObjectIds are not expected here, but be defensive.
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, ObjectId):
        return str(obj)
    return obj


def compute_bot_fingerprint(*, strategy: str, scanner: str, allocation_amount: float, params: Dict[str, Any]) -> str:
    """Compute a stable fingerprint for the bot's *effective* configuration."""
    payload = {
        "strategy": str(strategy),
        "scanner": str(scanner),
        "allocation_amount": float(allocation_amount or 0.0),
        "params": _canonicalize_for_fingerprint(params or {}),
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    # Event-driven strategies must always use the locked Event Detection scanner.
    if bot_data.strategy in EVENT_STRATEGIES and bot_data.scanner != ScannerType.EVENT_DETECTION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Event-driven strategies require the 'Event Detection' scanner",
        )

    # Conversely, Event Detection is not meaningful for non-event strategies.
    if bot_data.scanner == ScannerType.EVENT_DETECTION and bot_data.strategy not in EVENT_STRATEGIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The 'Event Detection' scanner can only be used with event-driven strategies",
        )
    
    if current_bot_count >= limits["max_bots"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
        detail=f"You have reached the maximum number of bots ({limits['max_bots']}) for your {plan.value} plan"
        )
    
    if bot_data.strategy not in limits["allowed_strategies"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Strategy {bot_data.strategy.value} is not available in your {plan.value} plan"
        )
    
    if bot_data.scanner not in limits["allowed_scanners"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Scanner {bot_data.scanner.value} is not available in your {plan.value} plan"
        )
    
    if bot_data.allocation_amount > limits["max_allocation"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Allocation amount exceeds the maximum ({limits['max_allocation']} USDT) for your {plan.value} plan"
        )

@router.post("/create", response_model=BotResponse)
async def create_bot(bot_data: BotCreate, current_user: User = Depends(get_current_user)):
    if not current_user.kucoin_api_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please configure your KuCoin API keys first"
        )
    
    db = await get_database()
    
    active_bots = await db.bots.count_documents({
        "user_email": current_user.email,
        "status": {"$in": [BotStatus.RUNNING.value, BotStatus.IDLE.value]}
    })
    
    check_subscription_limits(current_user, bot_data, active_bots)
    # Normalize Adaptive (Auto): scanner must be 'auto'.
    effective_scanner = bot_data.scanner
    if bot_data.strategy == StrategyType.ADAPTIVE_ORCHESTRATOR:
        effective_scanner = ScannerType.AUTO


    # Enforce strategy/scanner compatibility (AI-assisted guardrails)
    strategy_scanner_allowlist = {
        StrategyType.ADAPTIVE_ORCHESTRATOR: [ScannerType.AUTO],
        StrategyType.RSI_SCALPING: {ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_VOLUME},
        StrategyType.GRID_TRADING: {ScannerType.RANGE_BOUND_LOW_TREND, ScannerType.TOP_VOLUME},
        StrategyType.BOLLINGER_BANDS: {ScannerType.VOLATILITY_CONTRACTION, ScannerType.BREAKOUT_WATCH},
        StrategyType.MA_CROSSOVER: {ScannerType.TOP_MOVERS, ScannerType.BREAKOUT_WATCH},
        StrategyType.BREAKOUT_MOMENTUM: {ScannerType.BREAKOUT_WATCH, ScannerType.VOLATILITY_CONTRACTION, ScannerType.TOP_MOVERS},
        # Event-driven (isolated) strategies: scanner is locked to Event Detection.
        StrategyType.NEW_LISTING_MOMENTUM: {ScannerType.EVENT_DETECTION},
        StrategyType.LISTING_EVENT_BREAKOUT: {ScannerType.EVENT_DETECTION},
    }

    allowed_scanners = strategy_scanner_allowlist.get(bot_data.strategy)
    if allowed_scanners is not None and effective_scanner not in allowed_scanners:
        # Give a short actionable error to keep the UI logic simple.
        recommended = next(iter(allowed_scanners)).value if len(allowed_scanners) == 1 else None
        hint = f" Allowed scanners: {', '.join(sorted([s.value for s in allowed_scanners]))}."
        if recommended:
            hint = f" Scanner is locked to '{recommended}'."
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid strategy/scanner combination for '{bot_data.strategy.value}'.{hint}"
        )

    # Normalize risk profile field: the frontend should send it as params.risk_profile,
    # but we defensively accept common variants and ensure it is persisted.
    params = dict(bot_data.params or {})
    # Persist risk_profile under params even if the client sent it at the top-level.
    if "risk_profile" not in params and getattr(bot_data, "risk_profile", None) is not None:
        params["risk_profile"] = bot_data.risk_profile
    if "risk_profile" not in params:
        for alt in ("riskProfile", "risk", "risk_strategy", "riskStrategy"):
            if alt in params and params[alt] is not None:
                params["risk_profile"] = params[alt]
                break
    # Optional: normalize casing to title-case if it's one of the known values
    if isinstance(params.get("risk_profile"), str):
        rp = params["risk_profile"].strip()
        if rp.lower() in ("defensive", "balanced", "aggressive"):
            params["risk_profile"] = rp.capitalize()

    config_fingerprint = _compute_config_fingerprint(
        user_email=current_user.email,
        strategy=bot_data.strategy,
        scanner=effective_scanner,
        allocation_amount=bot_data.allocation_amount,
        params=params,
    )

    bot = BotConfig(
        user_email=current_user.email,
        strategy=bot_data.strategy,
        scanner=effective_scanner,
        allocation_amount=bot_data.allocation_amount,
        params=params,
        config_fingerprint=config_fingerprint,
    )
    
    bot_dict = bot.model_dump()
    # 'id' is a UI-facing alias of MongoDB _id. Do not persist it.
    bot_dict.pop('id', None)
    bot_dict['created_at'] = bot_dict['created_at'].isoformat()
    bot_dict['status'] = bot_dict['status'].value
    bot_dict['strategy'] = bot_dict['strategy'].value
    bot_dict['scanner'] = bot_dict['scanner'].value
    
    try:
        result = await db.bots.insert_one(bot_dict)
    except DuplicateKeyError:
        # Exact duplicate: same fingerprint for this user.
        existing = await db.bots.find_one(
            {
                "user_email": current_user.email,
                "config_fingerprint": config_fingerprint,
            },
            {"_id": 1},
        )
        existing_id = str(existing.get("_id")) if existing and existing.get("_id") is not None else None
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "You already have a bot with these exact settings. Change timeframe or parameters to create a distinct bot.",
                "existing_bot_id": existing_id,
            },
        )

    bot.id = str(result.inserted_id)
    bot_dict["id"] = bot.id
    bot_dict["config_fingerprint"] = config_fingerprint

    return BotResponse(**bot.model_dump())

@router.get("/list", response_model=List[BotResponse])
async def list_bots(current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    bots = await db.bots.find({"user_email": current_user.email}).to_list(100)
    
    # Default: unknown funds status
    usdt_balance = None

    try:
        # Load user's KuCoin API keys to check USDT balance in the Trading Account
        user_record = await db.users.find_one({"email": current_user.email}, {"_id": 0})
        if user_record and user_record.get('kucoin_api_key'):
            api_key = decrypt_data(user_record['kucoin_api_key'])
            api_secret = decrypt_data(user_record['kucoin_api_secret'])
            api_passphrase = decrypt_data(user_record['kucoin_api_passphrase'])
            
            kucoin = KuCoinService(api_key, api_secret, api_passphrase)
            usdt_balance = await kucoin.get_balance("USDT")
    except Exception as e:
        logger.error(f"Failed to fetch KuCoin balance for user {current_user.email}: {str(e)}")
        usdt_balance = None

    for bot in bots:
        if bot.get('_id') is not None and not bot.get('id'):
            bot['id'] = str(bot.get('_id'))
        bot.pop('_id', None)
        if isinstance(bot.get('created_at'), str):
            bot['created_at'] = datetime.fromisoformat(bot['created_at'])
        if isinstance(bot.get('started_at'), str):
            bot['started_at'] = datetime.fromisoformat(bot['started_at'])
        if isinstance(bot.get('stopped_at'), str):
            bot['stopped_at'] = datetime.fromisoformat(bot['stopped_at'])
        
        # Attach a simple sufficiency flag used by the Dashboard UI
        if usdt_balance is not None:
            try:
                allocation = float(bot.get('allocation_amount', 0) or 0)
                bot['has_sufficient_funds'] = usdt_balance >= allocation and allocation > 0
            except (TypeError, ValueError):
                bot['has_sufficient_funds'] = None
        else:
            bot['has_sufficient_funds'] = None
    
    return [BotResponse(**bot) for bot in bots]

@router.get("/id/{bot_id}", response_model=BotResponse)
async def get_bot_detail_by_id(bot_id: str, current_user: User = Depends(get_current_user)):
    db = await get_database()

    try:
        oid = ObjectId(bot_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bot id")

    bot = await db.bots.find_one({"_id": oid, "user_email": current_user.email})
    if not bot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    bot['id'] = str(bot.get('_id'))
    bot.pop('_id', None)

    if isinstance(bot.get('created_at'), str):
        bot['created_at'] = datetime.fromisoformat(bot['created_at'])
    if isinstance(bot.get('started_at'), str):
        bot['started_at'] = datetime.fromisoformat(bot['started_at'])
    if isinstance(bot.get('stopped_at'), str):
        bot['stopped_at'] = datetime.fromisoformat(bot['stopped_at'])
    if isinstance(bot.get('last_status_at'), str):
        try:
            bot['last_status_at'] = datetime.fromisoformat(bot['last_status_at'].replace('Z', '+00:00'))
        except Exception:
            pass

    return BotResponse(**bot)


@router.post("/id/{bot_id}/start")
async def start_bot_by_id(bot_id: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    try:
        oid = ObjectId(bot_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bot id")

    bot = await db.bots.find_one({"_id": oid, "user_email": current_user.email})
    if not bot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    await db.bots.update_one(
        {"_id": oid},
        {
            "$set": {
                "status": BotStatus.RUNNING.value,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "error_message": None,
            }
        },
    )

    await insert_activity_log(
        db,
        bot_id=str(oid),
        user_email=current_user.email,
        strategy=str(bot.get("strategy")),
        scanner=str(bot.get("scanner")),
        message="Bot started",
        action="info",
        side="none",
    )

    return {"message": "Bot started successfully"}


@router.post("/id/{bot_id}/stop")
async def stop_bot_by_id(bot_id: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    try:
        oid = ObjectId(bot_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bot id")

    bot = await db.bots.find_one({"_id": oid, "user_email": current_user.email})
    if not bot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    await db.bots.update_one(
        {"_id": oid},
        {
            "$set": {
                "status": BotStatus.STOPPED.value,
                "stopped_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    )

    await insert_activity_log(
        db,
        bot_id=str(oid),
        user_email=current_user.email,
        strategy=str(bot.get("strategy")),
        scanner=str(bot.get("scanner")),
        message="Bot stopped",
        action="info",
        side="none",
    )

    return {"message": "Bot stopped successfully"}


@router.delete("/id/{bot_id}")
async def delete_bot_by_id(bot_id: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    try:
        oid = ObjectId(bot_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bot id")

    bot = await db.bots.find_one({"_id": oid, "user_email": current_user.email})
    if not bot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    result = await db.bots.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    # Clean up logs scoped to this bot id.
    await db.trade_logs.delete_many({
        "bot_user_email": current_user.email,
        "bot_id": str(oid),
    })

    return {"message": "Bot deleted successfully"}


@router.get("/id/{bot_id}/logs", response_model=List[TradeLog])
async def get_bot_logs_by_id(bot_id: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    try:
        oid = ObjectId(bot_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bot id")

    # Ensure ownership
    bot = await db.bots.find_one({"_id": oid, "user_email": current_user.email}, {"_id": 1})
    if not bot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bot not found")

    logs = await db.trade_logs.find({
        "bot_user_email": current_user.email,
        "bot_id": str(oid),
        "action": {"$in": ["buy", "sell", "error"]},
    }, {"_id": 0}).sort("created_at", -1).limit(100).to_list(100)

    if not logs:
        return []

    for log in logs:
        if isinstance(log.get('timestamp'), str):
            try:
                log['timestamp'] = datetime.fromisoformat(log['timestamp'])
            except Exception:
                pass

    return [TradeLog(**log) for log in logs]


@router.get("/{strategy}/{scanner}", response_model=BotResponse)
async def get_bot_detail(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    """Legacy route (ambiguous if multiple bots share the same strategy+scanner).

    The UI should prefer /bots/id/{bot_id}.
    """
    db = await get_database()

    bot = await db.bots.find_one({
        "user_email": current_user.email,
        "strategy": strategy,
        "scanner": scanner
    })

    if not bot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )

    if bot.get('_id') is not None and not bot.get('id'):
        bot['id'] = str(bot.get('_id'))
    bot.pop('_id', None)

    if isinstance(bot.get('created_at'), str):
        bot['created_at'] = datetime.fromisoformat(bot['created_at'])
    if isinstance(bot.get('started_at'), str):
        bot['started_at'] = datetime.fromisoformat(bot['started_at'])
    if isinstance(bot.get('stopped_at'), str):
        bot['stopped_at'] = datetime.fromisoformat(bot['stopped_at'])
    if isinstance(bot.get('last_status_at'), str):
        try:
            bot['last_status_at'] = datetime.fromisoformat(bot['last_status_at'].replace('Z', '+00:00'))
        except Exception:
            pass

    return BotResponse(**bot)

@router.post("/{strategy}/{scanner}/start")
async def start_bot(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    bot = await db.bots.find_one({
        "user_email": current_user.email,
        "strategy": strategy,
        "scanner": scanner
    })
    
    if not bot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )
    
    await db.bots.update_one(
        {"_id": bot.get("_id")},
        {
            "$set": {
                "status": BotStatus.RUNNING.value,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "error_message": None
            }
        }
    )
    
    await insert_activity_log(
        db,
        bot_id=str(bot.get("_id")) if bot.get("_id") is not None else None,
        user_email=current_user.email,
        strategy=strategy,
        scanner=scanner,
        message="Bot started",
        action="info",
        side="none",
    )

    return {"message": "Bot started successfully"}

@router.post("/{strategy}/{scanner}/stop")
async def stop_bot(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    bot = await db.bots.find_one({
        "user_email": current_user.email,
        "strategy": strategy,
        "scanner": scanner
    })
    
    if not bot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )
    
    await db.bots.update_one(
        {"_id": bot.get("_id")},
        {
            "$set": {
                "status": BotStatus.STOPPED.value,
                "stopped_at": datetime.now(timezone.utc).isoformat()
            }
        }
    )
    
    await insert_activity_log(
        db,
        bot_id=str(bot.get("_id")) if bot.get("_id") is not None else None,
        user_email=current_user.email,
        strategy=strategy,
        scanner=scanner,
        message="Bot stopped",
        action="info",
        side="none",
    )

    return {"message": "Bot stopped successfully"}

@router.delete("/{strategy}/{scanner}")
async def delete_bot(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    db = await get_database()

    # Delete the bot document owned by this user
    result = await db.bots.delete_one({
        "user_email": current_user.email,
        "strategy": strategy,
        "scanner": scanner
    })

    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )

    # Optional but nice: clean up related trade logs
    await db.trade_logs.delete_many({
        "bot_user_email": current_user.email,
        "bot_strategy": strategy,
        "bot_scanner": scanner
    })

    return {"message": "Bot deleted successfully"}

@router.get("/{strategy}/{scanner}/logs", response_model=List[TradeLog])
async def get_bot_logs(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    # Only return persisted *activity* entries. High-frequency runtime messages
    # (scan/hold/waiting indicators) are intentionally NOT stored in trade_logs.
    logs = await db.trade_logs.find({
        "bot_user_email": current_user.email,
        "bot_strategy": strategy,
        "bot_scanner": scanner,
        "action": {"$in": ["buy", "sell", "error"]}
    }, {"_id": 0}).sort("created_at", -1).limit(100).to_list(100)
    
    if not logs:
        return []

    for log in logs:
        # Support historical documents where timestamp may be stored as a string.
        if isinstance(log.get('timestamp'), str):
            try:
                log['timestamp'] = datetime.fromisoformat(log['timestamp'])
            except Exception:
                pass
    
    return [TradeLog(**log) for log in logs]