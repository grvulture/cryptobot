from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, Literal

from database import get_database
from models import User
from routes.auth import get_current_user


router = APIRouter()


class QuietHoursPrefs(BaseModel):
    enabled: bool = True
    # Local device time, 24h "HH:MM"
    start: str = "22:00"
    end: str = "07:00"
    # How queued notifications are delivered after quiet hours
    queue_delivery: Literal["individual","summary","period_summary"] = "summary"
    # IANA timezone name from device, e.g. "Europe/Stockholm", "America/New_York"
    timezone: Optional[str] = None


class DigestPrefs(BaseModel):
    enabled: bool = True
    frequency: Literal["daily", "weekly"] = "daily"
    # Local device time "HH:MM"
    send_time: str = "09:00"


class NotificationPrefs(BaseModel):
    trade_events: bool = True
    error_events: bool = True
    digest: DigestPrefs = Field(default_factory=DigestPrefs)
    quiet_hours: QuietHoursPrefs = Field(default_factory=QuietHoursPrefs)


class PushTokenRegister(BaseModel):
    expo_push_token: str
    device: Optional[Dict[str, Any]] = None
    # Optional on registration; stored and used for quiet-hours evaluation and digests
    timezone: Optional[str] = None
    prefs: Optional[NotificationPrefs] = None


def _sanitize_time_hhmm(val: str, default: str) -> str:
    try:
        if not isinstance(val, str):
            return default
        val = val.strip()
        if len(val) != 5 or val[2] != ":":
            return default
        hh = int(val[0:2])
        mm = int(val[3:5])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    except Exception:
        pass
    return default


def _normalize_prefs(prefs: Optional[Dict[str, Any]], timezone: Optional[str]) -> Dict[str, Any]:
    # Use safe defaults and sanitize times.
    base: Dict[str, Any] = NotificationPrefs().model_dump()
    if not isinstance(prefs, dict):
        # Inject timezone if provided
        if timezone:
            base["quiet_hours"]["timezone"] = timezone
        return base

    # trade/error
    if "trade_events" in prefs:
        base["trade_events"] = bool(prefs.get("trade_events"))
    if "error_events" in prefs:
        base["error_events"] = bool(prefs.get("error_events"))

    # digest
    digest = prefs.get("digest") if isinstance(prefs.get("digest"), dict) else {}
    if isinstance(digest, dict):
        if "enabled" in digest:
            base["digest"]["enabled"] = bool(digest.get("enabled"))
        freq = digest.get("frequency")
        if freq in ("daily", "weekly"):
            base["digest"]["frequency"] = freq
        if "send_time" in digest:
            base["digest"]["send_time"] = _sanitize_time_hhmm(str(digest.get("send_time")), base["digest"]["send_time"])

    # quiet hours
    qh = prefs.get("quiet_hours") if isinstance(prefs.get("quiet_hours"), dict) else {}
    if isinstance(qh, dict):
        if "enabled" in qh:
            base["quiet_hours"]["enabled"] = bool(qh.get("enabled"))
        if "start" in qh:
            base["quiet_hours"]["start"] = _sanitize_time_hhmm(str(qh.get("start")), base["quiet_hours"]["start"])
        if "end" in qh:
            base["quiet_hours"]["end"] = _sanitize_time_hhmm(str(qh.get("end")), base["quiet_hours"]["end"])
        if "queue_delivery" in qh and qh.get("queue_delivery") in ("individual","summary","period_summary"):
            base["quiet_hours"]["queue_delivery"] = qh.get("queue_delivery")
        tz = qh.get("timezone") or timezone
        if tz:
            base["quiet_hours"]["timezone"] = str(tz)

    # timezone on register can set quiet hours timezone if not set
    if timezone and not base["quiet_hours"].get("timezone"):
        base["quiet_hours"]["timezone"] = timezone

    return base


@router.post("/notifications/register")
async def register_push_token(payload: PushTokenRegister, current_user: User = Depends(get_current_user)):
    """Register (or refresh) an Expo push token for the authenticated user.

    The native mobile app calls this after login.
    """
    db = await get_database()

    token = payload.expo_push_token.strip()

    update_doc: Dict[str, Any] = {
        "$addToSet": {"expo_push_tokens": token},
        "$set": {"last_push_device": payload.device},
    }

    if payload.timezone:
        update_doc["$set"]["device_timezone"] = payload.timezone

    if payload.prefs is not None:
        update_doc["$set"]["notification_prefs"] = _normalize_prefs(payload.prefs.model_dump(), payload.timezone)

    # Store a small set per user to support multiple devices.
    await db.users.update_one(
        {"email": current_user.email},
        update_doc,
        upsert=False,
    )

    return {"ok": True}


@router.get("/notifications/prefs")
async def get_notification_prefs(current_user: User = Depends(get_current_user)):
    db = await get_database()
    u = await db.users.find_one({"email": current_user.email}, {"_id": 0, "notification_prefs": 1, "device_timezone": 1})
    prefs = (u or {}).get("notification_prefs")
    tz = (u or {}).get("device_timezone")
    if not isinstance(prefs, dict):
        prefs = _normalize_prefs(None, tz)
        await db.users.update_one({"email": current_user.email}, {"$set": {"notification_prefs": prefs}}, upsert=False)
    return {"prefs": prefs}


class UpdatePrefsRequest(BaseModel):
    prefs: NotificationPrefs
    timezone: Optional[str] = None


@router.put("/notifications/prefs")
async def update_notification_prefs(payload: UpdatePrefsRequest, current_user: User = Depends(get_current_user)):
    db = await get_database()
    normalized = _normalize_prefs(payload.prefs.model_dump(), payload.timezone)
    set_doc: Dict[str, Any] = {"notification_prefs": normalized}
    if payload.timezone:
        set_doc["device_timezone"] = payload.timezone
        # keep quiet-hours timezone in sync unless user explicitly set something else
        try:
            if isinstance(normalized.get("quiet_hours"), dict):
                normalized["quiet_hours"]["timezone"] = payload.timezone
        except Exception:
            pass

    await db.users.update_one({"email": current_user.email}, {"$set": set_doc}, upsert=False)
    return {"ok": True, "prefs": normalized}
