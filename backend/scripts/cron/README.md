# Monthly Commission Invoicing (Cron)

The backend exposes an ADMIN-only endpoint:

- `POST /subscription/commission/run-monthly`

To trigger it automatically each month, use `scripts/commission_cron.py` from a cron job.

## 1) Preconditions

- You have at least one **ADMIN** user in MongoDB.
- The cron host can reach the backend at `CRON_BASE_URL`.
- Stripe env vars (`STRIPE_SECRET_KEY`, etc.) are set for the backend service.

## 2) Environment variables

The script supports either admin credentials or a bearer token:

- `CRON_BASE_URL` (default: `http://127.0.0.1:8000`)
- `CRON_ADMIN_EMAIL` / `CRON_ADMIN_PASSWORD` (recommended)
- `CRON_ADMIN_TOKEN` (optional alternative)

## 3) Example crontab entry

See `scripts/cron/crontab.example`.

## 4) Docker note

If your backend runs in Docker, you can:

- Run cron on the host and point `CRON_BASE_URL` to the public backend URL, or
- Add a dedicated scheduler container that runs this script on a schedule.

The simplest operational pattern is host-level cron calling the public backend URL.
