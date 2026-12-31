"""Thread-safe in-memory sliding-window rate limiter (per-IP and per-user)."""

import os
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from fastapi import Depends, HTTPException, Request, status

from auth import AuthPrincipal, get_current_user

_LOCK = threading.Lock()
_IP_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)
_USER_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)


def reset_rate_limits() -> None:
    """Clear all in-memory rate-limit buckets (useful in tests)."""
    with _LOCK:
        _IP_BUCKETS.clear()
        _USER_BUCKETS.clear()


def _prune_and_check(bucket: Deque[float], now: float, window: int, limit: int) -> bool:
    cutoff = now - window
    while bucket and bucket[0] <= cutoff:
        bucket.popleft()
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


def _resolve_limit(env_name: str, default: int) -> int:
    raw = os.getenv(env_name, "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def check_rate_limit(
    request: Request,
    scope: str,
    *,
    user_id: Optional[str] = None,
    per_ip: int = 120,
    per_user: int = 60,
    window_seconds: int = 60,
) -> None:
    """Enforce sliding-window per-IP and optional per-user limits."""
    if os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() == "false":
        return

    ip_limit = _resolve_limit("RATE_LIMIT_PER_IP_PER_MIN", per_ip)
    user_limit = _resolve_limit("RATE_LIMIT_PER_USER_PER_MIN", per_user)
    client_ip = (request.client.host if request.client and request.client.host else "unknown")
    now = time.monotonic()

    with _LOCK:
        ip_key = f"{scope}:ip:{client_ip}"
        if not _prune_and_check(_IP_BUCKETS[ip_key], now, window_seconds, ip_limit):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded for this IP address. Please retry shortly.",
            )
        if user_id:
            u_key = f"{scope}:user:{user_id}"
            if not _prune_and_check(_USER_BUCKETS[u_key], now, window_seconds, user_limit):
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded for this user account. Please retry shortly.",
                )


def rate_limit_ip(scope: str, per_ip: int = 120, window_seconds: int = 60):
    """FastAPI dependency enforcing per-IP rate limiting (for unauthenticated/login endpoints)."""
    def _dep(request: Request) -> None:
        check_rate_limit(request, scope, user_id=None, per_ip=per_ip, window_seconds=window_seconds)
    return _dep


def rate_limit_user_and_ip(
    scope: str,
    per_ip: int = 120,
    per_user: int = 60,
    window_seconds: int = 60,
):
    """FastAPI dependency enforcing both per-IP and per-user rate limiting."""
    def _dep(request: Request, current_user: AuthPrincipal = Depends(get_current_user)) -> None:
        check_rate_limit(
            request,
            scope,
            user_id=current_user.user_id,
            per_ip=per_ip,
            per_user=per_user,
            window_seconds=window_seconds,
        )
    return _dep
