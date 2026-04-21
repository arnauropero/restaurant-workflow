import asyncio
import structlog
from anthropic import APIStatusError, APIConnectionError, RateLimitError

logger = structlog.get_logger()

# Anthropic status codes that are safe to retry
_RETRYABLE_STATUS = {429, 500, 529}
_MAX_RETRIES = 3
_BASE_DELAY = 1.0  # seconds


async def call_with_retry(fn, *args, **kwargs):
    """
    Calls an async function and retries on transient Anthropic API errors
    using exponential backoff. Raises on the final attempt.
    """
    last_exc: Exception | None = None

    for attempt in range(_MAX_RETRIES + 1):
        try:
            return await fn(*args, **kwargs)

        except RateLimitError as exc:
            last_exc = exc
            delay = _BASE_DELAY * (2 ** attempt)
            logger.warning("rate_limited", attempt=attempt, retry_in=delay)
            await asyncio.sleep(delay)

        except APIStatusError as exc:
            if exc.status_code not in _RETRYABLE_STATUS:
                raise  # 4xx client errors are not retryable
            last_exc = exc
            delay = _BASE_DELAY * (2 ** attempt)
            logger.warning("api_error_retrying", status=exc.status_code, attempt=attempt, retry_in=delay)
            await asyncio.sleep(delay)

        except APIConnectionError as exc:
            last_exc = exc
            delay = _BASE_DELAY * (2 ** attempt)
            logger.warning("connection_error_retrying", attempt=attempt, retry_in=delay)
            await asyncio.sleep(delay)

    logger.error("all_retries_exhausted", attempts=_MAX_RETRIES + 1)
    raise last_exc
