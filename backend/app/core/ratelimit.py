"""
Simple in-memory sliding-window rate limiter (per client IP + route group).

Deliberately lightweight for a local/educational deployment: no external store.
If the process restarts the counters reset, which is acceptable here.
"""
import time
from collections import defaultdict, deque
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import settings

_windows: dict = defaultdict(deque)

AUTH_PATHS = ("/api/v1/auth/login", "/api/v1/auth/register")
API_PREFIX = "/api/"


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _hit(key: str, limit: int) -> bool:
    """Record a request; return False when the limit is exceeded."""
    now = time.monotonic()
    window = _windows[key]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= limit:
        return False
    window.append(now)
    return True


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path.startswith(AUTH_PATHS):
            allowed = _hit(f"auth:{_client_ip(request)}", settings.auth_rate_limit_per_minute)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many attempts. Please wait a minute and try again."},
                )
        elif path.startswith(API_PREFIX):
            allowed = _hit(f"api:{_client_ip(request)}", settings.api_rate_limit_per_minute)
            if not allowed:
                return JSONResponse(status_code=429, content={"detail": "Too many requests."})
        return await call_next(request)
