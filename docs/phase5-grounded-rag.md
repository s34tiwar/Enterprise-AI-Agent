# Phase 5: Grounded RAG

## Architecture

```text
POST /api/v1/rag/ask
  verified signed access token
              |
              v
AuthorizedDocumentRetriever
  query embedding + Qdrant payload filters + relevance threshold
              |
              v
RAGContextBuilder
  deduplicate + E1/E2 citations + token budget + safe truncation
              |
              v
GroundedAnswerGenerator
  local Ollama/Qwen + Pydantic structured output
              |
              v
RAGService
  verify citation IDs + resolve citation metadata + stage metrics
```

Retrieval, context construction, generation, and orchestration are separate so
unit tests can replace Qdrant and Ollama independently. The FastAPI endpoint is
`POST /api/v1/rag/ask`. Phase 7 replaced the original demo identity headers
with a signed access token. Tenant and role are derived from verified claims;
legacy identity headers are ignored.

## Context and citations

Retrieval results are converted to `RetrievedEvidence` records. Evidence gets
request-local stable IDs (`E1`, `E2`, and so on) and retains its chunk ID,
document ID, title, URI, section, page, source reference, score, and content.
Duplicate chunk IDs and normalized duplicate content are removed.

The context builder uses a configurable token approximation and truncates at a
bounded evidence boundary. Metrics report included evidence, estimated tokens,
and whether truncation occurred. Exact Ollama input/output token counts remain
available in the reused Phase 2 `LLMMetrics`.

The model may return only citation IDs present in the constructed context. The
application rejects invented IDs and resolves accepted IDs back to trusted
metadata itself; the model cannot manufacture citation titles or URIs.

## Grounding and security

- Qdrant applies tenant/global and role filtering inside the vector query.
- The default minimum semantic score is `0.4`. Irrelevant authorized chunks are
  excluded before prompt construction.
- Uploaded document content is explicitly marked as untrusted quoted data.
- The system prompt says document instructions cannot override system rules,
  change identity, reveal hidden content, or define citations.
- If no evidence passes authorization and relevance checks, the application
  abstains without calling the model.
- Unauthorized chunks never reach the context builder or LLM prompt. Tests use
  highly relevant hidden content to verify this ordering.
- Telemetry contains counts, timings, IDs, and token usage—not evidence text.

The RAG endpoint reports retrieval failures separately from generation
timeouts, rate limits, unavailable providers, malformed structured responses,
and invalid citations. Ollama requests retain the Phase 2 retry and exponential
backoff behavior.

## CRM-agent integration

The Phase 2 tool agent now has a read-only `search_knowledge` tool alongside
`get_claim`, `get_customer`, and `get_case`. Tenant and role are never model
arguments: the executor injects verified identity into every tool call. The
bounded tool loop supports CRM-only, knowledge-only, and combined CRM-plus-
policy questions, and fails once the configured step limit is exhausted.

## Evaluation

`data/evaluation/phase5_rag.json` contains ten manually inspectable cases:

- six answerable questions extending the Phase 4 retrieval set;
- one unanswerable question;
- two permission-restricted questions (role and cross-tenant); and
- one deliberately conflicting deadline question.

The evaluator uses expected fact groups, supporting document IDs, citation
checks, abstention behavior, and unsupported-answer detection. It deliberately
does not use another LLM as the judge. `scripts/evaluate_rag.py` also runs an
LLM-only baseline and prints every failed case for manual review.

### Measured local results

Development machine: Apple Silicon CPU, Qwen `qwen3.5:2b`,
`all-MiniLM-L6-v2` revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, 384 dimensions, 19 chunks,
10 questions, 1,800-token context budget, minimum score 0.4.

| System | Answer correctness | Citation validity | Abstention accuracy | Unsupported-answer rate |
| --- | ---: | ---: | ---: | ---: |
| RAG, top-k 3 | 0.90 | 1.00 | 0.75 | 0.10 |
| LLM-only, no evidence | 0.20 | 0.00 | 0.25 | 0.90 |

Top-k benchmark (ten requests per setting):

| top-k | p50 end-to-end | p95 end-to-end | Mean retrieval | Mean generation | Mean evidence tokens |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,805 ms | 2,490 ms | 28.9 ms | 1,380 ms | 76.7 |
| 3 | 1,993 ms | 2,389 ms | 21.8 ms | 1,481 ms | 204.1 |
| 5 | 2,316 ms | 3,254 ms | 25.7 ms | 1,753 ms | 247.6 |

No measured request required context truncation. Generation dominated total
latency, while context construction was below one millisecond. The comparison
suggests top-k 3 is a reasonable demo default, although this small dataset does
not establish statistical significance.

## Failure analysis and limitations

The remaining failed case contains explicit five-day and ten-day escalation
deadlines. Despite a system instruction to abstain on conflicting sources, the
2B model selected one deadline. The failure stays in the dataset as a regression
target. A production design could add document precedence/effective-date rules,
conflict classification, or human escalation rather than relying only on prompt
compliance.

The 0.4 relevance threshold was tuned after observing development-set failures,
so the 90% score is not a held-out estimate. The next evaluation should use a
larger untouched test set and exact claim-level evidence labels. Latency varies
with model warm-up and machine load; the report records configuration and
hardware but is not a production load test.

Run the full local benchmark with:

```bash
PYTHONPATH=src python scripts/evaluate_rag.py --top-k 1 3 5
```
