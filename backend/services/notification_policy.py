from __future__ import annotations

from datetime import datetime, time, timezone, timedelta
from typing import Any, Dict, Optional

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore


def _parse_hhmm(val: str, default: time) -> time:
    try:
        if not isinstance(val, str):
            return default
        val = val.strip()
        if len(val) != 5 or val[2] != ":":
            return default
        hh = int(val[0:2])
        mm = int(val[3:5])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return time(hh, mm)
    except Exception:
        pass
    return default


def local_now(now_utc: datetime, tz_name: Optional[str]) -> datetime:
    """Convert an aware/naive UTC datetime to local time in tz_name.

    If tz_name is missing or invalid, returns now_utc unchanged.
    """
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    if tz_name and ZoneInfo is not None:
        try:
            return now_utc.astimezone(ZoneInfo(tz_name))
        except Exception:
            return now_utc
    return now_utc


def is_within_quiet_hours(prefs: Dict[str, Any], now_utc: datetime) -> bool:
    quiet = (prefs or {}).get("quiet_hours") or {}
    if not isinstance(quiet, dict):
        return False
    if quiet.get("enabled") is False:
        return False

    start_t = _parse_hhmm(str(quiet.get("start") or "22:00"), time(22, 0))
    end_t = _parse_hhmm(str(quiet.get("end") or "07:00"), time(7, 0))
    tz_name = quiet.get("timezone") or None

    ln = local_now(now_utc, tz_name)
    cur = ln.timetz().replace(tzinfo=None)  # naive for comparisons

    # Window can wrap midnight (e.g. 22:00 -> 07:00)
    if start_t <= end_t:
        return start_t <= cur < end_t
    # wraps midnight
    return cur >= start_t or cur < end_t


def next_quiet_hours_end(prefs: Dict[str, Any], now_utc: datetime) -> Optional[datetime]:
    """If now is within quiet hours, return the next end timestamp in UTC."""
    if not is_within_quiet_hours(prefs, now_utc):
        return None

    quiet = (prefs or {}).get("quiet_hours") or {}
    start_t = _parse_hhmm(str(quiet.get("start") or "22:00"), time(22, 0))
    end_t = _parse_hhmm(str(quiet.get("end") or "07:00"), time(7, 0))
    tz_name = quiet.get("timezone") or None

    ln = local_now(now_utc, tz_name)
    local_date = ln.date()
    cur = ln.timetz().replace(tzinfo=None)

    if start_t <= end_t:
        # quiet window same day
        end_local = datetime.combine(local_date, end_t)
    else:
        # wraps midnight
        if cur >= start_t:
            # end is next day at end_t
            end_local = datetime.combine(local_date + timedelta(days=1), end_t)
        else:
            # cur < end_t => end is today at end_t
            end_local = datetime.combine(local_date, end_t)

    if ZoneInfo is None or not tz_name:
        # best effort: assume local == utc if tz missing
        return end_local.replace(tzinfo=timezone.utc)

    try:
        end_local = end_local.replace(tzinfo=ZoneInfo(tz_name))
        return end_local.astimezone(timezone.utc)
    except Exception:
        return end_local.replace(tzinfo=timezone.utc)


def is_event_enabled(prefs: Dict[str, Any], event_type: str) -> bool:
    event_type = (event_type or "").lower()
    if event_type == "trade":
        return bool((prefs or {}).get("trade_events", True))
    if event_type == "error":
        return bool((prefs or {}).get("error_events", True))
    if event_type == "digest":
        return bool(((prefs or {}).get("digest") or {}).get("enabled", True))
    return True


def should_send_event_now(prefs: Dict[str, Any], event_type: str, now_utc: datetime) -> bool:
    if not is_event_enabled(prefs, event_type):
        return False
    if is_within_quiet_hours(prefs, now_utc):
        return False
    return True
