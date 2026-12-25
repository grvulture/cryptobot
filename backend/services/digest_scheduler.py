from __future__ import annotations

import asyncio
from datetime import datetime, timezone, time
from typing import Any, Dict, List, Optional, Tuple

from services.push_service import send_expo_push
from services.notification_policy import is_within_quiet_hours, local_now


def _parse_hhmm(val: str, default: time) -> time:
    try:
        if not isinstance(val, str):
            return default
        val = val.strip()
        hh = int(val[0:2])
        mm = int(val[3:5])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return time(hh, mm)
    except Exception:
        pass
    return default


def _compute_user_digest(bots: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_pnl = 0.0
    total_wins = 0
    total_losses = 0
    total_trades = 0

    best = None
    worst = None

    for b in bots:
        pnl = float(b.get("realized_pnl") or 0.0)
        wins = int(b.get("winning_trades") or 0)
        losses = int(b.get("losing_trades") or 0)
        trades = wins + losses

        total_pnl += pnl
        total_wins += wins
        total_losses += losses
        total_trades += trades

        entry = {
            "bot_id": str(b.get("_id")) if b.get("_id") is not None else None,
            "name": b.get("name") or b.get("strategy") or "Bot",
            "strategy": b.get("strategy"),
            "scanner": b.get("scanner"),
            "pnl": pnl,
            "trades": trades,
        }
        if best is None or pnl > float(best.get("pnl") or 0.0):
            best = entry
        if worst is None or pnl < float(worst.get("pnl") or 0.0):
            worst = entry

    win_rate = (total_wins / total_trades) * 100.0 if total_trades > 0 else 0.0
    return {
        "total_pnl": total_pnl,
        "win_rate": win_rate,
        "trades": total_trades,
        "best": best,
        "worst": worst,
    }


async def _send_digest_for_user(db, user: Dict[str, Any], *, now_utc: datetime, kind: str) -> None:
    email = user.get("email")
    if not email:
        return

    tokens = user.get("expo_push_tokens") or []
    if isinstance(tokens, str):
        tokens = [tokens]
    if not tokens:
        return

    bots = await db.bots.find({"user_email": email}).to_list(500)
    summary = _compute_user_digest(bots)

    title = "Daily digest" if kind == "daily" else "Weekly digest"
    body = (
        f"PnL: {summary['total_pnl']:.2f} USDT | "
        f"Win rate: {summary['win_rate']:.1f}% | "
        f"Trades: {summary['trades']}"
    )

    best = summary.get("best") or {}
    worst = summary.get("worst") or {}
    if best.get("bot_id"):
        body += f" | Best: {best.get('name')} ({float(best.get('pnl') or 0.0):.2f})"
    if worst.get("bot_id"):
        body += f" | Worst: {worst.get('name')} ({float(worst.get('pnl') or 0.0):.2f})"

    await send_expo_push(
        expo_tokens=tokens,
        title=title,
        body=body,
        data={
            "type": "digest",
            "kind": kind,
            "url": "crybo://dashboard",
            "summary": {
                "total_pnl": summary["total_pnl"],
                "win_rate": summary["win_rate"],
                "trades": summary["trades"],
                "best_bot_id": (best or {}).get("bot_id"),
                "worst_bot_id": (worst or {}).get("bot_id"),
            },
        },
    )

    # Mark sent
    if kind == "daily":
        await db.users.update_one({"email": email}, {"$set": {"digest_last_sent_daily": now_utc.isoformat()}}, upsert=False)
    else:
        await db.users.update_one({"email": email}, {"$set": {"digest_last_sent_weekly": now_utc.isoformat()}}, upsert=False)


def _already_sent_for_period(user: Dict[str, Any], *, now_local: datetime, kind: str) -> bool:
    key = "digest_last_sent_daily" if kind == "daily" else "digest_last_sent_weekly"
    last_iso = user.get(key)
    if not last_iso:
        return False
    try:
        last_dt = datetime.fromisoformat(str(last_iso).replace("Z", "+00:00"))
        # Compare in the same local timezone context for the period boundary
        last_local = last_dt.astimezone(now_local.tzinfo) if now_local.tzinfo else last_dt
        if kind == "daily":
            return last_local.date() == now_local.date()
        # weekly: ISO week
        return last_local.isocalendar()[:2] == now_local.isocalendar()[:2]
    except Exception:
        return False


async def digest_loop(db, poll_seconds: int = 300) -> None:
    """Periodic digest sender.

    Runs inside the API process. For larger deployments you may want this in a separate worker.
    """
    while True:
        try:
            now_utc = datetime.now(timezone.utc)
            users = await db.users.find(
                {"expo_push_tokens": {"$exists": True, "$ne": []}},
                {"_id": 0, "email": 1, "expo_push_tokens": 1, "notification_prefs": 1, "device_timezone": 1, "digest_last_sent_daily": 1, "digest_last_sent_weekly": 1},
            ).to_list(2000)

            for u in users:
                prefs = u.get("notification_prefs") or {}
                digest = (prefs.get("digest") or {}) if isinstance(prefs, dict) else {}
                if not isinstance(digest, dict) or digest.get("enabled") is False:
                    continue

                kind = str(digest.get("frequency") or "daily").lower()
                if kind not in ("daily", "weekly"):
                    kind = "daily"

                # Evaluate time in user's timezone (device-local)
                qh = (prefs.get("quiet_hours") or {}) if isinstance(prefs, dict) else {}
                tz_name = None
                if isinstance(qh, dict) and qh.get("timezone"):
                    tz_name = str(qh.get("timezone"))
                elif u.get("device_timezone"):
                    tz_name = str(u.get("device_timezone"))

                now_local = local_now(now_utc, tz_name)

                # weekly: send on Monday by default (ISO weekday 1)
                if kind == "weekly" and now_local.isoweekday() != 1:
                    continue

                send_t = _parse_hhmm(str(digest.get("send_time") or "09:00"), time(9, 0))
                # due when local time >= send_time
                if now_local.time().replace(tzinfo=None) < send_t:
                    continue

                if _already_sent_for_period(u, now_local=now_local, kind=kind):
                    continue

                # Respect quiet hours: if we are currently within quiet hours, skip and we'll retry later.
                if is_within_quiet_hours(prefs, now_utc):
                    continue

                await _send_digest_for_user(db, u, now_utc=now_utc, kind=kind)

        except Exception:
            # Best-effort; never crash the API
            pass

        await asyncio.sleep(poll_seconds)


def start_digest_task(db):
    return asyncio.create_task(digest_loop(db))
