from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

"""MongoDB connection helper used by the FastAPI routes.

Keep this consistent with server.py and worker/bot_worker.py.

Previously this module used MONGO_URL while server/worker used MONGO_URI,
which can result in the API reading from a different MongoDB than the worker
is writing to ("missing logs" / inconsistent state).
"""

mongo_url = os.environ.get('MONGO_URI') or os.environ.get('MONGO_URL')
if not mongo_url:
    raise KeyError("Missing MongoDB connection string: set MONGO_URI (preferred) or MONGO_URL")

client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

async def get_database():
    return db