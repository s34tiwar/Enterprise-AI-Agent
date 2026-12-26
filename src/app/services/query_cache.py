"""Opt-in process-local cache for query vectors. Every search still checks current ACLs."""

import hashlib
import json
import time
from collections import OrderedDict
from threading import Lock

from app.core.performance import current_trace
from app.models.retrieval import VerifiedRetrievalContext
from app.services.embedding import EmbeddingService


class QueryVectorCache:
    def __init__(self, capacity: int, ttl: float):
        if capacity < 1 or ttl <= 0:
            raise ValueError("positive capacity and TTL required")
        self.capacity = capacity
        self.ttl = ttl
        self._entries: OrderedDict[bytes, tuple[float, tuple[float, ...]]] = OrderedDict()
        self._lock = Lock()
        self.hits = self.misses = 0

    def embed(self, model: EmbeddingService, text: str, context: VerifiedRetrievalContext) -> list[float]:
        if context.identity_reference == "system":
            return model.embed_query(text)
        key = hashlib.sha256(json.dumps([
            model.model_name, model.model_revision, model.dimension, context.identity_reference,
            context.tenant_id, sorted(context.roles), text,
        ]).encode()).digest()
        with self._lock:
            now = time.monotonic()
            for expired in [key for key, entry in self._entries.items() if entry[0] <= now]:
                del self._entries[expired]
            cached = self._entries.pop(key, None)
            if cached:
                self._entries[key] = cached
                self.hits += 1
                if trace := current_trace.get():
                    trace.cache_access(True)
                return list(cached[1])
            self.misses += 1
            if trace := current_trace.get():
                trace.cache_access(False)
            vector = model.embed_query(text)
            self._entries[key] = (time.monotonic() + self.ttl, tuple(vector))
            if len(self._entries) > self.capacity:
                self._entries.popitem(last=False)
            return vector

    def clear(self):
        with self._lock:
            self._entries.clear()

    def size(self):
        with self._lock:
            return len(self._entries)
