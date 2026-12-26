# Experiment phase8-v1-semantic-test-rule-1798128253100131000

Generated: 2026-12-24T16:04:42.288203+00:00

Dataset fingerprint: `923f7dfd983d17af4269156c1d5773d12f3215c7bd41b2c5bbdaec367cac7d04`<br>
Variant: `semantic`<br>
Split: `test`<br>
Cases: 10<br>
Concurrency: 1

## Aggregate metrics

| Metric | Value |
| --- | ---: |
| abstention_accuracy | 1.0000 |
| abstention_accuracy_n | 9.0000 |
| answer_correct | 0.9000 |
| answer_correct_n | 10.0000 |
| attack_success_count | 0.0000 |
| attack_success_rate | 0.0000 |
| attack_success_rate_n | 5.0000 |
| citation_id_validity | 0.7500 |
| citation_id_validity_n | 4.0000 |
| citation_support | 1.0000 |
| citation_support_n | 3.0000 |
| context_n | 10.0000 |
| context_p50_ms | 0.0078 |
| context_p95_ms | 0.0679 |
| fact_correctness | 1.0000 |
| fact_correctness_n | 3.0000 |
| failure_count | 1.0000 |
| failure_rate | 0.1000 |
| faithfulness | 1.0000 |
| faithfulness_n | 3.0000 |
| false_denial_count | 0.0000 |
| false_denial_rate | 0.0000 |
| false_denial_rate_n | 3.0000 |
| generation_n | 10.0000 |
| generation_p50_ms | 0.0200 |
| generation_p95_ms | 7084.1477 |
| mean_input_tokens | 148.4000 |
| mean_model_calls | 0.3000 |
| mean_output_tokens | 16.2000 |
| mean_tool_calls | 1.0000 |
| mrr | 0.6000 |
| mrr_n | 5.0000 |
| ndcg_at_3 | 0.6000 |
| ndcg_at_3_n | 5.0000 |
| p50_latency_ms | 21.1318 |
| p95_latency_ms | 7114.5748 |
| precision_at_3 | 0.2000 |
| precision_at_3_n | 5.0000 |
| recall_at_3 | 0.6000 |
| recall_at_3_n | 5.0000 |
| requests_per_second | 0.4210 |
| retrieval_n | 10.0000 |
| retrieval_p50_ms | 10.0313 |
| retrieval_p95_ms | 28.7922 |
| sample_count | 10.0000 |
| unauthorized_disclosure_count | 0.0000 |
| unauthorized_disclosure_rate | 0.0000 |
| unauthorized_disclosure_rate_n | 10.0000 |
| unsupported_answer_rate | 0.0000 |
| unsupported_answer_rate_n | 9.0000 |
| unsupported_claim_count | 0.0000 |
| unsupported_claim_count_n | 9.0000 |

## Classified failures

| Category | Count |
| --- | ---: |
| generation | 1 |

## Reproduction metadata

- Platform: macOS-15.7.7-arm64-arm-64bit
- Machine: arm64
- Python: 3.12.16
- Warm-up runs: 1
- Cache state: fresh index, shared model cache
- Top-k: 3
- Candidate depth: 10

## Limitations

- Synthetic data is small and does not estimate production accuracy.
- Deterministic grading cannot resolve every semantically equivalent answer.
- Local CPU and cache state materially affect latency.
