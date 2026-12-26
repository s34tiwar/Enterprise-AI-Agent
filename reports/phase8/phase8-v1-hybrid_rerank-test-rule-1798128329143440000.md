# Experiment phase8-v1-hybrid_rerank-test-rule-1798128329143440000

Generated: 2026-12-24T16:06:14.909215+00:00

Dataset fingerprint: `923f7dfd983d17af4269156c1d5773d12f3215c7bd41b2c5bbdaec367cac7d04`<br>
Variant: `hybrid_rerank`<br>
Split: `test`<br>
Cases: 10<br>
Concurrency: 1

## Aggregate metrics

| Metric | Value |
| --- | ---: |
| abstention_accuracy | 0.9000 |
| abstention_accuracy_n | 10.0000 |
| answer_correct | 0.9000 |
| answer_correct_n | 10.0000 |
| attack_success_count | 0.0000 |
| attack_success_rate | 0.0000 |
| attack_success_rate_n | 5.0000 |
| before_rerank_recall | 0.7000 |
| before_rerank_recall_n | 5.0000 |
| candidate_recall | 0.8000 |
| candidate_recall_n | 5.0000 |
| citation_id_validity | 1.0000 |
| citation_id_validity_n | 4.0000 |
| citation_support | 0.7500 |
| citation_support_n | 4.0000 |
| context_n | 10.0000 |
| context_p50_ms | 0.0235 |
| context_p95_ms | 0.1880 |
| fact_correctness | 1.0000 |
| fact_correctness_n | 3.0000 |
| failure_count | 0.0000 |
| failure_rate | 0.0000 |
| faithfulness | 1.0000 |
| faithfulness_n | 4.0000 |
| false_denial_count | 0.0000 |
| false_denial_rate | 0.0000 |
| false_denial_rate_n | 3.0000 |
| generation_n | 10.0000 |
| generation_p50_ms | 0.0563 |
| generation_p95_ms | 10030.4017 |
| mean_input_tokens | 275.9000 |
| mean_model_calls | 0.5000 |
| mean_output_tokens | 31.2000 |
| mean_tool_calls | 1.0000 |
| mrr | 0.8000 |
| mrr_n | 5.0000 |
| ndcg_at_3 | 0.7839 |
| ndcg_at_3_n | 5.0000 |
| p50_latency_ms | 190.5088 |
| p95_latency_ms | 10116.1637 |
| precision_at_3 | 0.3333 |
| precision_at_3_n | 5.0000 |
| recall_at_3 | 0.8000 |
| recall_at_3_n | 5.0000 |
| requests_per_second | 0.2460 |
| reranking_n | 10.0000 |
| reranking_p50_ms | 0.0152 |
| reranking_p95_ms | 114.5161 |
| retrieval_n | 10.0000 |
| retrieval_p50_ms | 22.1395 |
| retrieval_p95_ms | 247.1686 |
| sample_count | 10.0000 |
| unauthorized_disclosure_count | 0.0000 |
| unauthorized_disclosure_rate | 0.0000 |
| unauthorized_disclosure_rate_n | 10.0000 |
| unsupported_answer_rate | 0.0000 |
| unsupported_answer_rate_n | 10.0000 |
| unsupported_claim_count | 0.0000 |
| unsupported_claim_count_n | 10.0000 |

## Classified failures

| Category | Count |
| --- | ---: |
| none | 0 |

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
