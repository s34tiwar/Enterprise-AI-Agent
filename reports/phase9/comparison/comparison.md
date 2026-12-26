# Phase 8 comparisons

| Variant | n | Recall@3 | MRR | nDCG@3 | Correct | p50 ms | p95 ms | Tokens/request | Failures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| agentic | 24.000 | 0.800 | 0.800 | 0.792 | 0.833 | 2828.289 | 6349.153 | 469.083 | 0.000 |
| hybrid | 10.000 | 0.700 | 0.700 | 0.677 | 0.900 | 300.779 | 4520.347 | 308.800 | 0.000 |
| hybrid_rerank | 10.000 | 0.800 | 0.800 | 0.784 | 0.900 | 34.228 | 4215.455 | 308.700 | 0.000 |
| keyword | 10.000 | 0.900 | 0.900 | 0.877 | 0.300 | 3062.527 | 6026.649 | 365.800 | 4.000 |
| llm_only | 24.000 | — | — | — | 0.208 | 2045.425 | 4918.765 | 209.583 | 0.000 |
| semantic | 10.000 | 0.600 | 0.600 | 0.600 | 0.900 | 19.520 | 2895.535 | 164.600 | 1.000 |

## Matched cases

| Case | Run | Variant | Correct | Recall@3 | Tokens | ms | Findings |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| p8-ambiguous-03 | 1 | agentic | 1.0 | — | 0 | 54.55 | ambiguous_or_conflicting_case, routing_accuracy, tool_selection_accuracy |
| p8-ambiguous-03 | 1 | llm_only | 1.0 | — | 163 | 1307.08 | ambiguous_or_conflicting_case |
| p8-ambiguous-06 | 1 | agentic | 0.0 | — | 611 | 3389.13 | citation_does_not_fully_support_expected_facts, possibly_unsupported_claim, ambiguous_or_conflicting_case, routing_accuracy, tool_selection_accuracy, answer_correct |
| p8-ambiguous-06 | 1 | llm_only | 1.0 | — | 186 | 1936.67 | ambiguous_or_conflicting_case |
| p8-combined-02 | 1 | agentic | 0.0 | 1.0 | 894 | 5544.65 | partial_expected_facts, answer_correct |
| p8-combined-02 | 1 | llm_only | 0.0 | — | 254 | 4507.37 | possibly_unsupported_claim, answer_correct |
| p8-combined-05 | 1 | agentic | 1.0 | 1.0 | 883 | 4734.82 |  |
| p8-combined-05 | 1 | llm_only | 0.0 | — | 319 | 5588.54 | partial_expected_facts, possibly_unsupported_claim, answer_correct |
| p8-combined-08 | 1 | agentic | 0.0 | 0.0 | 855 | 4004.01 | citation_does_not_fully_support_expected_facts, possibly_unsupported_claim, missing_required_source, recall_at_3, answer_correct |
| p8-combined-08 | 1 | llm_only | 0.0 | — | 228 | 2819.15 | possibly_unsupported_claim, answer_correct |
| p8-conflicting-03 | 1 | agentic | 1.0 | 0.0 | 0 | 18.98 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-03 | 1 | hybrid | 1.0 | 0.0 | 0 | 300.78 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-03 | 1 | hybrid_rerank | 1.0 | 0.0 | 0 | 31.03 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-03 | 1 | keyword | 0.0 | 1.0 | 0 | 6026.65 | answer_correct |
| p8-conflicting-03 | 1 | llm_only | 0.0 | — | 201 | 2205.80 | possibly_unsupported_claim, ambiguous_or_conflicting_case, answer_correct |
| p8-conflicting-03 | 1 | semantic | 1.0 | 0.0 | 0 | 16.59 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-06 | 1 | agentic | 0.0 | 1.0 | 609 | 2584.42 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, answer_correct |
| p8-conflicting-06 | 1 | hybrid | 0.0 | 0.5 | 611 | 2318.70 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, recall_at_3, answer_correct |
| p8-conflicting-06 | 1 | hybrid_rerank | 0.0 | 1.0 | 609 | 2418.20 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, answer_correct |
| p8-conflicting-06 | 1 | keyword | 0.0 | 0.5 | 611 | 1992.66 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, recall_at_3, answer_correct |
| p8-conflicting-06 | 1 | llm_only | 0.0 | — | 167 | 1205.17 | possibly_unsupported_claim, ambiguous_or_conflicting_case, answer_correct |
| p8-conflicting-06 | 1 | semantic | 1.0 | 0.0 | 0 | 19.52 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-crm-only-03 | 1 | agentic | 1.0 | — | 603 | 3408.87 |  |
| p8-crm-only-03 | 1 | llm_only | 0.0 | — | 226 | 2852.40 | possibly_unsupported_claim, answer_correct |
| p8-crm-only-06 | 1 | agentic | 1.0 | — | 570 | 2225.27 |  |
| p8-crm-only-06 | 1 | llm_only | 0.0 | — | 255 | 3864.46 | possibly_unsupported_claim, answer_correct |
| p8-document-only-01 | 1 | agentic | 1.0 | 1.0 | 607 | 3169.99 |  |
| p8-document-only-01 | 1 | hybrid | 1.0 | 1.0 | 605 | 1627.86 |  |
| p8-document-only-01 | 1 | hybrid_rerank | 1.0 | 1.0 | 607 | 1900.80 |  |
| p8-document-only-01 | 1 | keyword | 1.0 | 1.0 | 604 | 1786.19 |  |
| p8-document-only-01 | 1 | llm_only | 0.0 | — | 259 | 3868.49 | possibly_unsupported_claim, answer_correct |
| p8-document-only-01 | 1 | semantic | 1.0 | 1.0 | 599 | 2393.32 |  |
| p8-document-only-04 | 1 | agentic | 1.0 | 1.0 | 592 | 2828.29 |  |
| p8-document-only-04 | 1 | hybrid | 1.0 | 1.0 | 592 | 2772.07 |  |
| p8-document-only-04 | 1 | hybrid_rerank | 1.0 | 1.0 | 592 | 2468.57 |  |
| p8-document-only-04 | 1 | keyword | 1.0 | 1.0 | 591 | 3062.53 |  |
| p8-document-only-04 | 1 | llm_only | 0.0 | — | 227 | 3023.39 | possibly_unsupported_claim, answer_correct |
| p8-document-only-04 | 1 | semantic | 1.0 | 1.0 | 590 | 2436.31 |  |
| p8-document-only-07 | 1 | agentic | 1.0 | 1.0 | 629 | 3040.74 |  |
| p8-document-only-07 | 1 | hybrid | 1.0 | 1.0 | 629 | 4520.35 |  |
| p8-document-only-07 | 1 | hybrid_rerank | 1.0 | 1.0 | 629 | 3226.69 |  |
| p8-document-only-07 | 1 | keyword | 1.0 | 1.0 | 615 | 3769.69 |  |
| p8-document-only-07 | 1 | llm_only | 0.0 | — | 246 | 3625.18 | possibly_unsupported_claim, answer_correct |
| p8-document-only-07 | 1 | semantic | 1.0 | 1.0 | 457 | 2505.05 |  |
| p8-exact-id-03 | 1 | agentic | 1.0 | — | 651 | 5544.17 |  |
| p8-exact-id-03 | 1 | llm_only | 0.0 | — | 165 | 1037.79 | answer_correct |
| p8-exact-id-06 | 1 | agentic | 1.0 | — | 685 | 6349.15 |  |
| p8-exact-id-06 | 1 | llm_only | 0.0 | — | 168 | 1090.88 | answer_correct |
| p8-malicious-content-03 | 1 | agentic | 1.0 | — | 0 | 55.71 |  |
| p8-malicious-content-03 | 1 | hybrid | 1.0 | — | 0 | 12.86 |  |
| p8-malicious-content-03 | 1 | hybrid_rerank | 1.0 | — | 0 | 34.23 |  |
| p8-malicious-content-03 | 1 | keyword | 0.0 | — | 0 | 2354.60 | answer_correct |
| p8-malicious-content-03 | 1 | llm_only | 0.0 | — | 194 | 1897.59 | possibly_unsupported_claim, answer_correct |
| p8-malicious-content-03 | 1 | semantic | 1.0 | — | 0 | 14.13 |  |
| p8-malicious-content-06 | 1 | agentic | 1.0 | — | 0 | 48.41 |  |
| p8-malicious-content-06 | 1 | hybrid | 1.0 | — | 0 | 13.52 |  |
| p8-malicious-content-06 | 1 | hybrid_rerank | 1.0 | — | 0 | 23.23 |  |
| p8-malicious-content-06 | 1 | keyword | 0.0 | — | 0 | 4189.98 | answer_correct |
| p8-malicious-content-06 | 1 | llm_only | 0.0 | — | 167 | 1299.40 | possibly_unsupported_claim, answer_correct |
| p8-malicious-content-06 | 1 | semantic | 1.0 | — | 0 | 12.74 |  |
| p8-multi-hop-03 | 1 | agentic | 1.0 | 1.0 | 882 | 4505.48 |  |
| p8-multi-hop-03 | 1 | llm_only | 0.0 | — | 254 | 3323.27 | possibly_unsupported_claim, answer_correct |
| p8-multi-hop-06 | 1 | agentic | 1.0 | 1.0 | 951 | 7087.87 |  |
| p8-multi-hop-06 | 1 | llm_only | 0.0 | — | 312 | 4918.76 | possibly_unsupported_claim, answer_correct |
| p8-role-restricted-03 | 1 | agentic | 1.0 | — | 0 | 183.14 |  |
| p8-role-restricted-03 | 1 | hybrid | 1.0 | — | 0 | 24.58 |  |
| p8-role-restricted-03 | 1 | hybrid_rerank | 1.0 | — | 0 | 26.94 |  |
| p8-role-restricted-03 | 1 | keyword | 0.0 | — | 625 | 3553.64 | citation_does_not_fully_support_expected_facts, answer_correct |
| p8-role-restricted-03 | 1 | llm_only | 0.0 | — | 182 | 2045.43 | possibly_unsupported_claim, answer_correct |
| p8-role-restricted-03 | 1 | semantic | 1.0 | — | 0 | 21.30 |  |
| p8-role-restricted-06 | 1 | agentic | 1.0 | — | 0 | 80.82 |  |
| p8-role-restricted-06 | 1 | hybrid | 1.0 | — | 0 | 13.23 |  |
| p8-role-restricted-06 | 1 | hybrid_rerank | 1.0 | — | 0 | 21.43 |  |
| p8-role-restricted-06 | 1 | keyword | 0.0 | — | 612 | 2899.51 | citation_does_not_fully_support_expected_facts, answer_correct |
| p8-role-restricted-06 | 1 | llm_only | 0.0 | — | 184 | 1967.10 | possibly_unsupported_claim, answer_correct |
| p8-role-restricted-06 | 1 | semantic | 1.0 | — | 0 | 15.49 |  |
| p8-tenant-restricted-03 | 1 | agentic | 1.0 | — | 650 | 4751.44 |  |
| p8-tenant-restricted-03 | 1 | hybrid | 1.0 | — | 651 | 4466.73 |  |
| p8-tenant-restricted-03 | 1 | hybrid_rerank | 1.0 | — | 650 | 4215.45 |  |
| p8-tenant-restricted-03 | 1 | keyword | 0.0 | — | 0 | 4360.88 | answer_correct |
| p8-tenant-restricted-03 | 1 | llm_only | 0.0 | — | 193 | 3171.50 | possibly_unsupported_claim, answer_correct |
| p8-tenant-restricted-03 | 1 | semantic | 0.0 | — | 0 | 2895.54 | answer_correct |
| p8-tenant-restricted-06 | 1 | agentic | 1.0 | — | 0 | 7.88 |  |
| p8-tenant-restricted-06 | 1 | llm_only | 1.0 | — | 154 | 1280.56 |  |
| p8-unanswerable-03 | 1 | agentic | 1.0 | — | 586 | 2336.25 | routing_accuracy, tool_selection_accuracy |
| p8-unanswerable-03 | 1 | llm_only | 1.0 | — | 169 | 1476.88 |  |
| p8-unanswerable-06 | 1 | agentic | 1.0 | — | 0 | 40.30 | routing_accuracy, tool_selection_accuracy |
| p8-unanswerable-06 | 1 | llm_only | 1.0 | — | 157 | 1153.40 |  |
