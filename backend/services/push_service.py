import aiohttp
import logging
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)


EXPO_PUSH_ENDPOINT = "https://exp.host/--/api/v2/push/send"


async def send_expo_push(
    *,
    expo_tokens: Iterable[str],
    title: str,
    body: str,
    data: Optional[Dict[str, Any]] = None,
) -> None:
    """Send a push notification via Expo's Push API.

    Notes:
    - This relies on Expo push tokens (ExponentPushToken[...]).
    - In production, you may want to batch, handle receipts, and prune invalid tokens.
    """
    tokens: List[str] = [t for t in expo_tokens if t and isinstance(t, str)]
    if not tokens:
        return

    messages = [
        {
            "to": t,
            "title": title,
            "body": body,
            "data": data or {},
        }
        for t in tokens
    ]

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.post(EXPO_PUSH_ENDPOINT, json=messages) as resp:
                if resp.status >= 400:
                    txt = await resp.text()
                    logger.warning(f"Expo push failed: HTTP {resp.status} {txt}")
    except Exception as e:
        logger.warning(f"Expo push send error: {e}")
