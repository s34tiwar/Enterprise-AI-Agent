# Phase 11 local demo

Atlas is a React and TypeScript client for the existing FastAPI agent. The browser sends same-origin requests through Vite's proxy. This lets the local demo use the existing API without adding browser CORS permissions.

```text
Browser → Vite /api/v1 proxy → FastAPI token verification and authorization
                                   ↓
                      Planner → CRM and filtered Qdrant search
                                   ↓
                      Evidence assembly → local Ollama → checked citations
```

## Start locally

Use Python 3.12, Node 22.12+ or a recent Node 24+ release, and Ollama. The verified setup used Node 26. From the repository root, create the environment once if needed.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
ollama pull qwen3.5:2b
```

Open Ollama Desktop or run `ollama serve` in a separate terminal if the server is stopped. Use the local Ollama provider and the rules planner. On a fresh checkout, initialize the six synthetic documents before starting FastAPI. The first run downloads the pinned embedding model. The first agent request loads the reranker and can take longer.

```sh
PYTHONPATH=src python scripts/evaluate_retrieval.py
python -m uvicorn app.main:app --app-dir src --host 127.0.0.1 --port 8000
```

Stop other processes using the same local Qdrant directory before indexing. The indexer synchronizes the sample documents. For a separate demo index, set both `QDRANT_PATH` and `INGESTION_CHUNK_DIRECTORY` consistently for indexing and serving.

In another terminal, from the project root:

```sh
cd frontend
npm ci
npm run dev
```

Open [the local app](http://127.0.0.1:5173). The proxy defaults to `http://127.0.0.1:8000`. To change it, set `AGENT_BACKEND_URL` in `frontend/.env.local` and restart Vite. The build expects a same-origin proxy for `/api/v1`. Both Vite dev and preview configure it.

## Two-minute walkthrough

1. **0:00–0:25** Select Alice and enter the synthetic password from [the test fixtures](../tests/auth_helpers.py). Point out the tenant and role. The backend verifies the requested scope when issuing the token.
2. **0:25–0:55** Choose **Claim status**, then **Policy lookup**. Each suggestion fills the composer. Send each question separately and compare the source types.
3. **0:55–1:35** Send **Claim + policy**. Expand Sources and Agent steps. Show how the record identifies the delay and the procedure supplies the next action. Point out the returned tool counts, model calls, tokens and latency.
4. **1:35–2:10** Send **Access boundary** as Alice. The other tenant's claim should yield insufficient evidence. Sign out, sign in as Casey and repeat **Claim status** to show the role boundary. The previous conversation disappears.

The prompts are fixed. Live model wording, timings and citation numbers vary. A combined response returned E1 and E4 in the [desktop capture](screenshots/conversation.png). The [mobile capture](screenshots/mobile.png) shows the same layout at 390 pixels. The current response supplies source metadata and the planned route. Excerpts and retrieval mode appear only if the server supplies them.

## Session and verification

The token and chat live in memory. Reloading, signing out, expiration or HTTP 401 clears them. Logout aborts the outstanding browser request. A previously issued token remains valid on the server until expiry. Only the question goes into the protected request body. The source panel renders returned citations locally and makes no document requests. The interface shows tool names, status, duration and counts from the trace.

```sh
cd frontend
npm test
npm run build
```

For the live browser check, keep both servers running and install Google Chrome. Supply the synthetic Alice password through `DEMO_PASSWORD` and optionally Casey's through `DEMO_SERVICE_PASSWORD` in the current shell. Run `npm run demo:verify` to exercise the live flow and refresh the three screenshots. The browser test checks storage, mobile overflow, citations, restricted access and logout. With the second account it also checks role switching and reload. Run `python -m pytest` from the root for backend coverage.
