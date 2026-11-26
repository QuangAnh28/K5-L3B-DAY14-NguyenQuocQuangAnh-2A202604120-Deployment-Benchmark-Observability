from datetime import datetime, timezone

from fastapi import HTTPException
from utils.mock_llm import MOCK_RESPONSES

from .config import settings
from .redis_client import r


# The mock returns one of these strings. Estimate one token per whitespace word.
# Store integer nano-USD to avoid rounding tiny charges in Redis.
INPUT_NANO_USD = 150
OUTPUT_NANO_USD = 600
MAX_OUTPUT_TOKENS = max(len(text.split()) for group in MOCK_RESPONSES.values() for text in group)

reserve = r.register_script("""
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
if used + tonumber(ARGV[1]) > tonumber(ARGV[2]) then return 0 end
redis.call('INCRBY', KEYS[1], ARGV[1])
redis.call('EXPIRE', KEYS[1], 2764800)
return 1
""")


def reserve_budget(question: str) -> tuple[str, int]:
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    key = f"agent:budget:{period}"
    amount = len(question.split()) * INPUT_NANO_USD + MAX_OUTPUT_TOKENS * OUTPUT_NANO_USD
    limit = int(settings.monthly_budget_usd * 1_000_000_000)
    if not reserve(keys=[key], args=[amount, limit]):
        raise HTTPException(status_code=402, detail="Monthly budget exhausted")
    return key, amount


def settle_budget(key: str, reserved: int, actual: int) -> None:
    r.incrby(key, actual - reserved)
