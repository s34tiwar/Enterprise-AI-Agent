# Phase 6: Multi-stage Agentic Retrieval

## Architecture

```text
verified question + tenant + role
              |
              v
 QueryPlanner (rules or local Qwen)
              |
         validated DAG
              |
              v
 AgenticPlanExecutor
   | independent steps: asyncio concurrency
   | dependent steps: ordered waves
   | deadline, tool limit, partial failures
   |
   +--> authorized CRM repository
   |
   +--> authorized document retrieval
          | semantic Qdrant
          | lexical keyword
          +--> reciprocal-rank fusion
          +--> local cross-encoder reranking
              |
              v
 MultiSourceEvidenceAssembler
   CRM + document deduplication and token allocation
              |
              v
 grounded local Qwen generation + verified citations
```

The endpoint is `POST /api/v1/agentic/query`. Phase 5 remains available at
`POST /api/v1/rag/ask` and is used as a configurable fallback when an LLM plan
is malformed.

## Planning and routing

`QueryPlan` contains a route and a bounded list of `Subquery` objects. Every
subquery has a stable ID, allow-listed tool, arguments, and dependencies.
Validation rejects unknown tools, duplicate IDs, duplicate tool/query pairs,
forward references, cycles, and missing clarification text.

The rule planner recognizes CRM identifiers (`CLM-`, `CUST-`, and `CASE-`),
knowledge intent, greetings, and ambiguous follow-ups. It produces CRM-only,
knowledge-only, combined, or no-retrieval routes. The local Qwen planner uses
the same Pydantic tool schema. Its redundant route label is normalized from its
validated tool choices, while unsafe tools and malformed dependency graphs are
still rejected.

Rule planning is the default because it is deterministic and measured much
better on this small domain. Qwen planning remains an experiment and is useful
for showing why LLM planning needs validation and fallback.

## Execution and authorization

Independent subqueries run concurrently with `asyncio.to_thread`; dependent
subqueries run only after their prerequisites succeed. The executor enforces a
maximum plan size, maximum tool calls, a total deadline, and dependency-aware
partial failure. Traces contain tool name, status, timing, evidence count, and
error type only—never CRM or document content.

Tenant and role come exclusively from `VerifiedRetrievalContext`. Any tenant or
role keys emitted by a planner are discarded. CRM calls receive server-owned
identity, Qdrant applies payload filters inside vector search, and keyword
search builds its candidates only from repository records already filtered by
tenant and role. Highly relevant unauthorized text therefore never becomes a
fusion or reranking candidate.

For natural-language questions, at least one authorized semantic result must
pass the relevance threshold before lexical candidates may enter fusion. This
prevents generic word overlap from bypassing the Phase 5 no-evidence gate.
Keyword-only retrieval remains available for exact enterprise identifiers.

## Hybrid retrieval

The semantic branch reuses the pinned 384-dimensional embedding model and
Qdrant cosine search. The lexical branch normalizes whitespace and expands
exact identifiers such as `CLM-1001` to retain both hyphenated and separated
forms.

Reciprocal-rank fusion is implemented directly:

```text
RRF(document) = sum(1 / (k + rank_in_branch))
```

The default `k` is 60. Candidates are deduplicated by stable chunk ID and ties
use chunk ID for deterministic ordering. Both original semantic/keyword ranks
and scores remain on `RankedDocumentCandidate` for debugging.

## Cross-encoder reranking

The local `cross-encoder/ms-marco-MiniLM-L6-v2` model is pinned to revision
`ce0834f22110de6d9222af7a7a03628121708969`. It scores query/passage pairs in
batches after authorization and fusion. The service validates score count and
finite values, deduplicates repeated passages, preserves RRF and branch scores,
and applies stable tie handling.

Retrieval mode is configurable:

- `semantic`: Phase 5-style semantic candidates;
- `hybrid`: keyword + semantic + RRF;
- `hybrid_rerank`: fusion followed by the cross-encoder (default).

## Multi-source evidence and safety

`RetrievedEvidence` now distinguishes `crm` and `document` sources. CRM
evidence preserves record ID; document evidence preserves document/chunk,
section, page, URI, and source reference. The assembler alternates source types
when both are available, deduplicates records and overlapping passages,
reassigns stable request-local citation IDs, and enforces the token budget.

