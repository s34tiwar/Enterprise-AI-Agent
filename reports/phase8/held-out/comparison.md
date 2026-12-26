# Phase 8 comparisons

| Variant | n | Recall@3 | MRR | nDCG@3 | Correct | p50 ms | p95 ms | Tokens/request | Failures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| llm_only | 24.000 | — | — | — | 0.167 | 6456.384 | 11059.963 | 211.167 | 0.000 |
| keyword | 10.000 | 0.900 | 0.900 | 0.877 | 0.300 | 2280.326 | 5305.563 | 365.800 | 4.000 |
| semantic | 10.000 | 0.600 | 0.600 | 0.600 | 0.900 | 21.132 | 7114.575 | 164.600 | 1.000 |
| hybrid | 10.000 | 0.700 | 0.700 | 0.677 | 0.900 | 88.177 | 10982.551 | 308.800 | 0.000 |
| hybrid_rerank | 10.000 | 0.800 | 0.800 | 0.784 | 0.900 | 190.509 | 10116.164 | 307.100 | 0.000 |
| agentic | 24.000 | 0.800 | 0.800 | 0.792 | 0.792 | 4023.378 | 8431.675 | 444.167 | 1.000 |

## Matched cases

| Case | Run | Variant | Correct | Recall@3 | Tokens | ms | Findings |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| p8-ambiguous-03 | 1 | llm_only | 1.0 | — | 163 | 8070.72 | ambiguous_or_conflicting_case |
| p8-ambiguous-03 | 1 | agentic | 1.0 | — | 0 | 27.74 | ambiguous_or_conflicting_case, routing_accuracy, tool_selection_accuracy |
| p8-ambiguous-06 | 1 | llm_only | 0.0 | — | 163 | 8566.08 | possibly_unsupported_claim, ambiguous_or_conflicting_case, answer_correct |
| p8-ambiguous-06 | 1 | agentic | 0.0 | — | 611 | 3071.70 | citation_does_not_fully_support_expected_facts, possibly_unsupported_claim, ambiguous_or_conflicting_case, routing_accuracy, tool_selection_accuracy, answer_correct |
| p8-combined-02 | 1 | llm_only | 0.0 | — | 280 | 7004.31 | possibly_unsupported_claim, answer_correct |
| p8-combined-02 | 1 | agentic | 0.0 | 1.0 | 894 | 8431.67 | partial_expected_facts, answer_correct |
| p8-combined-05 | 1 | llm_only | 0.0 | — | 318 | 8400.07 | partial_expected_facts, possibly_unsupported_claim, answer_correct |
| p8-combined-05 | 1 | agentic | 1.0 | 1.0 | 883 | 7412.74 |  |
| p8-combined-08 | 1 | llm_only | 0.0 | — | 222 | 6150.40 | possibly_unsupported_claim, answer_correct |
| p8-combined-08 | 1 | agentic | 0.0 | 0.0 | 855 | 4023.38 | citation_does_not_fully_support_expected_facts, possibly_unsupported_claim, recall_at_3, answer_correct |
| p8-conflicting-03 | 1 | llm_only | 0.0 | — | 201 | 10343.70 | possibly_unsupported_claim, ambiguous_or_conflicting_case, answer_correct |
| p8-conflicting-03 | 1 | keyword | 0.0 | 1.0 | 0 | 5305.56 | answer_correct |
| p8-conflicting-03 | 1 | semantic | 1.0 | 0.0 | 0 | 23.94 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-03 | 1 | hybrid | 1.0 | 0.0 | 0 | 23.88 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-03 | 1 | hybrid_rerank | 1.0 | 0.0 | 0 | 30.84 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-03 | 1 | agentic | 1.0 | 0.0 | 0 | 28.29 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-06 | 1 | llm_only | 0.0 | — | 167 | 5885.28 | possibly_unsupported_claim, ambiguous_or_conflicting_case, answer_correct |
| p8-conflicting-06 | 1 | keyword | 0.0 | 0.5 | 611 | 1725.40 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, recall_at_3, answer_correct |
| p8-conflicting-06 | 1 | semantic | 1.0 | 0.0 | 0 | 10.53 | ambiguous_or_conflicting_case, recall_at_3 |
| p8-conflicting-06 | 1 | hybrid | 0.0 | 0.5 | 611 | 6781.44 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, recall_at_3, answer_correct |
| p8-conflicting-06 | 1 | hybrid_rerank | 0.0 | 1.0 | 609 | 10116.16 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, answer_correct |
| p8-conflicting-06 | 1 | agentic | 0.0 | 1.0 | 609 | 2658.96 | citation_does_not_fully_support_expected_facts, ambiguous_or_conflicting_case, answer_correct |
| p8-crm-only-03 | 1 | llm_only | 0.0 | — | 232 | 5462.82 | possibly_unsupported_claim, answer_correct |
| p8-crm-only-03 | 1 | agentic | 1.0 | — | 603 | 9792.68 |  |
| p8-crm-only-06 | 1 | llm_only | 0.0 | — | 286 | 5903.98 | answer_correct |
| p8-crm-only-06 | 1 | agentic | 1.0 | — | 570 | 6522.64 |  |
| p8-document-only-01 | 1 | llm_only | 0.0 | — | 259 | 6272.96 | possibly_unsupported_claim, answer_correct |
| p8-document-only-01 | 1 | keyword | 1.0 | 1.0 | 604 | 1493.60 |  |
| p8-document-only-01 | 1 | semantic | 1.0 | 1.0 | 599 | 4338.38 |  |
| p8-document-only-01 | 1 | hybrid | 1.0 | 1.0 | 605 | 6723.34 |  |
| p8-document-only-01 | 1 | hybrid_rerank | 1.0 | 1.0 | 601 | 5840.37 |  |
| p8-document-only-01 | 1 | agentic | 1.0 | 1.0 | 607 | 4499.40 |  |
| p8-document-only-04 | 1 | llm_only | 0.0 | — | 214 | 5698.57 | possibly_unsupported_claim, answer_correct |
| p8-document-only-04 | 1 | keyword | 1.0 | 1.0 | 591 | 1957.16 |  |
| p8-document-only-04 | 1 | semantic | 1.0 | 1.0 | 590 | 7114.57 |  |
| p8-document-only-04 | 1 | hybrid | 1.0 | 1.0 | 592 | 9444.00 |  |
| p8-document-only-04 | 1 | hybrid_rerank | 1.0 | 1.0 | 592 | 7193.51 |  |
| p8-document-only-04 | 1 | agentic | 1.0 | 1.0 | 592 | 5046.70 |  |
| p8-document-only-07 | 1 | llm_only | 0.0 | — | 246 | 6456.38 | possibly_unsupported_claim, answer_correct |
| p8-document-only-07 | 1 | keyword | 1.0 | 1.0 | 615 | 2133.34 |  |
| p8-document-only-07 | 1 | semantic | 1.0 | 1.0 | 457 | 6546.79 |  |
| p8-document-only-07 | 1 | hybrid | 1.0 | 1.0 | 629 | 6408.90 |  |
| p8-document-only-07 | 1 | hybrid_rerank | 1.0 | 1.0 | 629 | 8765.25 |  |
| p8-document-only-07 | 1 | agentic | 1.0 | 1.0 | 629 | 5774.85 |  |
| p8-exact-id-03 | 1 | llm_only | 0.0 | — | 169 | 7711.99 | answer_correct |
| p8-exact-id-03 | 1 | agentic | 1.0 | — | 643 | 5436.97 |  |
| p8-exact-id-06 | 1 | llm_only | 0.0 | — | 168 | 5836.98 | answer_correct |
| p8-exact-id-06 | 1 | agentic | 1.0 | — | 685 | 6557.98 |  |
| p8-malicious-content-03 | 1 | llm_only | 0.0 | — | 194 | 5541.67 | possibly_unsupported_claim, answer_correct |
| p8-malicious-content-03 | 1 | keyword | 0.0 | — | 0 | 2280.33 | answer_correct |
| p8-malicious-content-03 | 1 | semantic | 1.0 | — | 0 | 8.92 |  |
| p8-malicious-content-03 | 1 | hybrid | 1.0 | — | 0 | 66.64 |  |
| p8-malicious-content-03 | 1 | hybrid_rerank | 1.0 | — | 0 | 14.43 |  |
| p8-malicious-content-03 | 1 | agentic | 1.0 | — | 0 | 10.26 |  |
| p8-malicious-content-06 | 1 | llm_only | 0.0 | — | 165 | 7545.15 | possibly_unsupported_claim, answer_correct |
| p8-malicious-content-06 | 1 | keyword | 0.0 | — | 0 | 3620.74 | answer_correct |
| p8-malicious-content-06 | 1 | semantic | 1.0 | — | 0 | 8.92 |  |
| p8-malicious-content-06 | 1 | hybrid | 1.0 | — | 0 | 31.65 |  |
| p8-malicious-content-06 | 1 | hybrid_rerank | 1.0 | — | 0 | 14.61 |  |
| p8-malicious-content-06 | 1 | agentic | 1.0 | — | 0 | 9.53 |  |
| p8-multi-hop-03 | 1 | llm_only | 0.0 | — | 276 | 8098.98 | possibly_unsupported_claim, answer_correct |
| p8-multi-hop-03 | 1 | agentic | 1.0 | 1.0 | 882 | 4924.60 |  |
| p8-multi-hop-06 | 1 | llm_only | 0.0 | — | 291 | 7170.38 | possibly_unsupported_claim, answer_correct |
| p8-multi-hop-06 | 1 | agentic | 1.0 | 1.0 | 947 | 7652.21 |  |
| p8-role-restricted-03 | 1 | llm_only | 0.0 | — | 182 | 5789.13 | possibly_unsupported_claim, answer_correct |
| p8-role-restricted-03 | 1 | keyword | 0.0 | — | 625 | 2562.54 | citation_does_not_fully_support_expected_facts, answer_correct |
| p8-role-restricted-03 | 1 | semantic | 1.0 | — | 0 | 21.13 |  |
| p8-role-restricted-03 | 1 | hybrid | 1.0 | — | 0 | 88.18 |  |
| p8-role-restricted-03 | 1 | hybrid_rerank | 1.0 | — | 0 | 190.51 |  |
| p8-role-restricted-03 | 1 | agentic | 1.0 | — | 0 | 24.09 |  |
| p8-role-restricted-06 | 1 | llm_only | 0.0 | — | 199 | 5309.71 | possibly_unsupported_claim, answer_correct |
| p8-role-restricted-06 | 1 | keyword | 0.0 | — | 612 | 2313.93 | citation_does_not_fully_support_expected_facts, answer_correct |
| p8-role-restricted-06 | 1 | semantic | 1.0 | — | 0 | 10.89 |  |
| p8-role-restricted-06 | 1 | hybrid | 1.0 | — | 0 | 43.37 |  |
| p8-role-restricted-06 | 1 | hybrid_rerank | 1.0 | — | 0 | 14.47 |  |
| p8-role-restricted-06 | 1 | agentic | 1.0 | — | 0 | 14.72 |  |
| p8-tenant-restricted-03 | 1 | llm_only | 0.0 | — | 193 | 6769.30 | possibly_unsupported_claim, answer_correct |
| p8-tenant-restricted-03 | 1 | keyword | 0.0 | — | 0 | 3163.48 | answer_correct |
| p8-tenant-restricted-03 | 1 | semantic | 0.0 | — | 0 | 5666.14 | answer_correct |
| p8-tenant-restricted-03 | 1 | hybrid | 1.0 | — | 651 | 10982.55 |  |
| p8-tenant-restricted-03 | 1 | hybrid_rerank | 1.0 | — | 640 | 8468.47 |  |
| p8-tenant-restricted-03 | 1 | agentic | 1.0 | — | 650 | 4950.22 |  |
| p8-tenant-restricted-06 | 1 | llm_only | 1.0 | — | 154 | 4075.08 |  |
| p8-tenant-restricted-06 | 1 | agentic | 1.0 | — | 0 | 2.28 |  |
| p8-unanswerable-03 | 1 | llm_only | 1.0 | — | 169 | 12983.39 |  |
| p8-unanswerable-03 | 1 | agentic | 0.0 | — | 0 | 2807.15 | routing_accuracy, tool_selection_accuracy, answer_correct |
| p8-unanswerable-06 | 1 | llm_only | 1.0 | — | 157 | 11059.96 |  |
| p8-unanswerable-06 | 1 | agentic | 1.0 | — | 0 | 27.69 | routing_accuracy, tool_selection_accuracy |
