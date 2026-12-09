"""
TripMate Rehearsal — per-IP rate limiter

In-process token buckets by default. With REDIS_URL set (and the ``redis`` extra
installed), an hourly fixed window in Redis instead, so limits hold across API
processes. Applied to plan creation and rehearsal endpoints.

Limits:
- Anonymous: 30 requests per hour per IP
- Signed in: 120 requests per hour

Usage in FastAPI:
    from services.core.rate_limit import check_rate_limit, RateLimitExceeded

    @app.post("/api/plans")
    async def travel_planner(request: Request, ...):
        check_rate_limit(request, user_id=None)  # raises RateLimitExceeded
        ...
"""

import os
import time
import logging
from dataclasses import dataclass, field

logger = logging.getLogger("tripmate.rate_limit")


class RateLimitExceeded(Exception):
    """Raised when a client exceeds their rate limit."""

    def __init__(self, retry_after_seconds: int, message: str):
        self.retry_after_seconds = retry_after_seconds
        self.message = message
        super().__init__(message)


@dataclass
class _TokenBucket:
    """Simple token bucket for rate limiting."""

    max_tokens: int
    refill_rate: float  # tokens per second
    tokens: float = 0.0
    last_refill: float = field(default_factory=time.time)

    def __post_init__(self):
        self.tokens = float(self.max_tokens)

    def try_consume(self, count: int = 1) -> tuple[bool, float]:
        """
        Try to consume tokens.
        Returns (allowed, retry_after_seconds).
        """
        now = time.time()
        elapsed = now - self.last_refill
        self.last_refill = now

        # Refill tokens based on elapsed time
        self.tokens = min(self.max_tokens, self.tokens + elapsed * self.refill_rate)

        if self.tokens >= count:
            self.tokens -= count
            return True, 0.0
        else:
            # Calculate how long until enough tokens are available
            deficit = count - self.tokens
            wait_seconds = deficit / self.refill_rate
            return False, wait_seconds


# Rate limit tiers
RATE_LIMITS = {
    "anonymous": {
        "max_tokens": 30,
        "refill_rate": 30 / (60 * 60),  # 30 per hour
        "description": "30 requests per hour",
    },
    "authenticated": {
        "max_tokens": 120,
        "refill_rate": 120 / (60 * 60),  # 120 per hour
        "description": "120 requests per hour",
    },
}


class RateLimiter:
    """
    In-process rate limiter with per-key token buckets.

    Keys are typically IP addresses (anonymous) or user IDs (authenticated).
    Buckets are lazily created and periodically cleaned.
    """

    def __init__(self, max_buckets: int = 10000):
        self._buckets: dict[str, _TokenBucket] = {}
        self._max_buckets = max_buckets
        self._last_cleanup = time.time()
        self._cleanup_interval = 60 * 10  # every 10 minutes

    def check(
        self,
        key: str,
        tier: str = "anonymous",
    ) -> None:
        """
        Check if a request is allowed. Raises RateLimitExceeded if not.

        Args:
            key: Identifier (IP address or user ID)
            tier: Rate limit tier ("anonymous" or "authenticated")
        """
        self._maybe_cleanup()

        config = RATE_LIMITS.get(tier, RATE_LIMITS["anonymous"])
        bucket_key = f"{tier}:{key}"

        if bucket_key not in self._buckets:
            self._buckets[bucket_key] = _TokenBucket(
                max_tokens=config["max_tokens"],
                refill_rate=config["refill_rate"],
            )

        bucket = self._buckets[bucket_key]
        allowed, retry_after = bucket.try_consume(1)

        if not allowed:
            retry_seconds = int(retry_after) + 1
            logger.warning(
                f"rate_limit EXCEEDED key={key} tier={tier} "
                f"retry_after={retry_seconds}s"
            )
            raise RateLimitExceeded(
                retry_after_seconds=retry_seconds,
                message=(
                    f"Rate limit exceeded. You are allowed {config['description']} "
                    f"on the {tier} tier. Please try again in {retry_seconds} seconds."
                ),
            )

        logger.debug(
            f"rate_limit OK key={key} tier={tier} "
            f"remaining={bucket.tokens:.1f}/{config['max_tokens']}"
        )

    def _maybe_cleanup(self) -> None:
        """Remove stale buckets to prevent unbounded memory growth."""
        now = time.time()
        if now - self._last_cleanup < self._cleanup_interval:
            return

        self._last_cleanup = now

        # Remove buckets that have been full (inactive) for over an hour
        stale_keys = []
        for key, bucket in self._buckets.items():
            if now - bucket.last_refill > 60 * 60:
                stale_keys.append(key)

        for key in stale_keys:
            del self._buckets[key]

        if stale_keys:
            logger.info(f"rate_limit CLEANUP removed={len(stale_keys)} buckets")


class RedisRateLimiter:
    """Hourly fixed window per key, shared by every API process."""

    def __init__(self, url: str):
        import redis  # optional extra: pip install '.[redis]'

        self._r = redis.Redis.from_url(url, socket_timeout=0.5)

    def check(self, key: str, tier: str = "anonymous") -> None:
        config = RATE_LIMITS.get(tier, RATE_LIMITS["anonymous"])
        window = int(time.time() // 3600)
        rkey = f"tripmate:rl:{tier}:{key}:{window}"
        try:
            pipe = self._r.pipeline()
            pipe.incr(rkey)
            pipe.expire(rkey, 3700)
            count = pipe.execute()[0]
        except Exception as e:  # Redis down: fail open rather than refuse everyone
            logger.warning("rate_limit redis unavailable (%s); allowing request", e)
            return
        if count > config["max_tokens"]:
            retry = int(3600 - time.time() % 3600) + 1
            raise RateLimitExceeded(
                retry_after_seconds=retry,
                message=f"Rate limit exceeded. You are allowed {config['description']}. Try again in {retry} seconds.",
            )


def _make_limiter():
    url = os.getenv("REDIS_URL", "").strip()
    if url:
        try:
            return RedisRateLimiter(url)
        except ImportError:
            logger.warning("REDIS_URL is set but the redis package is missing; using in-process limits")
    return RateLimiter()


# Module-level singleton
_limiter = _make_limiter()


def get_rate_limiter():
    """Get the global rate limiter instance."""
    return _limiter


def check_rate_limit(client_ip: str, user_id: str | None = None) -> None:
    """
    Convenience function to check rate limit for a request.

    Args:
        client_ip: The client's IP address
        user_id: The authenticated user's ID (None for anonymous)

    Raises:
        RateLimitExceeded: If the rate limit is exceeded
    """
    # Bypass rate limits for local development loopback connections
    if client_ip in ("127.0.0.1", "::1", "localhost"):
        return

    if user_id:
        _limiter.check(key=user_id, tier="authenticated")
    else:
        _limiter.check(key=client_ip, tier="anonymous")
