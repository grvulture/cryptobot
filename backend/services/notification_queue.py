from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from services.push_service import send_expo_push
from services.notification_policy import is_within_quiet_hours, next_quiet_hours_end, is_event_enabled

DEFAULT_QUEUE_DELIVERY = "individual"  # or "summary"


async def enqueue_notification(
    db,
    *,
    user_email: str,
    event_type: str,
    title: str,
    body: str,
    data: Optional[Dict[str, Any]],
    prefs: Dict[str, Any],
    now_utc: datetime,
) -> None:
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)

    if not is_event_enabled(prefs, event_type):
        return

    deliver_after = next_quiet_hours_end(prefs, now_utc) or now_utc

    doc = {
        "user_email": user_email,
        "event_type": event_type,
        "title": title,
        "body": body,
        "data": data or {},
        "created_at": now_utc,
        "deliver_after": deliver_after,
        "status": "pending",
    }
    try:
        await db.pending_notifications.insert_one(doc)
    except Exception:
        # best effort
        return


def _queue_delivery_mode(prefs: Dict[str, Any]) -> str:
    quiet = (prefs or {}).get("quiet_hours") or {}
    if isinstance(quiet, dict):
        mode = quiet.get("queue_delivery")
        if mode in ("individual", "summary", "period_summary"):
            return mode
    return DEFAULT_QUEUE_DELIVERY


def _format_period_summary(pending: List[Dict[str, Any]]) -> Tuple[str, str, Dict[str, Any]]:
    """Create a single notification summarizing all queued events.

    This is intended for the user preference "Batch summary per quiet period".
    We do not attempt to compute the user's exact quiet-hours window boundaries here.
    Instead, we summarize the batch that became deliverable at this moment.
    """
    count = len(pending)
    # Event-type breakdown
    by_type: Dict[str, int] = {}
    by_bot: Dict[str, int] = {}
    times: List[datetime] = []

    for p in pending:
        try:
            by_type[p.get("event_type") or "unknown"] = by_type.get(p.get("event_type") or "unknown", 0) + 1
        except Exception:
            by_type["unknown"] = by_type.get("unknown", 0) + 1

        bot_id = None
        try:
            bot_id = (p.get("data") or {}).get("bot_id") or (p.get("data") or {}).get("botId")
        except Exception:
            bot_id = None
        if bot_id:
            key = str(bot_id)
            by_bot[key] = by_bot.get(key, 0) + 1

        try:
            if isinstance(p.get("created_at"), datetime):
                times.append(p.get("created_at"))
        except Exception:
            pass

    bots_count = len(by_bot)
    # top 3 bots by events
    top_bots = sorted(by_bot.items(), key=lambda kv: kv[1], reverse=True)[:3]
    top_str = ", ".join([f"{bot}:{n}" for bot, n in top_bots])

    start = min(times).strftime("%H:%M") if times else ""
    end = max(times).strftime("%H:%M") if times else ""

    parts = []
    if by_type.get("trade"):
        parts.append(f"{by_type.get('trade')} trade")
    if by_type.get("error"):
        parts.append(f"{by_type.get('error')} error")
    if not parts:
        parts.append(f"{count} update")
    breakdown = ", ".join(parts)

    title = "Queued summary"
    # Keep body short enough for push previews
    body = f"{breakdown} across {bots_count or 0} bot(s)."
    if start and end:
        body = f"{breakdown} ({start}–{end}). {bots_count or 0} bot(s)."
    if top_str:
        body = f"{body} Top: {top_str}"

    data = {"kind": "queued_period_summary", "url": "crybo://dashboard"}
    return title, body, data


async def _deliver_for_user(db, user: Dict[str, Any], pending: List[Dict[str, Any]], now_utc: datetime) -> None:
    prefs = user.get("notification_prefs") or {}
    tokens = user.get("expo_push_tokens") or []
    if not tokens:
        # mark as dropped to avoid infinite retry
        ids = [p["_id"] for p in pending if "_id" in p]
        if ids:
            await db.pending_notifications.update_many({"_id": {"$in": ids}}, {"$set": {"status": "dropped", "delivered_at": now_utc}})
        return

    if is_within_quiet_hours(prefs, now_utc):
        return

    mode = _queue_delivery_mode(prefs)

    ids = [p["_id"] for p in pending if "_id" in p]

    if mode == "summary":
        # Group by bot_id if present, otherwise one bucket.
        buckets: Dict[str, List[Dict[str, Any]]] = {}
        for p in pending:
            bot_id = None
            try:
                bot_id = (p.get("data") or {}).get("bot_id") or (p.get("data") or {}).get("botId")
            except Exception:
                bot_id = None
            key = str(bot_id) if bot_id else "general"
            buckets.setdefault(key, []).append(p)

        for key, items in buckets.items():
            count = len(items)
            first = items[0]
            bot_id = None
            url = None
            try:
                bot_id = (first.get("data") or {}).get("bot_id") or (first.get("data") or {}).get("botId")
                url = (first.get("data") or {}).get("url")
            except Exception:
                pass
            title = "Queued updates"
            body = f"While you were in quiet hours: {count} event(s). Open to review."
            data = {"kind": "queued_summary"}
            if bot_id:
                data["bot_id"] = bot_id
                data["url"] = url or f"crybo://bot/{bot_id}"
            await send_expo_push(expo_tokens=tokens, title=title, body=body, data=data)

    elif mode == "period_summary":
        title, body, data = _format_period_summary(pending)
        await send_expo_push(expo_tokens=tokens, title=title, body=body, data=data)

    else:
        # individual: cap to prevent spam bursts
        max_flush = 50
        sent = 0
        for p in pending:
            if sent >= max_flush:
                break
            await send_expo_push(
                expo_tokens=tokens,
                title=p.get("title") or "Update",
                body=p.get("body") or "",
                data=p.get("data") or {},
            )
            sent += 1

    if ids:
        await db.pending_notifications.update_many({"_id": {"$in": ids}}, {"$set": {"status": "delivered", "delivered_at": now_utc}})


async def deliver_pending_loop(db, poll_seconds: int = 60) -> None:
    # Best-effort background loop: deliver notifications queued during quiet hours
    while True:
        try:
            now_utc = datetime.now(timezone.utc)
            # fetch pending due
            cursor = db.pending_notifications.find(
                {"status": "pending", "deliver_after": {"$lte": now_utc}},
                limit=500,
            )
            pending = await cursor.to_list(length=500)
            if pending:
                # group by user_email
                by_user: Dict[str, List[Dict[str, Any]]] = {}
                for p in pending:
                    by_user.setdefault(p.get("user_email") or "", []).append(p)

                for email, items in by_user.items():
                    if not email:
                        continue
                    user = await db.users.find_one(
                        {"email": email},
                        {"_id": 0, "email": 1, "expo_push_tokens": 1, "notification_prefs": 1},
                    )
                    if not user:
                        ids = [p["_id"] for p in items if "_id" in p]
                        if ids:
                            await db.pending_notifications.update_many({"_id": {"$in": ids}}, {"$set": {"status": "dropped", "delivered_at": now_utc}})
                        continue
                    await _deliver_for_user(db, user, items, now_utc)
        except Exception:
            pass

        await asyncio.sleep(poll_seconds)


def start_pending_delivery_task(db):
    return asyncio.create_task(deliver_pending_loop(db))
