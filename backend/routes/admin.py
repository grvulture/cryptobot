from fastapi import APIRouter, HTTPException, status, Depends
from models import User, UserRole, BotConfig, SubscriptionPlan, BotStatus
from routes.auth import get_current_user
from database import get_database
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

async def get_admin_user(current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user

@router.get("/users")
async def list_users(admin: User = Depends(get_admin_user)):
    db = await get_database()
    users = await db.users.find({}, {"_id": 0, "hashed_password": 0, "kucoin_api_key": 0, "kucoin_api_secret": 0, "kucoin_api_passphrase": 0}).to_list(1000)
    
    user_list = []
    for user in users:
        if isinstance(user.get('created_at'), str):
            user['created_at'] = datetime.fromisoformat(user['created_at'])
        
        bot_count = await db.bots.count_documents({"user_email": user['email']})
        active_bots = await db.bots.count_documents({"user_email": user['email'], "status": BotStatus.RUNNING.value})
        
        user_list.append({
            **user,
            "total_bots": bot_count,
            "active_bots": active_bots
        })
    
    return user_list

@router.get("/bots/all")
async def list_all_bots(admin: User = Depends(get_admin_user)):
    db = await get_database()
    bots = await db.bots.find({}, {"_id": 0}).to_list(1000)
    
    for bot in bots:
        if isinstance(bot.get('created_at'), str):
            bot['created_at'] = datetime.fromisoformat(bot['created_at'])
        if isinstance(bot.get('started_at'), str):
            bot['started_at'] = datetime.fromisoformat(bot['started_at'])
        if isinstance(bot.get('stopped_at'), str):
            bot['stopped_at'] = datetime.fromisoformat(bot['stopped_at'])
    
    return bots

@router.get("/metrics")
async def get_metrics(admin: User = Depends(get_admin_user)):
    db = await get_database()
    
    total_users = await db.users.count_documents({})
    free_users = await db.users.count_documents({"subscription_plan": SubscriptionPlan.FREE.value})
    standard_users = await db.users.count_documents({"subscription_plan": SubscriptionPlan.STANDARD.value})
    pro_users = await db.users.count_documents({"subscription_plan": SubscriptionPlan.PRO.value})
    elite_users = await db.users.count_documents({"subscription_plan": SubscriptionPlan.ELITE.value})
    
    total_bots = await db.bots.count_documents({})
    active_bots = await db.bots.count_documents({"status": BotStatus.RUNNING.value})
    
    total_trades = await db.trade_logs.count_documents({})
    
    # Calculate MRR (Monthly Recurring Revenue)
    mrr = (standard_users * 49) + (pro_users * 149)
    
    # Get recent sign ups (last 7 days)
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent_signups = await db.users.count_documents({
        "created_at": {"$gte": seven_days_ago.isoformat()}
    })
    
    return {
        "total_users": total_users,
        "user_breakdown": {
            "free": free_users,
            "standard": standard_users,
            "pro": pro_users,
            "elite": elite_users
        },
        "total_bots": total_bots,
        "active_bots": active_bots,
        "total_trades": total_trades,
        "mrr": mrr,
        "recent_signups": recent_signups
    }

@router.post("/users/{email}/plan")
async def update_user_plan(email: str, plan: SubscriptionPlan, admin: User = Depends(get_admin_user)):
    db = await get_database()
    
    result = await db.users.update_one(
        {"email": email},
        {
            "$set": {
                "subscription_plan": plan.value,
                "subscription_expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
            }
        }
    )
    
    if result.modified_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return {"message": f"User plan updated to {plan.value}"}

@router.post("/bots/{user_email}/{strategy}/{pair}/force-stop")
async def force_stop_bot(user_email: str, strategy: str, pair: str, admin: User = Depends(get_admin_user)):
    db = await get_database()
    
    result = await db.bots.update_one(
        {"user_email": user_email, "strategy": strategy, "trading_pair": pair},
        {
            "$set": {
                "status": BotStatus.STOPPED.value,
                "stopped_at": datetime.now(timezone.utc).isoformat()
            }
        }
    )
    
    if result.modified_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bot not found"
        )
    
    return {"message": "Bot force-stopped successfully"}