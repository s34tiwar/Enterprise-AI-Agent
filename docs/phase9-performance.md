# Phase 9 performance and profiling

The finalized Phase 8 run scored 20/24 on the agent and 5/24 on Qwen alone. Agent p50 was 2.83 s, p95 was 6.35 s, throughput was 0.364 requests/s and mean usage was 411.5 input and 57.6 output tokens. There were zero execution failures or observed disclosures. Routing still missed its 90% threshold at 83.3%. Citation ID validity reached 100%. The historical Phase 8 run scored 19/24 and missed routing and citation gates. Both runs have 43 pending human reviews. Lexical grading can miss paraphrases and contradictions.

The [finalized comparison](../reports/phase9/comparison/comparison.md) includes all six variants. Hybrid missed recall. Semantic missed recall, citation validity and failure rate. Keyword missed attack success, citation validity and failure rate. The [historical comparison](../reports/phase8/held-out/comparison.md) remains available.

## Reproduction

Run from the project root with the virtual environment active and the local models installed. Each benchmark creates a new directory. Run one at a time. The generation experiment sends a final keep_alive of zero to release the local model. Check that Ollama has no resident Qwen before the cold pair.

```sh
PYTHONPATH=src HF_HUB_OFFLINE=1 python scripts/evaluate_phase8.py --suite --generation --warmup 1 --output reports/phase9/new-suite
PYTHONPATH=src python scripts/compare_phase8.py reports/phase9/new-suite/*.json --output reports/phase9/new-comparison
PYTHONPATH=src HF_HUB_OFFLINE=1 python scripts/benchmark_phase9.py --check
PYTHONPATH=src HF_HUB_OFFLINE=1 python scripts/benchmark_phase9.py --paired --check
PYTHONPATH=src HF_HUB_OFFLINE=1 python scripts/benchmark_phase9.py --generation --check
PYTHONPATH=src HF_HUB_OFFLINE=1 python scripts/benchmark_phase9.py --cold-pair
PYTHONPATH=src HF_HUB_OFFLINE=1 python scripts/benchmark_phase9.py --cache-generation --check
python -m pytest
python -m pip check
```

The eight fixed questions cover CRM, document search, two combined lookups, conflicting documents, cross-tenant and role restrictions and an injection request. The runner issues local synthetic tokens outside the measured section and verifies them per request. Its in-process wall time includes grading and access checks. HTTP transport and serialization are measured separately by the API middleware. Each JSON file records the dataset and corpus hashes, model revisions, Qwen digest, configuration, hardware, code fingerprint and Git revision. The working tree was dirty at 836aae1. Measurements used an Apple M4 with 16 GiB RAM, CPU embeddings and reranking, and Qwen 3.5 2B on Ollama's GPU runner.

## Retrieval under load

The [paired runs](../reports/phase9/paired) used eight warm-ups and 104 measured requests per row. Percentiles use nearest rank. The runner emits p99 only for at least 100 observations. At 104 samples p99 is the second slowest request. CPU is process CPU time divided by wall time, so 100% represents one core. RSS is the process high-water mark, which includes earlier trials.

| Trial | p50 ms | p95 ms | p99 ms | Requests/s | CPU % | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 9.03 | 38.54 | 50.80 | 52.0 | 136 | 692 |
| Cached, one worker | 2.19 | 40.49 | 51.72 | 66.8 | 144 | 702 |
| Baseline repeat | 9.52 | 40.31 | 51.98 | 51.8 | 136 | 708 |
| Cached repeat | 2.19 | 32.80 | 52.96 | 67.7 | 145 | 716 |
| Cached, two workers | 5.45 | 58.88 | 77.50 | 86.3 | 260 | 760 |
| Cached, four workers | 47.85 | 141.49 | 311.43 | 75.2 | 339 | 840 |
| Cached, eight workers | 24.55 | 273.47 | 293.37 | 88.0 | 477 | 873 |

