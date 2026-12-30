import time
from collections import defaultdict, deque
from functools import wraps
from threading import Lock
from flask import request, current_app
from app.utils.error_handlers import error_response

_request_log: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()


def rate_limit(max_requests: int, window_seconds: int):
    """In-memory sliding-window rate limiter keyed by client IP and endpoint."""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if current_app.config.get("TESTING"):
                return f(*args, **kwargs)

            client_ip = request.remote_addr or "unknown"
            key = f"{request.endpoint}:{client_ip}"
            now = time.monotonic()
            cutoff = now - window_seconds

            with _lock:
                bucket = _request_log[key]
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if len(bucket) >= max_requests:
                    return error_response(
                        "Too many requests. Please try again later.",
                        code="RATE_LIMITED",
                        status_code=429,
                    )
                bucket.append(now)

            return f(*args, **kwargs)
        return wrapped
    return decorator
