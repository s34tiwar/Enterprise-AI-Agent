"""Bounded rule-based and local-LLM query planning."""

import re
import time
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.core.performance import measure
from app.models.agentic import PlannedTool, QueryPlan, RetrievalRoute, Subquery
from app.services.llm import OllamaLLMService


IDENTIFIERS = {
    PlannedTool.GET_CLAIM: (re.compile(r"\bCLM-\d{4}\b", re.I), "claim_id"),
    PlannedTool.GET_CUSTOMER: (re.compile(r"\bCUST-\d{4}\b", re.I), "customer_id"),
    PlannedTool.GET_CASE: (re.compile(r"\bCASE-\d{4}\b", re.I), "case_id"),
}
KNOWLEDGE_TERMS = {
    "policy", "procedure", "required", "requirement", "should", "faq",
    "guideline", "rule", "deadline", "escalate", "handle", "what can staff",
}
NO_RETRIEVAL_TERMS = {"hello", "hi", "thanks", "thank you", "who are you"}


@dataclass(frozen=True)
class PlanningOutcome:
    plan: QueryPlan
    duration_ms: float
    planner: str


class QueryPlanner(Protocol):
    def plan(self, question: str) -> PlanningOutcome: ...


class LLMQueryPlanDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route: RetrievalRoute
    subqueries: list[Subquery]
    requires_clarification: bool = False
    clarification_question: str | None = None


class RuleBasedQueryPlanner:
    def __init__(self, max_subqueries: int = 5) -> None:
        self.max_subqueries = max_subqueries

    @measure("planning")
    def plan(self, question: str) -> PlanningOutcome:
        started_at = time.perf_counter()
        normalized = " ".join(question.split())
        lowered = normalized.casefold()
        if lowered in NO_RETRIEVAL_TERMS:
            plan = QueryPlan(route=RetrievalRoute.NO_RETRIEVAL, subqueries=[])
            return self._outcome(plan, started_at)
        if lowered in {"tell me more", "what about it", "why is it delayed"}:
            plan = QueryPlan(
                route=RetrievalRoute.NO_RETRIEVAL,
                subqueries=[],
                requires_clarification=True,
                clarification_question="Which claim, customer, case, or policy should I investigate?",
            )
            return self._outcome(plan, started_at)

        subqueries: list[Subquery] = []
        for tool, (pattern, argument_name) in IDENTIFIERS.items():
            for match in dict.fromkeys(item.upper() for item in pattern.findall(normalized)):
                subqueries.append(
                    Subquery(
                        subquery_id=f"q{len(subqueries) + 1}",
                        query=f"Retrieve {match}",
                        tool=tool,
                        arguments={argument_name: match},
                    )
                )
        has_knowledge_intent = any(term in lowered for term in KNOWLEDGE_TERMS)
        if has_knowledge_intent or not subqueries:
            dependencies = []
            if subqueries and ("based on" in lowered or "for this" in lowered):
                dependencies = [item.subquery_id for item in subqueries]
            subqueries.append(
                Subquery(
                    subquery_id=f"q{len(subqueries) + 1}",
                    query=normalized,
                    tool=PlannedTool.SEARCH_KNOWLEDGE,
                    arguments={"query": normalized},
                    depends_on=dependencies,
                )
            )
        if len(subqueries) > self.max_subqueries:
            subqueries = subqueries[: self.max_subqueries]
        has_crm = any(item.tool is not PlannedTool.SEARCH_KNOWLEDGE for item in subqueries)
        has_knowledge = any(item.tool is PlannedTool.SEARCH_KNOWLEDGE for item in subqueries)
        route = (
            RetrievalRoute.COMBINED
            if has_crm and has_knowledge
            else RetrievalRoute.CRM_ONLY
            if has_crm
            else RetrievalRoute.KNOWLEDGE_ONLY
        )
        return self._outcome(QueryPlan(route=route, subqueries=subqueries), started_at)

    @staticmethod
    def _outcome(plan: QueryPlan, started_at: float) -> PlanningOutcome:
        return PlanningOutcome(
            plan=plan,
            duration_ms=(time.perf_counter() - started_at) * 1000,
            planner="rules",
        )


class LLMQueryPlanner:
    def __init__(self, llm: OllamaLLMService, max_subqueries: int = 5) -> None:
        self.llm = llm
        self.max_subqueries = max_subqueries

    @measure("planning")
    def plan(self, question: str) -> PlanningOutcome:
        started_at = time.perf_counter()
        response = self.llm.generate_structured(
            system_prompt=(
                "Decompose the question into bounded read-only retrieval steps. Allowed "
                "tools: get_claim, get_customer, get_case, search_knowledge, no_retrieval. "
                "Use dependencies only when a later lookup needs an earlier result. Never "
                "put tenant IDs or roles in arguments; authorization comes from the server. "
                "Do not duplicate equivalent subqueries. Ask for clarification when needed."
            ),
            user_prompt=question,
            response_model=LLMQueryPlanDraft,
        )
        if len(response.data.subqueries) > self.max_subqueries:
            raise ValueError("LLM plan exceeds maximum subquery count")
        tools = {item.tool for item in response.data.subqueries}
        has_crm = bool(
            tools
            & {
                PlannedTool.GET_CLAIM,
                PlannedTool.GET_CUSTOMER,
                PlannedTool.GET_CASE,
            }
        )
        has_knowledge = PlannedTool.SEARCH_KNOWLEDGE in tools
        normalized_route = (
            RetrievalRoute.COMBINED
            if has_crm and has_knowledge
            else RetrievalRoute.CRM_ONLY
            if has_crm
            else RetrievalRoute.KNOWLEDGE_ONLY
            if has_knowledge
            else RetrievalRoute.NO_RETRIEVAL
        )
        plan = QueryPlan(
            route=normalized_route,
            subqueries=response.data.subqueries,
            requires_clarification=response.data.requires_clarification,
            clarification_question=response.data.clarification_question,
        )
        return PlanningOutcome(
            plan=plan,
            duration_ms=(time.perf_counter() - started_at) * 1000,
            planner="llm",
        )
