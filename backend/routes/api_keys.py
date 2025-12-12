from fastapi import APIRouter, HTTPException, status, Depends
from models import User, APIKeyUpdate, APIKeyStatus
from routes.auth import get_current_user
from database import get_database
from encryption import encrypt_data, decrypt_data
from services.kucoin_service import KuCoinService
from datetime import datetime, timezone
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("/status", response_model=APIKeyStatus)
async def get_api_key_status(current_user: User = Depends(get_current_user)):
    has_keys = bool(current_user.kucoin_api_key)
    return APIKeyStatus(has_keys=has_keys)

@router.post("/update", response_model=APIKeyStatus)
async def update_api_keys(key_data: APIKeyUpdate, current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    try:
        kucoin = KuCoinService(
            api_key=key_data.api_key,
            api_secret=key_data.api_secret,
            api_passphrase=key_data.api_passphrase
        )
        
        balance = await kucoin.get_balance()
        if balance is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid API keys or unable to connect to KuCoin"
            )
    except Exception as e:
        logger.error(f"API key validation failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid API keys: {str(e)}"
        )
    
    encrypted_key = encrypt_data(key_data.api_key)
    encrypted_secret = encrypt_data(key_data.api_secret)
    encrypted_passphrase = encrypt_data(key_data.api_passphrase)
    
    await db.users.update_one(
        {"email": current_user.email},
        {
            "$set": {
                "kucoin_api_key": encrypted_key,
                "kucoin_api_secret": encrypted_secret,
                "kucoin_api_passphrase": encrypted_passphrase
            }
        }
    )
    
    return APIKeyStatus(
        has_keys=True,
        is_valid=True,
        last_checked=datetime.now(timezone.utc)
    )

@router.delete("/remove")
async def remove_api_keys(current_user: User = Depends(get_current_user)):
    db = await get_database()
    
    await db.users.update_one(
        {"email": current_user.email},
        {
            "$unset": {
                "kucoin_api_key": "",
                "kucoin_api_secret": "",
                "kucoin_api_passphrase": ""
            }
        }
    )
    
    return {"message": "API keys removed successfully"}