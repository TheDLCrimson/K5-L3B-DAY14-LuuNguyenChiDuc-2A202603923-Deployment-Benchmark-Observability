"""
Cost guard (criterion 8): total model spend is capped per day and per month, else 402.

1. check_budget() reserves the estimated cost before the model is called.
2. record_cost() corrects the reservation to the real cost afterwards.

Reserving first means simultaneous requests cannot all pass on the same old total.
"""
import math
from datetime import datetime, timezone

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

# USD per 1K tokens (gpt-4o-mini reference prices)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006

MICRO = 1_000_000  # money is stored as whole micro-dollars, so sums stay exact
DAY_TTL = 2 * 24 * 3600
MONTH_TTL = 35 * 24 * 3600

# (counter keys, reserved micro-dollars)
Reservation = tuple[list[str], int]

# Check both limits and add to both counters in one atomic step.
# Returns 0 when reserved, 1 if the daily limit refuses, 2 if the monthly limit refuses.
_reserve = r.register_script("""
local cost = tonumber(ARGV[1])
for i = 1, 2 do
  local spent = tonumber(redis.call('GET', KEYS[i]) or '0')
  local limit = tonumber(ARGV[1 + i])
  if spent >= limit or spent + cost > limit then
    return i
  end
end
for i = 1, 2 do
  redis.call('INCRBY', KEYS[i], cost)
  redis.call('EXPIRE', KEYS[i], ARGV[3 + i])
end
return 0
""")


def estimate_tokens(text: str) -> int:
    """Rough count for the mock model: about 4 characters per token."""
    return max(1, len(text) // 4)


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    return input_tokens / 1000 * PRICE_INPUT_PER_1K + output_tokens / 1000 * PRICE_OUTPUT_PER_1K


def _micro(usd: float) -> int:
    return math.ceil(round(usd * MICRO, 3))  # round up: never undercount


def _counter_keys() -> list[str]:
    now = datetime.now(timezone.utc)  # a new day or month means a new key, so no reset job
    return [f"cost:day:{now:%Y-%m-%d}", f"cost:month:{now:%Y-%m}"]


def check_budget(estimated_usd: float = 0.0) -> Reservation:
    """Call BEFORE the model. Reserves the estimate, or raises 402 when a budget would be exceeded."""
    keys, amount = _counter_keys(), _micro(estimated_usd)
    refused = _reserve(
        keys=keys,
        args=[amount, _micro(settings.daily_budget_usd), _micro(settings.monthly_budget_usd), DAY_TTL, MONTH_TTL],
    )
    if refused:
        period = "Daily" if refused == 1 else "Monthly"
        raise HTTPException(status_code=402, detail=f"{period} budget exceeded")
    return keys, amount


def record_cost(input_tokens: int, output_tokens: int, reservation: Reservation) -> float:
    """Call AFTER the model. Replaces the reservation with the real cost and returns that cost."""
    keys, reserved = reservation
    actual = cost_usd(input_tokens, output_tokens)
    difference = _micro(actual) - reserved
    if difference:
        with r.pipeline(transaction=True) as pipe:
            for key in keys:
                pipe.incrby(key, difference)
            pipe.execute()
    return actual
