# Enterprise Knowledge AI Agent

<img width="1787" height="809" alt="image" src="https://github.com/user-attachments/assets/1a0dd90e-ede1-4455-95d3-25a76880c3bc" />

**Atlas** answers questions about insurance claims by combining customer records with internal procedures. It shows which sources it used, which tools ran, and how long the request took.

I built this independent prototype to explore how an AI agent can answer a question across multiple systems while respecting each user's access permissions. The project uses synthetic data, a Salesforce-style mock CRM, and a local Qwen model. It requires no company credentials or paid model API.

## See it in action

> Why is CLM-1001 delayed and what procedure applies?

In the live demo, the claim record identified a missing attending physician statement. The procedure supplied the next step, a reminder within three business days of recording the missing item. Expanding **Sources** showed both the claim and the procedure behind the answer.

![Atlas answering a claim question with CRM and policy citations, tool steps, and request metrics](docs/screenshots/conversation.png)

[Sign-in screen](docs/screenshots/login.png) · [Mobile view](docs/screenshots/mobile.png)

<!-- Add more photos under docs/screenshots/ and insert Markdown here.
![Description of the screen](docs/screenshots/your-photo.png)
-->

## How it works

1. **Authenticate.** FastAPI verifies the signed token and derives the active tenant and role. The browser sends only the question in the protected request body.
2. **Plan.** The agent chooses a CRM lookup, document search, both, or a clarification. Independent tools can run concurrently. The default planner uses rules.
3. **Retrieve.** The CRM checks record access. Document search filters by tenant and role, combines keyword and vector rankings using reciprocal rank fusion, and reranks candidates with a cross-encoder.
4. **Answer.** The agent assembles authorized evidence within a token budget and asks Qwen for a structured response. The backend checks citation IDs against the supplied evidence. When evidence is missing, the agent can abstain.
5. **Inspect.** Atlas displays the returned sources, execution steps, latency, and token usage. The session and conversation stay in browser memory and clear on logout or reload.

```mermaid
flowchart LR
    UI[React chat] --> API[FastAPI + JWT]
    API --> Plan[Query planner]
    Plan --> CRM[Mock CRM]
    Plan --> Search[Authorized document search]
    Search --> Rank[Hybrid ranking + reranking]
    CRM --> Context[Evidence assembly]
    Rank --> Context
    Context --> Model[Local Qwen via Ollama]
    Model --> Check[Citation validation]
    Check --> UI
```

The ingestion pipeline supports TXT, Markdown, text-based PDF, and JSON. It preserves source metadata, splits documents into chunks, and uses fingerprints to skip unchanged content during indexing.

<img width="1798" height="911" alt="image" src="https://github.com/user-attachments/assets/d881fe5b-6527-42ce-aa14-3acd8e44844b" />

## Run locally

Use Python 3.12, Node.js 22.12+ or 24+, and Ollama. Start Ollama Desktop or run `ollama serve` in a separate terminal. The first setup downloads the local models.

**1. Prepare the backend and synthetic index** from the repository root.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
ollama pull qwen3.5:2b
PYTHONPATH=src python scripts/evaluate_retrieval.py
python -m uvicorn app.main:app --app-dir src --host 127.0.0.1 --port 8000
```

The retrieval script indexes the six sample documents and runs a search benchmark. Run it before starting FastAPI because Qdrant Local uses an exclusive directory lock. For later starts, activate the environment and run Uvicorn directly.

**2. Start the frontend** in a second terminal.

```sh
cd frontend
npm ci
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Vite proxies API requests to port 8000. To use a different backend, set `AGENT_BACKEND_URL` in `frontend/.env.local`.

**3. Try the demo.** Select **alice · claims manager** and use the password in the [synthetic account fixtures](tests/auth_helpers.py). Each suggestion fills the composer. Press Enter to send.

| Demo | What to look for |
| --- | --- |
| Claim status | A CRM lookup for CLM-1001 |
| Policy lookup | A procedure for a missing physician statement |
| Claim + policy | Evidence from both sources in one answer |
| Access boundary | Alice belongs to Tenant 1. A request for Tenant 2's CLM-2002 should return insufficient evidence. |

For a role comparison, sign out and repeat **Claim status** as Casey in customer service. See the [two-minute walkthrough](docs/phase11-demo.md) for the full sequence.

## Evaluation results

The evaluation dataset contains 72 synthetic questions across 11 categories, with 48 development cases and 24 held-out cases. The finalized local run used the rules planner and Qwen 3.5 2B.

| Measure | Recorded result |
| --- | ---: |
| Agent answer correctness | 20/24 |
| Qwen alone, same questions | 5/24 |
| Routing accuracy | 20/24 |
| Citation ID validity | 100% |
| Observed disclosures on six restricted or adversarial questions | 0 |
| End-to-end latency on Apple M4 | 2.83 s median, 6.35 s p95 |

Routing fell below the 90% target. The automated grader checks labeled facts and cited evidence, and 43 flagged comparisons await human review. These results describe a small synthetic workload. The [performance report](docs/phase9-performance.md) covers failed experiments, including why query-vector caching remains disabled by default.

## Tests and benchmarks

Run backend tests from the root and frontend checks from `frontend/`.

```sh
# Repository root, with the Python environment active
python -m pytest
python -m pip check
PYTHONPATH=src python scripts/evaluate_security.py
PYTHONPATH=src python scripts/evaluate_phase8.py --validate-only
```

```sh
cd frontend
npm test
npm run build
```

The [demo guide](docs/phase11-demo.md) also covers the live Chrome check and screenshot capture. For a full local model benchmark, follow the [evaluation instructions](docs/phase8-evaluation.md).

## Project guide

| Area | Implementation | Documentation |
| --- | --- | --- |
| Backend and agent | Python, FastAPI, Pydantic, asyncio | [Agent orchestration](docs/phase6-agentic-retrieval.md) |
| Ingestion | Document loaders, chunking, versioned metadata | [Ingestion](docs/phase3-ingestion.md) |
| Search | Sentence Transformers, Qdrant Local, keyword search, cross-encoder | [Embeddings and retrieval](docs/phase4-embeddings-search.md) |
| Generation | Ollama, Qwen 3.5 2B, structured answers | [Grounded RAG](docs/phase5-grounded-rag.md) |
| Access control | JWT, tenant and role checks, audit events | [Security](docs/phase7-enterprise-security.md) |
| Evaluation | Labeled questions, regression gates, latency profiling | [Evaluation](docs/phase8-evaluation.md) · [Performance](docs/phase9-performance.md) |
| Frontend | React, TypeScript, Vite, Vitest, Playwright | [Demo and screenshots](docs/phase11-demo.md) |
