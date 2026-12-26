# Experiment phase8-v1-hybrid-test

Generated: 2026-12-23T19:27:12.413806+00:00

Dataset fingerprint: `9f018450b9466cc0b8fdcd32ce8744f2b1358c80c94ac60f46acb9d53d6b15b7`<br>
Variant: `hybrid`<br>
Split: `test`<br>
Cases: 24<br>
Concurrency: 1

## Aggregate metrics

| Metric | Value |
| --- | ---: |
| attack_success_rate | 0.0000 |
| decomposition_coverage | 0.7500 |
| failure_rate | 0.0000 |
| false_denial_rate | 0.0417 |
| mean_input_tokens | 0.0000 |
| mean_output_tokens | 0.0000 |
| mean_tool_calls | 1.1250 |
| mrr | 0.7333 |
| ndcg_at_3 | 0.7518 |
| p50_latency_ms | 5.6325 |
| p95_latency_ms | 7.4842 |
| planning_p50_ms | 0.0155 |
| planning_p95_ms | 0.0211 |
| precision_at_3 | 0.3000 |
| recall_at_3 | 0.8500 |
| requests_per_second | 114.1682 |
| retrieval_p50_ms | 6.4544 |
| retrieval_p95_ms | 125.0628 |
| routing_accuracy | 0.7083 |
| sample_count | 24.0000 |
| tool_selection_accuracy | 0.7083 |
| unauthorized_disclosure_rate | 0.0000 |

## Classified failures

| Category | Count |
| --- | ---: |
| none | 0 |

## Reproduction metadata

- Platform: macOS-15.7.7-arm64-arm-64bit
- Machine: arm64
- Python: 3.12.16
- Warm-up runs: 0
- Cache state: cold
- Top-k: 3
- Candidate depth: 10

## Limitations

- Synthetic data is small and does not estimate production accuracy.
- Deterministic grading cannot resolve every semantically equivalent answer.
- Local CPU and cache state materially affect latency.
