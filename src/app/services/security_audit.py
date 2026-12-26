"""Content-free structured security audit events and counters."""

import json
from app.core.performance import current_trace
import logging
import threading
from functools import lru_cache
from collections import Counter
from datetime import UTC, datetime

from app.models.security import AuditDecision, SecurityAuditEvent


LOGGER = logging.getLogger("security.audit")


class SecurityAuditLogger:
    def __init__(self) -> None:
        self._events: list[SecurityAuditEvent] = []
        self._counts: Counter[str] = Counter()
        self._lock = threading.Lock()

    def record(
        self,
        *,
        request_id: str,
        identity_reference: str,
        action: str,
        decision: AuditDecision,
        reason: str,
        duration_ms: float,
        resource_scope: str | None = None,
        metadata: dict[str, str | int | float | bool] | None = None,
    ) -> SecurityAuditEvent:
        trace = current_trace.get()
        if trace:
            metadata = {**(metadata or {}), "trace_id": trace.id}
        event = SecurityAuditEvent(
            timestamp=datetime.now(UTC),
            request_id=request_id,
            identity_reference=identity_reference,
            action=action,
            resource_scope=resource_scope,
            decision=decision,
            reason=reason,
            duration_ms=duration_ms,
            metadata=metadata or {},
        )
        with self._lock:
            self._events.append(event)
            self._counts[f"{decision.value}:{action}"] += 1
        LOGGER.info(event.model_dump_json())
        return event

    def events(self) -> list[SecurityAuditEvent]:
        with self._lock:
            return list(self._events)

    def counters(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counts)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            self._counts.clear()


@lru_cache
def get_security_audit_logger() -> SecurityAuditLogger:
    return SecurityAuditLogger()
