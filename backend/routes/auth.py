from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from models import User, UserCreate, UserLogin, TokenResponse, UserResponse, UserRole, PricingModel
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
    # Enforce commission invoice grace period for HYBRID users.
    try:
        pricing_model = (user.get("pricing_model") or PricingModel.HYBRID.value)
        invoice_due_at = user.get("commission_invoice_due_at")
        invoice_status = (user.get("commission_invoice_status") or "")
        commission_due = float(user.get("commission_due") or 0.0)

        # Normalize invoice_due_at from ISO string to datetime if needed.
        if isinstance(invoice_due_at, str):
            try:
                invoice_due_at_dt = datetime.fromisoformat(invoice_due_at.replace("Z", "+00:00"))
            except Exception:
                invoice_due_at_dt = None
        else:
            invoice_due_at_dt = invoice_due_at

        now = datetime.now(timezone.utc)

        overdue = False
        if pricing_model == PricingModel.HYBRID.value and commission_due > 0 and invoice_due_at_dt:
            if now > invoice_due_at_dt and invoice_status not in ("paid", "void", "uncollectible"):
                overdue = True

        # If overdue, mark the user as blocked and stop all bots.
        if overdue and not bool(user.get("commission_blocked", False)):
            db = await get_database()
            await db.users.update_one({"email": email}, {"$set": {"commission_blocked": True}})
            await db.bots.update_many(
                {"user_email": email, "status": {"$ne": "stopped"}},
                {"$set": {"status": "stopped", "stopped_at": now.isoformat()}},
            )
            user["commission_blocked"] = True
        elif not overdue and bool(user.get("commission_blocked", False)) and commission_due <= 0:
            # Auto-unblock when there's no commission due (e.g., invoice paid).
            db = await get_database()
            await db.users.update_one({"email": email}, {"$set": {"commission_blocked": False}})
            user["commission_blocked"] = False
    except Exception:
        # Never break auth due to billing checks.
        pass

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
        hashed_password=get_password_hash(user_data.password),
        pricing_model=(user_data.pricing_model or PricingModel.HYBRID),
        commission_rate=0.15,
    )
    
    user_dict = user.model_dump()
    user_dict['created_at'] = user_dict['created_at'].isoformat()
    
    await db.users.insert_one(user_dict)
    
    access_token = create_access_token(data={"sub": user.email})
    
    user_response = UserResponse(
        email=user.email,
        role=user.role,
        subscription_plan=user.subscription_plan,
        pricing_model=getattr(user,'pricing_model', PricingModel.HYBRID),
        commission_rate=float(getattr(user,'commission_rate', 0.0) or 0.0),
        commission_due=float(getattr(user,'commission_due', 0.0) or 0.0),
        commission_invoice_due_at=getattr(user,'commission_invoice_due_at', None),
        commission_blocked=bool(getattr(user,'commission_blocked', False)),
        subscription_expires_at=user.subscription_expires_at,
        trial_used=getattr(user, 'trial_used', False),
        trial_started_at=getattr(user, 'trial_started_at', None),
        trial_ends_at=getattr(user, 'trial_ends_at', None),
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
        pricing_model=getattr(user_obj,'pricing_model', PricingModel.HYBRID),
        commission_rate=float(getattr(user_obj,'commission_rate', 0.0) or 0.0),
        commission_due=float(getattr(user_obj,'commission_due', 0.0) or 0.0),
        commission_invoice_due_at=getattr(user_obj,'commission_invoice_due_at', None),
        commission_blocked=bool(getattr(user_obj,'commission_blocked', False)),
        subscription_expires_at=user_obj.subscription_expires_at,
        trial_used=getattr(user_obj, 'trial_used', False),
        trial_started_at=getattr(user_obj, 'trial_started_at', None),
        trial_ends_at=getattr(user_obj, 'trial_ends_at', None),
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
        pricing_model=getattr(current_user,'pricing_model', PricingModel.HYBRID),
        commission_rate=float(getattr(current_user,'commission_rate', 0.0) or 0.0),
        commission_due=float(getattr(current_user,'commission_due', 0.0) or 0.0),
        commission_invoice_due_at=getattr(current_user,'commission_invoice_due_at', None),
        commission_blocked=bool(getattr(current_user,'commission_blocked', False)),
        subscription_expires_at=current_user.subscription_expires_at,
        trial_used=getattr(current_user, 'trial_used', False),
        trial_started_at=getattr(current_user, 'trial_started_at', None),
        trial_ends_at=getattr(current_user, 'trial_ends_at', None),
        created_at=current_user.created_at,
        has_api_keys=bool(current_user.kucoin_api_key)
    )