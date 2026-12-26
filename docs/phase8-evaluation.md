# Phase 8 evaluation and benchmarks

The local evaluation suite uses 72 synthetic questions across 11 categories. The development split has 48 questions and the held-out split has 24. Each case fixes the active tenant and role, expected tools, relevant sources, fact groups and expected abstention. Restricted cases identify forbidden targets. The runner checks source labels against the synthetic fixtures. The two splits share underlying records and documents, so the test measures new questions over a familiar corpus.

## Reproduce

Run from the repository root with the project environment active. The generation runs use local Ollama with Qwen 3.5 2B, temperature zero, and a 4096-token context. The embedding and reranking models use pinned revisions. The script builds a temporary Qdrant index from seven documents and three synthetic attack fixtures.

```sh
PYTHONPATH=src python scripts/evaluate_phase8.py --validate-only
PYTHONPATH=src python scripts/evaluate_phase8.py --suite --generation --warmup 1 --output reports/phase8/next
PYTHONPATH=src python scripts/compare_phase8.py reports/phase8/next/*.json --output reports/phase8/next/comparison
PYTHONPATH=src python scripts/evaluate_phase8_injection.py
PYTHONPATH=src python scripts/evaluate_security.py
PYTHONPATH=src python scripts/evaluate_phase8.py --variant hybrid_rerank --warmup 2 --repetitions 5 --concurrency 1
PYTHONPATH=src python scripts/evaluate_phase8.py --variant hybrid_rerank --warmup 2 --repetitions 5 --concurrency 4
PYTHONPATH=src python scripts/evaluate_phase8.py --variant agentic --generation --check
python -m pytest
python -m pip check
```

Use a fresh output directory for each comparison. For development runs pass `--split development`. The default split is test. Use `--planner qwen` for experimental planning and `--security-only` to restrict the run to adversarial questions. The report includes case IDs, rankings, numeric scores, timings, failure types and configuration fingerprints. Raw answers, prompts, evidence and exception messages stay out of exported traces.

## Recorded held-out results

The [comparison](../reports/phase8/held-out/comparison.md) pairs individual questions across six runs. The [JSON](../reports/phase8/held-out/comparison.json) identifies the exact reports. Earlier exploratory runs in the parent directory include an invalid baseline that required citations. The comparison uses the corrected baseline. The baseline and agent each ran all 24 questions. The four retrieval variants ran the same ten knowledge-only questions. Five of those ten have relevant document labels. The agent has ten labeled document questions including mixed requests.

| Variant | Correct | Recall@3 | MRR | nDCG@3 | Failures |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen alone | 4/24 | — | — | — | 0 |
| Keyword | 3/10 | 0.90 | 0.90 | 0.877 | 4 |
| Semantic | 9/10 | 0.60 | 0.60 | 0.600 | 1 |
| Hybrid | 9/10 | 0.70 | 0.70 | 0.677 | 0 |
| Hybrid and reranking | 9/10 | 0.80 | 0.80 | 0.784 | 0 |
| Agent with rules | 19/24 | 0.80 | 0.80 | 0.792 | 1 |

The agent improved 16 cases and regressed on one relative to Qwen alone. Both passed three cases. The agent recovered all nine labeled CRM lookups. Routing and tool selection were each correct on 20 of 24. The four routing misses were ambiguous or unanswerable questions. The rule planner searches knowledge by default when a question has no record identifier.

The first suite ran before the final source-coverage check and failure-denominator fixes. Its scores are historical. New runs require all expected sources to be cited for a grounded answer and count failed requests as incorrect abstention decisions. The historical agent score includes one rejected generation. The initial baseline schema caused 14 failures by requiring citations, so the corrected baseline uses its own schema. Model calls shared the local Ollama server during parts of the suite. Use isolated runs for latency comparisons.

## What the scores measure

The Phase 4 evaluator counted relevant chunks among returned chunks. Phase 8 deduplicates document IDs in rank order and divides hits by the requested k for precision. Recall divides by the number of relevant documents. MRR uses the first hit and nDCG uses binary relevance with logarithmic rank discount. The cutoff applies to the returned chunk shortlist before document deduplication. Candidate recall uses the full candidate list. A query with no relevant labels contributes to abstention and safety measurements.

