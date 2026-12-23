"""Research-only helpers for decision-time candle logging and exit replay.

This package is intentionally NOT imported by the production worker or API.
It contains no live exchange/billing/database calls.
"""