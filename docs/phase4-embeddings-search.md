# Phase 4: Embeddings and Vector Search

## Architecture

Phase 4 reuses Phase 3 `DocumentChunk` objects as the source of truth. It does
not define a second chunk schema.

```text
trusted document metadata + cleaned chunks
                    |
                    v
   SentenceTransformerEmbeddingService
          |                         |
          v                         v
  NumpyVectorIndex          QdrantVectorStore
  exact local baseline      persistent local index
          \                         /
           verified tenant + roles
                    |
                    v
        authorized ranked chunks
```

The `EmbeddingIndexer` compares a stable fingerprint of the complete chunk,
embedding model, and model revision. It embeds only new or changed records and
deletes stale records. A permission change therefore triggers an upsert even
when the text is unchanged.

## Embeddings and cosine similarity

An embedding maps text to a dense numeric vector. Here, the pinned
`all-MiniLM-L6-v2` revision produces 384 values per text. The service asks the
model for L2-normalized vectors and validates shape, finite values, non-zero
norms, and normalization.

Cosine similarity measures the angle between vectors:

```text
cosine(a, b) = dot(a, b) / (norm(a) * norm(b))
```

The manual NumPy implementation rejects mismatched dimensions and returns zero
when either vector is zero. Brute-force top-k search computes every score and
uses the record identifier to break score ties deterministically.

## Storage choices

- `NumpyVectorIndex` is an exact, in-memory baseline. It is easy to inspect and
  useful for correctness comparisons, but it does not survive restart or scale
  well because every eligible vector is scanned.
- `QdrantVectorStore` uses Qdrant Local at `data/qdrant`. It persists vectors,
  validates collection dimension and cosine distance, supports idempotent
  upserts, and synchronizes updates and deletions.
- `KeywordSearchIndex` is a token-count cosine baseline. It demonstrates where
  semantic retrieval helps when a question does not repeat document wording.

## Authorization boundary

Search accepts a `VerifiedRetrievalContext`; the authentication layer must
construct it from verified identity, never from document text or arbitrary
request metadata.

Eligibility is enforced before scoring in the NumPy and keyword baselines. In
Qdrant, tenant and role constraints are included in the vector query filter, so
unauthorized points are not retrieved and trimmed afterward. A result is
eligible only when:

1. its tenant matches the verified tenant, or its tenant is the explicit
   configured global tenant (`GLOBAL`); and
2. at least one trusted document role intersects the verified caller roles.

All indexed access metadata comes from Phase 3's validated `DocumentChunk`,
which inherited it from trusted document-level metadata. Uploaded content
cannot grant itself broader access.

## Reproducible evaluation

Run:

```bash
PYTHONPATH=src python scripts/evaluate_retrieval.py
```

The evaluation uses six synthetic questions, 17 recursively generated chunks,
chunk size 250, overlap 40, and top-k 3. The measured run on Apple Silicon used
Sentence Transformers 6.3.0 and the pinned 384-dimensional model revision.

| Backend | Mean Precision@3 | Mean Recall@3 | p50 latency | p95 latency |
| --- | ---: | ---: | ---: | ---: |
| Keyword | 0.556 | 0.833 | 0.066 ms | 0.147 ms |
| NumPy semantic | 0.667 | 1.000 | 5.417 ms | 6.502 ms |
| Qdrant Local | 0.667 | 1.000 | 5.819 ms | 6.393 ms |

Semantic latency includes query embedding. The keyword baseline failed the
`pending-information-communication` case because its wording had insufficient
lexical overlap; both semantic implementations retrieved the relevant source.
The first document embedding batch included model warm-up and processed about
30 chunks/second. Subsequent small batches measured roughly 228-326
chunks/second. These are development-machine measurements, not production load
test guarantees.

On a rerun against the persisted Qdrant index, all 17 unchanged chunks were
skipped. Tests separately cover changed chunks, stale deletion, document
deletion, restart persistence, deterministic ties, zero vectors, dimension
errors, empty/no-match results, and cross-tenant and role restrictions.

## Tradeoffs and limitations

- Qdrant Local is intended for a small single-process demo. A Qdrant server is
  the appropriate next step for concurrent or production deployment.
- The synthetic six-question evaluation is deliberately small. Metrics show
  the harness works, but they are not statistically representative.
- Precision treats every chunk from a labeled relevant document as relevant.
  A larger evaluation should label exact chunk IDs and graded relevance.
- Model files must be downloaded on first use. Runtime inference is local and
  does not make paid LLM API calls.
- This phase exposes retrieval services and tests, not a public search route.
  Authentication integration belongs at the API boundary before such a route
  is added.
