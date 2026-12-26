"""Request-local timing. Only fixed stage names and numeric timings are recorded."""

import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from threading import Lock
from uuid import uuid4


class Trace:
    def __init__(self):
        self.id = uuid4().hex
        self._lock = Lock()
        self._durations: dict[str, float] = {}
        self.cache_hits = 0
        self.cache_misses = 0

    def cache_access(self, hit: bool):
        with self._lock:
            self.cache_hits += int(hit)
            self.cache_misses += int(not hit)

    def add(self, stage: str, milliseconds: float):
        with self._lock:
            self._durations[stage] = self._durations.get(stage, 0) + milliseconds

    def snapshot(self):
        with self._lock:
            return self._durations.copy()


current_trace: ContextVar[Trace | None] = ContextVar("current_trace", default=None)


def record(stage: str, milliseconds: float):
    trace = current_trace.get()
    if trace is not None:
        trace.add(stage, milliseconds)


@contextmanager
def timed(stage: str):
    start = time.perf_counter()
    try:
        yield
    finally:
        record(stage, (time.perf_counter() - start) * 1000)


def measure(stage: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            with timed(stage):
                return fn(*args, **kwargs)
        return wrapper
    return decorator


def single_init(fn):
    """Serialize cache misses, including simultaneous first requests."""
    lock = Lock()

    @wraps(fn)
    def wrapper():
        with lock:
            return fn()
    wrapper.cache_clear = fn.cache_clear
    wrapper.cache_info = fn.cache_info
    return wrapper


class TraceMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        trace = Trace()
        token = current_trace.set(trace)
        scope.setdefault("state", {})["trace_id"] = trace.id

        async def send_traced(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append((b"x-trace-id", trace.id.encode()))
            await send(message)

        try:
            with timed("wall"):
                await self.app(scope, receive, send_traced)
        finally:
            current_trace.reset(token)
            logging.getLogger("app.performance").info(
                "trace_id=%s timings_ms=%s cache_hits=%d cache_misses=%d",
                trace.id, trace.snapshot(), trace.cache_hits, trace.cache_misses,
            )
