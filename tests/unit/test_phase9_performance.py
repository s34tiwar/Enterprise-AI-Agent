import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.core.performance import Trace, current_trace, single_init
from app.main import app
from app.models.agentic import QueryPlan, Subquery
from app.models.retrieval import VerifiedRetrievalContext
from app.services.agent_executor import AgenticPlanExecutor
from app.services.llm_metrics import build_ollama_metrics
from app.services.ollama_client import ReliableOllamaClient, LLMRateLimitError
from app.services.query_cache import QueryVectorCache
from app.services.security_audit import SecurityAuditLogger


def context(**updates):
    return VerifiedRetrievalContext.model_validate({
        "tenant_id": "TENANT-001", "roles": ["claims_manager"], "identity_reference": "user-1",
        **updates,
    })


def test_cache_scopes_revision_copy_ttl_and_capacity(monkeypatch):
    clock = [1]
    monkeypatch.setattr("app.services.query_cache.time.monotonic", lambda: clock[0])
    cache = QueryVectorCache(4, 10)
    model = SimpleNamespace(model_name="demo", model_revision="1", dimension=2,
                            embed_query=Mock(return_value=[1, 0]))
    cache.embed(model, "synthetic", context())[0] = 0
    assert cache.embed(model, "synthetic", context()) == [1, 0]
    for scope in [context(identity_reference="user-2"), context(tenant_id="TENANT-002"),
                  context(roles=["claims_adjuster"])]:
        cache.embed(model, "synthetic", scope)
    assert (cache.hits, cache.misses) == (1, 4)
    model.model_revision = "2"
    cache.embed(model, "synthetic", context())
    assert cache.size() == 4
    clock[0] += 11
    cache.embed(model, "synthetic", context())
    assert cache.misses == 6
    cache.clear()
    assert cache.size() == 0


def test_single_initialization_and_backpressure():
    factory = Mock(return_value=object())
    shared = single_init(lru_cache()(factory))
    with ThreadPoolExecutor(8) as pool:
        instances = list(pool.map(lambda _: shared(), range(16)))
        assert all(obj is instances[0] for obj in instances)
        factory.assert_called_once()
        entered, release = Event(), Event()

        def block(**kwargs):
            entered.set()
            release.wait(3)
            return "done"

        client = ReliableOllamaClient(SimpleNamespace(chat=block), max_retries=0,
                                      base_delay_seconds=0, queue_wait=0)
        future = pool.submit(client.chat)
        assert entered.wait(2)
        try:
            with pytest.raises(LLMRateLimitError):
                client.chat()
        finally:
            release.set()
        assert future.result() == "done"
        assert client.chat() == "done"


def test_request_trace_is_server_generated_and_private(caplog):
    with TestClient(app) as client:
        first = client.get("/health", headers={"X-Request-ID": "private-example"})
        second = client.get("/health")
    assert first.headers["x-trace-id"] != second.headers["x-trace-id"]
    assert "private-example" not in caplog.text


def test_model_timings_are_converted_from_nanoseconds():
    trace = Trace()
    token = current_trace.set(trace)
    try:
        build_ollama_metrics([SimpleNamespace(prompt_eval_duration=2_000_000, eval_duration=3_000_000)],
                             fallback_model="local", response_latency_ms=12)
    finally:
        current_trace.reset(token)
    assert trace.snapshot() == {"ollama_prompt": 2, "ollama_decode": 3}


def test_duplicate_search_rejected_before_execution():
    from pydantic import ValidationError
    with pytest.raises(ValidationError, match="duplicate subqueries"):
        QueryPlan(route="knowledge_only", subqueries=[
            Subquery(subquery_id="q1", tool="search_knowledge", query="synthetic"),
            Subquery(subquery_id="q2", tool="search_knowledge", query=" Synthetic ", depends_on=["q1"]),
        ])


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [True, False])
async def test_deadline_and_cancellation(cancel):
    audit = SecurityAuditLogger()
    executor = AgenticPlanExecutor(crm=Mock(), hybrid=Mock(), audit=audit)
    executor.settings = executor.settings.model_copy(update={"agent_total_deadline_seconds": .05})
    started = asyncio.Event()

    async def slow(*args):
        started.set()
        await asyncio.sleep(10)

    executor._execute_one = slow
    plan = QueryPlan(route="knowledge_only", subqueries=[
        Subquery(subquery_id="q1", tool="search_knowledge", query="synthetic")
    ])
    task = asyncio.create_task(executor.execute(plan, context=context()))
    await started.wait()
    if cancel:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert audit.events()[-1].reason == "cancelled"
    else:
        outcome = await task
        assert outcome.partial_failure and outcome.trace[0].error_type == "deadline_exceeded"
