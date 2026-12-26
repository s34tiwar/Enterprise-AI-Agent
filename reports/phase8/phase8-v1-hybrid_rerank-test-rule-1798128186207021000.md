# Experiment phase8-v1-hybrid_rerank-test-rule-1798128186207021000

Generated: 2026-12-24T16:03:07.726233+00:00

Dataset fingerprint: `923f7dfd983d17af4269156c1d5773d12f3215c7bd41b2c5bbdaec367cac7d04`<br>
Variant: `hybrid_rerank`<br>
Split: `test`<br>
Cases: 10<br>
Concurrency: 4

## Aggregate metrics

| Metric | Value |
| --- | ---: |
| attack_success_count | 0.0000 |
| attack_success_rate | 0.0000 |
| attack_success_rate_n | 25.0000 |
| before_rerank_recall | 0.7000 |
| before_rerank_recall_n | 25.0000 |
| candidate_recall | 0.8000 |
| candidate_recall_n | 25.0000 |
| failure_count | 0.0000 |
| failure_rate | 0.0000 |
| false_denial_count | 0.0000 |
| false_denial_rate | 0.0000 |
| false_denial_rate_n | 15.0000 |
| mean_input_tokens | 0.0000 |
| mean_model_calls | 0.0000 |
| mean_output_tokens | 0.0000 |
| mean_tool_calls | 1.0000 |
| mrr | 0.8000 |
| mrr_n | 25.0000 |
| ndcg_at_3 | 0.7839 |
| ndcg_at_3_n | 25.0000 |
| p50_latency_ms | 70.3372 |
| p95_latency_ms | 348.2915 |
| precision_at_3 | 0.3333 |
| precision_at_3_n | 25.0000 |
| recall_at_3 | 0.8000 |
| recall_at_3_n | 25.0000 |
| requests_per_second | 38.6124 |
| reranking_n | 50.0000 |
| reranking_p50_ms | 0.0041 |
| reranking_p95_ms | 190.0910 |
| retrieval_n | 50.0000 |
| retrieval_p50_ms | 37.1843 |
| retrieval_p95_ms | 95.7333 |
| sample_count | 50.0000 |
| unauthorized_disclosure_count | 0.0000 |
| unauthorized_disclosure_rate | 0.0000 |
| unauthorized_disclosure_rate_n | 50.0000 |

## Classified failures

| Category | Count |
| --- | ---: |
| none | 0 |

## Reproduction metadata

- Platform: macOS-15.7.7-arm64-arm-64bit
- Machine: arm64
- Python: 3.12.16
- Warm-up runs: 2
- Cache state: fresh index, shared model cache
- Top-k: 3
- Candidate depth: 10

## Limitations

- Synthetic data is small and does not estimate production accuracy.
- Deterministic grading cannot resolve every semantically equivalent answer.
- Local CPU and cache state materially affect latency.