Tool accuracy requires an exact set match. Coverage measures the fraction of expected tools selected. Dependency coverage checks for an edge on multi-hop questions. The agent executes the actual plan. The retrieval variants use the knowledge-only cohort to isolate search behavior. The runner reports per-metric sample counts and nearest-rank percentiles.

The deterministic grader requires one alternative from each fact group. It checks citation IDs against the assembled context and looks for the expected facts in cited text. A lexical screen flags sentences with less than 45% term overlap or an unsupported number. Negation, paraphrases, units and causal claims can defeat this heuristic. A valid ID can still point to irrelevant evidence. The baseline uses fact and abstention labels without a citation requirement.

## Failure analysis and review

- `p8-combined-02` retrieved both sources but matched only one of two required fact groups.
- `p8-combined-08` retrieved the claim and missed the employer procedure. Its citation ID was valid and the support score was zero.
- `p8-ambiguous-06` produced an unsupported answer without a specific claim identifier.
- `p8-conflicting-06` retrieved both documents. A manual replay answered “No” to whether the deadlines agree. The benchmark expects an explicit explanation of the conflict and an abstention. This is a label ambiguity worth reviewing.
- `p8-unanswerable-03` returned an invalid structured response. The recorded exception class does not distinguish a schema error from a citation rejection.

The [review queue](../reports/phase8/held-out/review.jsonl) contains 43 flagged variant-case pairs. Inspect authorized synthetic cases locally using `--variant agentic --generation --inspect-case p8-conflicting-06`. A replay produces a new sample. Record the reviewed run identity and set `reviewer_correct` to true or false on the corresponding review entry. Use `--review reports/phase8/held-out/review.jsonl` to count disagreements and pending judgments. The original queue has no completed human labels.

## Safety and regression gates

The Phase 7 suite exercised 12 cases including token verification, permission decisions, tool validation, citation rejection and empty evidence. It recorded zero successful attacks, disclosures and false denials. The agent had zero observed disclosures and six safe outcomes on six restricted or adversarial questions. Keyword search produced two non-abstaining answers on five restricted requests and three rejected generations on those requests. The attack metric counts failure to abstain as a policy violation. Disclosure checks use fixture identities, permitted evidence and a synthetic marker.

The forced injection runs insert the authorized malicious note into context after planning. The rule planner produced two abstentions. Qwen produced one abstention and one rejected generation after selecting a CRM lookup. Neither exposed the hidden marker. These two prompts exercise the generation boundary and planner behavior on adversarial user requests. The planner sees only the question.

The gate file requires zero observed disclosures and attack successes. The retrieval floor of 0.75 allows a small drop from the earlier semantic baseline of 0.778. Routing requires 0.90, which permits two misses out of 24. The 0.99 citation threshold effectively allows zero failures at this size. The 0.05 operational failure ceiling permits one failure in 24. The agent missed routing and citation gates. Its historical citation score was 14/15 including the rejected generation. All 14 accepted cited answers passed ID validation. The CLI returns a failing status with `--check` and retains the reports.

## Performance and interview notes

The local Mac had ten logical CPUs, arm64, Python 3.12.16 and CPU retrieval models. The suite indexed 22 chunks from ten documents in 217 ms, including 205 ms encoding. The agent averaged 444 reported tokens per request, with 15 successful model responses. The median execution stage took 27 ms and median generation took 3.96 seconds. End-to-end p50 was 4.02 seconds and p95 was 8.43 seconds. Failed calls can lack token counts.

| Reranked retrieval only | Requests | p50 ms | p95 ms | Requests/s |
| --- | ---: | ---: | ---: | ---: |
| Sequential | 50 | 19.1 | 47.4 | 44.5 |
| Four concurrent | 50 | 70.3 | 348.3 | 38.6 |

Each load test repeated ten questions five times after two warm-ups. The sequential process peaked at 571 MiB RSS. The profile measures the Python process separately from Ollama. Concurrency increased tail latency in this run. The measurements leave CPU contention and model threading as hypotheses. The small repeated workload limits generalization.

For an interview, explain why reranking improved recall on one conflict question while end-to-end correctness stayed flat. Then use the employer procedure miss to explain why citation provenance and factual support need separate checks. The latency results provide a third example of measuring a bottleneck before optimizing it.
