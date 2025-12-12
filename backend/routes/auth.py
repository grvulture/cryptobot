from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from models import User, UserCreate, UserLogin, TokenResponse, UserResponse, UserRole
from auth_utils import get_password_hash, verify_password, create_access_token, decode_access_token
from database import get_database
from datetime import datetime, timezone

router = APIRouter()
security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )
    
    email = payload.get("sub")
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )
    
    db = await get_database()
    user = await db.users.find_one({"email": email}, {"_id": 0})
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    return User(**user)

@router.post("/register", response_model=TokenResponse)
async def register(user_data: UserCreate):
    db = await get_database()
    
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    user = User(
        email=user_data.email,
        hashed_password=get_password_hash(user_data.password)
    )
    
    user_dict = user.model_dump()
    user_dict['created_at'] = user_dict['created_at'].isoformat()
    
    await db.users.insert_one(user_dict)
    
    access_token = create_access_token(data={"sub": user.email})
    
    user_response = UserResponse(
        email=user.email,
        role=user.role,
        subscription_plan=user.subscription_plan,
        subscription_expires_at=user.subscription_expires_at,
        created_at=user.created_at,
        has_api_keys=False
    )
    
    return TokenResponse(access_token=access_token, user=user_response)

@router.post("/login", response_model=TokenResponse)
async def login(user_data: UserLogin):
    db = await get_database()
    
    user = await db.users.find_one({"email": user_data.email}, {"_id": 0})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    user_obj = User(**user)
    
    if not verify_password(user_data.password, user_obj.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    access_token = create_access_token(data={"sub": user_obj.email})
    
    user_response = UserResponse(
        email=user_obj.email,
        role=user_obj.role,
        subscription_plan=user_obj.subscription_plan,
        subscription_expires_at=user_obj.subscription_expires_at,
        created_at=user_obj.created_at,
        has_api_keys=bool(user_obj.kucoin_api_key)
    )
    
    return TokenResponse(access_token=access_token, user=user_response)

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse(
        email=current_user.email,
        role=current_user.role,
        subscription_plan=current_user.subscription_plan,
        subscription_expires_at=current_user.subscription_expires_at,
        created_at=current_user.created_at,
        has_api_keys=bool(current_user.kucoin_api_key)
    )