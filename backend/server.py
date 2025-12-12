from fastapi import FastAPI, APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from routes import auth, bots, api_keys, admin, subscription, websocket
from worker import bot_worker
import threading

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

@asynccontextmanager
async def lifespan(app: FastAPI):
    worker_thread = threading.Thread(target=bot_worker.start_worker, daemon=True)
    worker_thread.start()
    logging.info("Bot worker started")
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

@api_router.get("/")
async def root():
    return {"message": "CryptoBot SaaS API", "version": "1.0.0"}

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)