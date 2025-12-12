from fastapi import APIRouter, HTTPException, status, Depends
from models import User, BotConfig, BotCreate, BotResponse, BotStatus, StrategyType, ScannerType, SubscriptionPlan, TradeLog
from routes.auth import get_current_user
from database import get_database
from datetime import datetime, timezone
from typing import List
import logging
from services.kucoin_service import KuCoinService
from encryption import decrypt_data

router = APIRouter()
logger = logging.getLogger(__name__)

STRATEGY_LIMITS = {
    SubscriptionPlan.FREE: {
        "max_bots": 1,
        "allowed_strategies": [StrategyType.RSI_SCALPING],
        "allowed_scanners": [ScannerType.TOP_VOLUME],
        "max_allocation": 100.0
    },
    SubscriptionPlan.STANDARD: {
        "max_bots": 3,
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.GRID_TRADING],
        "allowed_scanners": [ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS],
        "max_allocation": 1000.0
    },
    SubscriptionPlan.PRO: {
        "max_bots": 10,
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.GRID_TRADING, StrategyType.BOLLINGER_BANDS],
        "allowed_scanners": [ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS, ScannerType.NEW_LISTINGS],
        "max_allocation": 10000.0
    },
    SubscriptionPlan.ELITE: {
        "max_bots": 50,
        "allowed_strategies": [StrategyType.RSI_SCALPING, StrategyType.GRID_TRADING, StrategyType.BOLLINGER_BANDS, StrategyType.MA_CROSSOVER, StrategyType.BREAKOUT_MOMENTUM],
        "allowed_scanners": [ScannerType.TOP_VOLUME, ScannerType.TOP_MOVERS, ScannerType.NEW_LISTINGS, ScannerType.BREAKOUT_WATCH],
        "max_allocation": 100000.0
    }
}

def check_subscription_limits(user: User, bot_data: BotCreate, current_bot_count: int):
    limits = STRATEGY_LIMITS[user.subscription_plan]
    
    if current_bot_count >= limits["max_bots"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You have reached the maximum number of bots ({limits['max_bots']}) for your {user.subscription_plan.value} plan"
        )
    
    if bot_data.strategy not in limits["allowed_strategies"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Strategy {bot_data.strategy.value} is not available in your {user.subscription_plan.value} plan"
        )
    
    if bot_data.scanner not in limits["allowed_scanners"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Scanner {bot_data.scanner.value} is not available in your {user.subscription_plan.value} plan"
        )
    
    if bot_data.allocation_amount > limits["max_allocation"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Allocation amount exceeds the maximum ({limits['max_allocation']} USDT) for your {user.subscription_plan.value} plan"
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
    
    bot = BotConfig(
        user_email=current_user.email,
        strategy=bot_data.strategy,
        scanner=bot_data.scanner,
        allocation_amount=bot_data.allocation_amount,
        params=bot_data.params
    )
    
    bot_dict = bot.model_dump()
    bot_dict['created_at'] = bot_dict['created_at'].isoformat()
    bot_dict['status'] = bot_dict['status'].value
    bot_dict['strategy'] = bot_dict['strategy'].value
    
    await db.bots.insert_one(bot_dict)
    
    return BotResponse(**bot.model_dump())

@router.get("/list", response_model=List[BotResponse])
async def list_bots(current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    bots = await db.bots.find({"user_email": current_user.email}, {"_id": 0}).to_list(100)
    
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

@router.get("/{strategy}/{scanner}", response_model=BotResponse)
async def get_bot_detail(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    bot = await db.bots.find_one({
        "user_email": current_user.email,
        "strategy": strategy,
        "scanner": scanner
    }, {"_id": 0})
    
    if not bot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )
    
    if isinstance(bot.get('created_at'), str):
        bot['created_at'] = datetime.fromisoformat(bot['created_at'])
    if isinstance(bot.get('started_at'), str):
        bot['started_at'] = datetime.fromisoformat(bot['started_at'])
    if isinstance(bot.get('stopped_at'), str):
        bot['stopped_at'] = datetime.fromisoformat(bot['stopped_at'])
    
    return BotResponse(**bot)

@router.post("/{strategy}/{scanner}/start")
async def start_bot(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    bot = await db.bots.find_one({
        "user_email": current_user.email,
        "strategy": strategy,
        "scanner": scanner
    }, {"_id": 0})
    
    if not bot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )
    
    await db.bots.update_one(
        {
            "user_email": current_user.email,
            "strategy": strategy,
            "scanner": scanner
        },
        {
            "$set": {
                "status": BotStatus.RUNNING.value,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "error_message": None
            }
        }
    )
    
    return {"message": "Bot started successfully"}

@router.post("/{strategy}/{scanner}/stop")
async def stop_bot(strategy: str, scanner: str, current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    bot = await db.bots.find_one({
        "user_email": current_user.email,
        "strategy": strategy,
        "scanner": scanner
    }, {"_id": 0})
    
    if not bot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )
    
    await db.bots.update_one(
        {
            "user_email": current_user.email,
            "strategy": strategy,
            "scanner": scanner
        },
        {
            "$set": {
                "status": BotStatus.STOPPED.value,
                "stopped_at": datetime.now(timezone.utc).isoformat()
            }
        }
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
    
    logs = await db.trade_logs.find({
        "bot_user_email": current_user.email,
        "bot_strategy": strategy,
        "bot_scanner": scanner
    }, {"_id": 0}).sort("timestamp", -1).limit(100).to_list(100)
    
    for log in logs:
        if isinstance(log.get('timestamp'), str):
            log['timestamp'] = datetime.fromisoformat(log['timestamp'])
    
    return [TradeLog(**log) for log in logs]