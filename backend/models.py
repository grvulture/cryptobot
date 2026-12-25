from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from enum import Enum

class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"

class SubscriptionPlan(str, Enum):
    """User tier (feature gates / limits).

    Note: Older deployments stored "free" for the trial/starter tier.
    We keep it for backwards compatibility.
    """

    FREE = "free"

    # Current product tiers
    STARTER = "starter"
    ENTRY = "entry"
    PERFORMANCE_ONLY = "performance_only"
    STANDARD = "standard"
    PROFESSIONAL = "professional"
    ELITE = "elite"

class PricingModel(str, Enum):
    """How the user pays for a tier.

    - FLAT: fixed subscription price
    - HYBRID: lower fixed price + commission on profits
    """
    FLAT = "flat"
    HYBRID = "hybrid"

    # Current product tiers (frontend)
    STARTER = "starter"
    ENTRY = "entry"
    PERFORMANCE_ONLY = "performance_only"
    STANDARD = "standard"
    PROFESSIONAL = "professional"
    ELITE = "elite"

class BotStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    STOPPED = "stopped"
    ERROR = "error"

class StrategyType(str, Enum):
    RSI_SCALPING = "rsi_scalping"
    GRID_TRADING = "grid_trading"
    BOLLINGER_BANDS = "bollinger_bands"
    MA_CROSSOVER = "ma_crossover"
    BREAKOUT_MOMENTUM = "breakout_momentum"
    ADAPTIVE_ORCHESTRATOR = "adaptive_orchestrator"
    # Event-driven (isolated) strategies
    NEW_LISTING_MOMENTUM = "new_listing_momentum"
    LISTING_EVENT_BREAKOUT = "listing_event_breakout"

class ScannerType(str, Enum):
    AUTO = "auto"
    TOP_VOLUME = "top_volume"
    TOP_MOVERS = "top_movers"
    # Deprecated (kept for backwards compatibility with existing bots)
    NEW_LISTINGS = "new_listings"
    BREAKOUT_WATCH = "breakout_watch"
    RANGE_BOUND_LOW_TREND = "range_bound_low_trend"
    VOLATILITY_CONTRACTION = "volatility_contraction"
    # Event-driven scanner (locked when an event-driven strategy is selected)
    EVENT_DETECTION = "event_detection"

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    email: EmailStr
    hashed_password: str
    role: UserRole = UserRole.USER
    # Default new users to STARTER (commission-only free tier).
    # FREE remains for backwards compatibility with older DB values.
    subscription_plan: SubscriptionPlan = SubscriptionPlan.STARTER
    subscription_expires_at: Optional[datetime] = None
    trial_used: bool = False
    trial_started_at: Optional[datetime] = None
    trial_ends_at: Optional[datetime] = None
    stripe_customer_id: Optional[str] = None
    stripe_subscription_id: Optional[str] = None
    pricing_model: PricingModel = PricingModel.HYBRID
    commission_rate: float = 0.15
    commission_accrued: float = 0.0
    commission_due: float = 0.0
    commission_invoice_id: Optional[str] = None
    commission_invoice_status: Optional[str] = None
    commission_invoice_due_at: Optional[datetime] = None
    commission_blocked: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    kucoin_api_key: Optional[str] = None
    kucoin_api_secret: Optional[str] = None
    kucoin_api_passphrase: Optional[str] = None

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    pricing_model: Optional[PricingModel] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    email: EmailStr
    role: UserRole
    subscription_plan: SubscriptionPlan
    pricing_model: PricingModel = PricingModel.HYBRID
    commission_rate: float = 0.0
    commission_due: float = 0.0
    commission_invoice_due_at: Optional[datetime] = None
    commission_blocked: bool = False
    subscription_expires_at: Optional[datetime] = None
    trial_used: bool = False
    trial_started_at: Optional[datetime] = None
    trial_ends_at: Optional[datetime] = None
    created_at: datetime
    has_api_keys: bool = False

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class RSIScalpingParams(BaseModel):
    timeframe: str = "5m"
    rsi_period: int = 14
    oversold_threshold: float = 30.0
    overbought_threshold: float = 70.0
    take_profit_percent: float = 2.0
    stop_loss_percent: float = 1.5

class BotConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # Stable identifier used by the UI. This is the MongoDB _id serialized as a string.
    id: Optional[str] = None
    
    user_email: EmailStr
    strategy: StrategyType
    scanner: ScannerType
    allocation_amount: float
    params: Dict[str, Any]
    # Hash of the bot's effective configuration, used to prevent exact duplicates.
    config_fingerprint: Optional[str] = None
    status: BotStatus = BotStatus.IDLE
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: Optional[datetime] = None
    stopped_at: Optional[datetime] = None
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    current_position: Optional[Dict[str, Any]] = None
    has_sufficient_funds: Optional[bool] = None
    error_message: Optional[str] = None

class BotCreate(BaseModel):
    # Optional convenience field: if the client sends risk_profile at the top-level,
    # we still persist it under params.risk_profile.
    risk_profile: Optional[str] = None
    strategy: StrategyType
    scanner: ScannerType
    allocation_amount: float
    params: Dict[str, Any]

class BotResponse(BaseModel):
    id: Optional[str] = None
    user_email: EmailStr
    strategy: StrategyType
    scanner: ScannerType
    allocation_amount: float
    params: Dict[str, Any]
    config_fingerprint: Optional[str] = None
    status: BotStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    stopped_at: Optional[datetime] = None
    realized_pnl: float
    unrealized_pnl: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    runtime_status: Optional[Dict[str, Any]] = None
    last_status_at: Optional[datetime] = None
    current_position: Optional[Dict[str, Any]] = None
    has_sufficient_funds: Optional[bool] = None
    error_message: Optional[str] = None

class TradeLog(BaseModel):
    model_config = ConfigDict(extra="ignore")

    bot_user_email: EmailStr
    bot_strategy: StrategyType
    bot_scanner: ScannerType
    bot_pair: Optional[str] = None   # ✅ ADD THIS
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    action: str
    side: str
    price: float
    quantity: float
    order_id: Optional[str] = None
    pnl: Optional[float] = None
    message: str

class PnLSnapshot(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    bot_user_email: EmailStr
    bot_strategy: StrategyType
    bot_scanner: ScannerType
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    realized_pnl: float
    unrealized_pnl: float
    total_pnl: float

class APIKeyUpdate(BaseModel):
    api_key: str
    api_secret: str
    api_passphrase: str

class APIKeyStatus(BaseModel):
    has_keys: bool
    is_valid: Optional[bool] = None
    last_checked: Optional[datetime] = None
    error_message: Optional[str] = None