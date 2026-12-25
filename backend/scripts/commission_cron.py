#!/usr/bin/env python3
"""Trigger monthly commission invoicing.

This script is intended to be called by cron (or any scheduler).
It authenticates as an ADMIN user (via /auth/login) and calls:
  POST /subscription/commission/run-monthly

Environment variables:
  CRON_BASE_URL           Base URL of the backend (default: http://127.0.0.1:8000)
  CRON_ADMIN_EMAIL        Admin email (required unless CRON_ADMIN_TOKEN is set)
  CRON_ADMIN_PASSWORD     Admin password (required unless CRON_ADMIN_TOKEN is set)
  CRON_ADMIN_TOKEN        Bearer token (optional; if set, login is skipped)
  CRON_TIMEOUT_SECONDS    HTTP timeout (default: 30)

Exit codes:
  0 success
  2 configuration error
  3 login failed
  4 invoicing call failed
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict

import requests


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def main() -> int:
    base_url = (_env("CRON_BASE_URL", "http://127.0.0.1:8000") or "").rstrip("/")
    timeout = int(_env("CRON_TIMEOUT_SECONDS", "30") or "30")

    token = _env("CRON_ADMIN_TOKEN")
    if not token:
        email = _env("CRON_ADMIN_EMAIL")
        password = _env("CRON_ADMIN_PASSWORD")
        if not email or not password:
            print("Missing CRON_ADMIN_EMAIL/CRON_ADMIN_PASSWORD (or CRON_ADMIN_TOKEN).", file=sys.stderr)
            return 2

        login_url = f"{base_url}/auth/login"
        try:
            r = requests.post(login_url, json={"email": email, "password": password}, timeout=timeout)
        except Exception as e:
            print(f"Login request failed: {e}", file=sys.stderr)
            return 3

        if r.status_code != 200:
            print(f"Login failed ({r.status_code}): {r.text}", file=sys.stderr)
            return 3

        data: Dict[str, Any] = r.json()
        token = data.get("access_token")
        if not token:
            print("Login response missing access_token.", file=sys.stderr)
            return 3

    run_url = f"{base_url}/subscription/commission/run-monthly"
    headers = {"Authorization": f"Bearer {token}"}

    try:
        r = requests.post(run_url, headers=headers, timeout=timeout)
    except Exception as e:
        print(f"Invoicing request failed: {e}", file=sys.stderr)
        return 4

    if r.status_code != 200:
        print(f"Invoicing failed ({r.status_code}): {r.text}", file=sys.stderr)
        return 4

    payload = r.json()
    users_invoiced = payload.get("users_invoiced")
    total_amount = payload.get("total_amount")
    print(f"OK: users_invoiced={users_invoiced} total_amount={total_amount}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
