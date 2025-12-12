from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from enum import Enum

class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"

class SubscriptionPlan(str, Enum):
    FREE = "free"
    STANDARD = "standard"
    PRO = "pro"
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

class ScannerType(str, Enum):
    TOP_VOLUME = "top_volume"
    TOP_MOVERS = "top_movers"
    NEW_LISTINGS = "new_listings"
    BREAKOUT_WATCH = "breakout_watch"

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    email: EmailStr
    hashed_password: str
    role: UserRole = UserRole.USER
    subscription_plan: SubscriptionPlan = SubscriptionPlan.FREE
    subscription_expires_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    kucoin_api_key: Optional[str] = None
    kucoin_api_secret: Optional[str] = None
    kucoin_api_passphrase: Optional[str] = None

class UserCreate(BaseModel):
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    email: EmailStr
    role: UserRole
    subscription_plan: SubscriptionPlan
    subscription_expires_at: Optional[datetime] = None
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
    
    user_email: EmailStr
    strategy: StrategyType
    scanner: ScannerType
    allocation_amount: float
    params: Dict[str, Any]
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
    strategy: StrategyType
    scanner: ScannerType
    allocation_amount: float
    params: Dict[str, Any]

class BotResponse(BaseModel):
    user_email: EmailStr
    strategy: StrategyType
    scanner: ScannerType
    allocation_amount: float
    params: Dict[str, Any]
    status: BotStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    stopped_at: Optional[datetime] = None
    realized_pnl: float
    unrealized_pnl: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    current_position: Optional[Dict[str, Any]] = None
    has_sufficient_funds: Optional[bool] = None
    error_message: Optional[str] = None

class TradeLog(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    bot_user_email: EmailStr
    bot_strategy: StrategyType
    bot_scanner: ScannerType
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