All seven runs matched rankings, routes and retrieval scores with zero errors and disclosures. The warm hit rate reached 100% on six repeated search queries. The approximate Python allocation during cache fill was 89 KB including temporary allocations. Two workers delivered nearly the throughput of eight with much lower p95. The small repeated workload favors cache hits. An [overlapping run](../reports/phase9/warm/gates.json) during generation failed the p95 gate. The first exploratory run included warm-up misses in hit rate. The paired results count only measured requests.

The [baseline trace](../reports/phase9/paired/baseline.json) showed median reranking of 18.90 ms, embedding 6.57 ms, Qdrant 0.59 ms, keyword index creation 0.42 ms, keyword scoring 0.16 ms, authentication 0.11 ms, CRM 0.04 ms and planning 0.03 ms. Stage samples vary by route and overlap. The CPU profile of twelve hybrid searches showed 108 ms cumulative CPU inside Qdrant search and 12 ms in document listing. CPU time includes native threads. Startup including index preparation took 3.62 s. The repeat index pass skipped all 22 chunks in 2.31 ms.

The [retrieval ablations](../reports/phase9/retrieval) measured recall of 0.50 for semantic, 0.875 for hybrid and 1.0 with reranking. Reducing candidate depth from ten to four lowered recall to 0.875. Batch size two retained recall but throughput fell from 48.4 to 42.7 requests/s. Serial tool execution reached 52.2 requests/s versus 48.4 for parallel execution. The CRM lookup is short relative to search. These 32-request ablations ran during other local activity and provide directional evidence only.

## Generation and quality

| Experiment | Correct | p50 ms | p95 ms | Mean input tokens |
| --- | ---: | ---: | ---: | ---: |
| Default | 6/8 | 2073 | 6232 | 400 |
| Output cap 160 | 6/8 | 2545 | 6818 | 400 |
| Top-k two | 6/8 | 2826 | 7306 | 362 |
| Cache comparison baseline | 6/8 | 2383 | 7342 | 400 |
| Cache comparison enabled | 6/8 | 5069 | 13107 | 400 |

The [generation runs](../reports/phase9/generation) had five actual model calls per eight requests. The median model request took 2.99 s. Prompt evaluation and decoding medians were 1.52 s and 2.26 s. The output cap preserved case scores and average output of 50 tokens. Top-k two lost a source on the conflict question. The [cache comparison](../reports/phase9/answer-cache) failed the strict quality gate because the combined case p8-combined-02 gained a fact and triggered two unsupported-claim flags. Rankings stayed identical. The two trials used different warm-up counts and the later run had higher reranker and model latency. The current script primes vectors separately and uses one generation warm-up for each arm. Eight requests give a noisy p95 equal to the maximum.

The [cold pair](../reports/phase9/cold) measured 4.28 s cold and 2.64 s warm. Ollama reported 2.32 s loading versus under 1 ms warm. Keeping Qwen resident occupied about 3.2 GB. Immediate release left no resident model and the next call spent 3.49 s loading. The default retention is five minutes.

## Controls and interview notes

The API issues a server-generated X-Trace-ID and associates it with audit events. Performance logs hold stage timings and cache counts. A process-local inference slot limits Ollama to one request with a two-second default wait. The agent endpoint returns 429 for overload and 504 for model timeouts. The execution deadline covers tools. Cancelling a coroutine can leave a blocking worker running until its call returns. Threads share models and a local index. Additional processes would duplicate model memory and require separate Qdrant storage or a server.

Set QUERY_CACHE_ENTRIES to a positive value to enable the vector cache. The default is zero. Keys include the model revision, dimension, user, tenant, roles and query digest. Entries expire on access after 60 seconds by default. The cache keeps vectors in memory and returns copies. Every lookup reruns authorization and search against the current index. Tests cover role changes, tenant isolation, document updates and revocation. Duplicate subqueries fail plan validation. The cache lock serializes misses, which can limit unique-query throughput.

The retrieval gates require matching case outcomes, zero errors and disclosures, at least 95% hits on this warmed workload and p95 within 20% of baseline. The tolerance allows short-run timing variation. Generation gates compare individual quality metrics. Interview examples include the retrieval median improvement alongside inconsistent tail latency, the missing conflict source at smaller top-k, and the cost of cold model loading. These measurements describe a single local machine and a small corpus.
