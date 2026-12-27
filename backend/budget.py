"""Counts calls to the listings provider, and stops before the free plan runs out.

The site is public and needs no sign-in, so anyone can type in new zip codes all day.
A daily cap keeps one visitor from spending the month's allowance.

On Lambda the count has to live in DynamoDB, because each instance has its own disk.
If the table is missing there, no live calls are made at all: when Axle cannot count,
it does not spend.
"""

import json
import os
import threading
import time

import dynamo_cache

DAILY = int(os.getenv("AUTODEV_DAILY_CALLS", "80"))
MONTHLY = int(os.getenv("AUTODEV_MONTHLY_CALLS", "900"))
_ON_LAMBDA = bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
_FILE = os.path.join(os.path.dirname(__file__), ".cache", "budget.json")
_lock = threading.Lock()


def _count_on_disk(names: list) -> list:
    try:
        with open(_FILE, encoding="utf-8") as f:
            counts = json.load(f)
    except (OSError, ValueError):
        counts = {}
    counts = {name: counts.get(name, 0) + 1 for name in names}
    os.makedirs(os.path.dirname(_FILE), exist_ok=True)
    with open(_FILE, "w", encoding="utf-8") as f:
        json.dump(counts, f)
    return list(counts.values())


def spend() -> bool:
    """Count one call. False means the allowance is gone and the call must not be made."""
    names = [time.strftime("%Y-%m-%d", time.gmtime()), time.strftime("%Y-%m", time.gmtime())]
    with _lock:
        try:
            if dynamo_cache.is_enabled():
                today, month = (dynamo_cache.count(name) for name in names)
            elif _ON_LAMBDA:
                return False
            else:
                today, month = _count_on_disk(names)
        except Exception as exc:  # noqa: BLE001
            print(f"[budget] could not count, so not spending: {type(exc).__name__}", flush=True)
            return False
    if today > DAILY or month > MONTHLY:
        print(f"[budget] listings allowance spent ({today} today, {month} this month)", flush=True)
        return False
    return True
