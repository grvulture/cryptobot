import os
import sys
import logging
import threading
import asyncio
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager

# Ensure this project directory is the first import root.
# This avoids namespace-package collisions (e.g., importing a different
# "services" package from elsewhere on sys.path) which can manifest as
# missing methods on KuCoinService at runtime.
ROOT_DIR = Path(__file__).parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi import FastAPI, APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient

from routes import auth, bots, api_keys, admin, subscription, websocket, notifications
from worker import bot_worker
from services.digest_scheduler import start_digest_task
from services.notification_queue import start_pending_delivery_task

load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URI']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

WORKER_STARTED = False
DIGEST_TASK = None
PENDING_TASK = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global WORKER_STARTED
    # Ensure key indexes exist (idempotent). This keeps log queries fast
    # and supports bounded log retention.
    try:
        # New preferred index (unambiguous per-bot queries)
        await db.trade_logs.create_index(
            [("bot_user_email", 1), ("bot_id", 1), ("created_at", -1)]
        )
        # Legacy index (kept for backward compatible routes)
        await db.trade_logs.create_index(
            [("bot_user_email", 1), ("bot_strategy", 1), ("bot_scanner", 1), ("created_at", -1)]
        )
        await db.pending_notifications.create_index([("status", 1), ("deliver_after", 1)])
        # Bot identity / dedupe policy:
        # - We allow multiple bots with the same strategy+scanner as long as their
        #   effective configuration differs (e.g., timeframe, risk profile, params).
        # - We prevent accidental exact duplicates via a config fingerprint.
        #
        # Note: Older deployments used a UNIQUE index on (user_email, strategy, scanner).
        # That prevented Elite users from running multiple bots with different timeframes.
        # We try to drop that legacy index if it exists.
        try:
            await db.bots.drop_index("user_email_1_strategy_1_scanner_1")
        except Exception:
            pass

        await db.bots.create_index(
            [("user_email", 1), ("config_fingerprint", 1)],
            unique=True,
            # Allow existing historical bots without a fingerprint until they are
            # naturally updated / migrated.
            partialFilterExpression={"config_fingerprint": {"$exists": True}},
        )
    except Exception as e:
        logging.warning(f"Failed to create MongoDB indexes: {e}")

    if not WORKER_STARTED:
        worker_thread = threading.Thread(target=bot_worker.start_worker, daemon=True)
        worker_thread.start()
        WORKER_STARTED = True
        logging.info("Bot worker started")

    global DIGEST_TASK
    if DIGEST_TASK is None:
        try:
            DIGEST_TASK = start_digest_task(db)
            logging.info("Digest scheduler started")
        except Exception as e:
            logging.warning(f"Failed to start digest scheduler: {e}")

    global PENDING_TASK
    if PENDING_TASK is None:
        try:
            PENDING_TASK = start_pending_delivery_task(db)
            logging.info("Pending notification delivery started")
        except Exception as e:
            logging.warning(f"Failed to start pending delivery: {e}")
    yield
    client.close()
    logging.info("Application shutdown")

app = FastAPI(lifespan=lifespan)
api_router = APIRouter(prefix="/api")

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(bots.router, prefix="/bots", tags=["bots"])
api_router.include_router(api_keys.router, prefix="/keys", tags=["api_keys"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(subscription.router, prefix="/subscription", tags=["subscription"])
api_router.include_router(websocket.router, prefix="", tags=["websocket"])
api_router.include_router(notifications.router, prefix="", tags=["notifications"])

@api_router.get("/")
async def root():
    return {"message": "CryptoBot SaaS API", "version": "1.0.0"}

app.include_router(api_router)

# CORS: parse origins robustly. For bearer-token auth, cookies are not required,
# so we can safely disable credentials in the permissive "*" dev case.
raw_origins = os.environ.get("CORS_ORIGINS", "*")
origins = [o.strip() for o in raw_origins.split(",") if o.strip()]
if not origins:
    origins = ["*"]
allow_credentials = False if origins == ["*"] else True

app.add_middleware(
    CORSMiddleware,
    allow_credentials=allow_credentials,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["*"] ,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)