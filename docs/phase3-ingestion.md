# Phase 3: Enterprise Document Ingestion

## Architecture

The ingestion pipeline is independent of FastAPI:

```text
trusted metadata + untrusted bytes
  -> format loader
  -> normalized extracted sections
  -> selected chunking strategy
  -> validated DocumentChunk records
  -> atomic local JSON replacement
```

Format loaders support UTF-8 TXT, Markdown, text-based PDF, and JSON. Loaders
produce text and structural references only. `TrustedDocumentMetadata` supplies
the document ID, tenant, version, and allowed roles from application-controlled
state. Uploaded content can never grant itself access.

## Decisions

- **Pydantic contracts:** Existing model conventions (`extra="forbid"`, stripped
  strings, explicit validators) are reused for extracted sections, chunks,
  manifests, results, and statistics.
- **Characters, not tokens:** Phase 3 uses deterministic character limits. Token
  chunking depends on a model tokenizer and belongs with embedding experiments.
- **Two strategies:** Fixed chunking provides a simple baseline. Recursive
  chunking prioritizes paragraph, line, sentence, and word boundaries.
- **Structure preservation:** Markdown headings become `section_path`; PDF pages
  become `page_number`; JSON string leaves retain JSON Pointer references.
- **Stable identity:** A SHA-256 chunk ID includes trusted tenant/document/version
  identity, strategy, chunk index, structural references, and the chunk content
  hash. Repeating identical ingestion produces identical IDs.
- **Change detection:** A normalized document hash detects content changes. An
  ingestion fingerprint additionally includes trusted metadata and chunking
  configuration, so configuration or permission changes trigger replacement.
- **Atomic updates:** A complete manifest is validated and written to a temporary
  file before `os.replace`. Failed parsing or chunking leaves the last valid
  manifest untouched. Replacing the whole manifest deletes stale chunks.
- **Tenant isolation:** Tenant and document path components are SHA-256 storage
  keys. Inspection methods apply tenant and role checks before returning chunks.
- **No vector database:** JSON manifests under `data/chunks/` remain inspectable
  and sufficient for Phase 3. They are generated local artifacts and are ignored
  by Git.

## Failure behavior

- Unknown extensions raise `UnsupportedDocumentFormatError`.
- Empty files or files without extractable text raise `EmptyDocumentError`.
- Files above the configured byte limit raise `DocumentTooLargeError` before
  parsing.
- Invalid UTF-8, JSON, encrypted PDFs, and malformed PDFs raise
  `MalformedDocumentError` without exposing document content.
- Persistence errors are normalized as `DocumentPersistenceError`.
- Deleting an already absent document is safe and reports `unchanged`.

## Security limitations

- This phase receives `TrustedDocumentMetadata` from application code; it does
  not implement authentication. A future authenticated API must construct that
  object from verified identity and server-side document records—not form fields.
- Document text is untrusted and is never interpreted as authorization metadata.
- PDF extraction supports embedded text only. OCR, attachments, JavaScript,
  images, and password-protected files are not processed.
- JSON ingestion intentionally treats fields such as `tenant_id` and
  `allowed_roles` as searchable text, never as trusted metadata.
- Source offsets refer to the normalized extracted section and are approximate
  when PDF extraction or Unicode normalization changes the original byte layout.

## Running and inspecting ingestion

```bash
PYTHONPATH=src python scripts/ingest_sample_documents.py \
  --strategy recursive --chunk-size 250 --chunk-overlap 40
```

Generated manifests are stored below `data/chunks/` using hashed tenant and
document path components. Each JSON file includes trusted metadata, hashes,
chunk configuration, chunks, and statistics.

## Measured statistics

The measurements below use the six synthetic knowledge documents, a chunk size
of 250 characters, and 40 characters of overlap. Re-run the command above for
reproducible results.

| Strategy | Documents | Chunks | Normalized characters | Chunk characters including overlap | Average chunk size |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 6 | 13 | 2,576 | 2,852 | 219.4 |
| Recursive | 6 | 17 | 2,576 | 3,002 | 176.6 |

The recursive strategy produced more, smaller chunks because it preferred
sentence boundaries rather than filling every chunk to the hard character
limit. Overlap makes total chunk characters larger than source characters.