Intermediate model text is never promoted to evidence. All prompt content came
from an authorized CRM record or document chunk. Evidence is still marked as
untrusted content, and the final model is instructed to ignore embedded
instructions and cite every source it uses. A combined demo correctly returned
both `CLM-1001` and `DOC-1001` citations.

## Evaluation

`data/evaluation/phase6_agentic.json` contains 14 labeled questions covering
CRM-only, document-only, combined, dependent, greeting, and ambiguous routes.
The benchmark reports routing accuracy, decomposition coverage, Recall@3, MRR,
nDCG@3, p50/p95 latency, and candidate-depth ablations. Document metrics
deduplicate chunk results by document identity before scoring.

Measured on Apple Silicon with 19 indexed chunks and nine document queries:

| Pipeline | Recall@3 | MRR | nDCG@3 |
| --- | ---: | ---: | ---: |
| Phase 5 semantic baseline | 0.778 | 0.722 | 0.737 |
| Hybrid + RRF | 1.000 | 0.815 | 0.862 |
| Hybrid + cross-encoder | 1.000 | 0.889 | 0.918 |

| Stage | p50 | p95 |
| --- | ---: | ---: |
| Semantic retrieval | 6.9 ms | 115.0 ms |
| Hybrid retrieval | 6.1 ms | 7.5 ms |
| Cross-encoder reranking | 16.2 ms | 111.0 ms |

Candidate depths 3, 5, and 10 produced the same Recall@3, MRR, and nDCG@3 on
this tiny corpus, so depth 10 adds no measured quality here. Warm-up explains
much of the high p95 tail.

Phase 6 grounded-answer evaluation on the ten Phase 5 quality cases measured
0.90 answer correctness, 1.00 citation validity, 0.75 abstention accuracy, and
a 0.10 unsupported-answer rate. End-to-end latency was 3.80 seconds p50 and
5.54 seconds p95; mean model calls were 0.7 and mean local-model token usage was
435 per request. Requests with no eligible evidence abstained without a model
call. The remaining quality failure was the known conflicting-deadline case.

Planner comparison on 14 cases:

| Planner | Valid plans | Routing accuracy | Decomposition coverage | Mean latency |
| --- | ---: | ---: | ---: | ---: |
| Rules | 1.000 | 1.000 | 1.000 | 0.02 ms |
| Qwen 2B | 1.000 | 0.214 | 0.429 | 4,011 ms |

Before route normalization, Qwen produced schema-invalid route/tool
combinations on 12 of 14 cases. Normalizing the route made plans structurally
valid but did not fix weak tool selection. This is why production defaults to
rules and keeps the Phase 5 fallback.

## Reproducible demos

Start the API:

```bash
PYTHONPATH=src uvicorn app.main:app --reload
```

Use the following questions with tenant `TENANT-001` and role
`claims_manager`:

```text
CRM only:       What is the status of CLM-1001?
Document only:  What should happen when an attending physician statement is missing?
Multi-source:   Why is CLM-1001 delayed and what procedure applies?
```

The measured multi-source demo planned `get_claim` and `search_knowledge`,
returned both CRM and document citations, and completed in about 3.4 seconds.

Run the benchmark:

```bash
PYTHONPATH=src python scripts/evaluate_phase6.py \
  --include-llm-planner --include-generation
```

## Limitations and next steps

- The evaluation corpus is synthetic and very small; perfect rule routing is
  not evidence of general-domain performance.
- Cross-encoder ranking adds roughly 16 ms median local CPU latency here, but
  model loading and larger candidate sets can dominate elsewhere.
- Dependencies control execution order, but the current executor does not use
  CRM field values to rewrite later search queries. That is a deliberate guard
  against treating generated intermediate text as evidence.
- Qdrant Local is single-process. A server deployment is needed for concurrent
  workers.
- Planner traces omit sensitive content by design, which limits post-hoc query
  debugging. Secure development environments may add redacted query hashes.
- Phase 5's conflicting-source failure still applies; retrieval quality alone
  cannot guarantee that a small generator abstains correctly.
