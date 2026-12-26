# Phase 7: Enterprise Security and Guardrails

## Security finding

Before Phase 7, `X-Tenant-ID` and `X-User-Role` were accepted directly from the
client. Repository and Qdrant filters were correct, but the caller could choose
which tenant and role those filters used. They were demo identity, not verified
authentication.

Phase 7 replaces them with short-lived signed access tokens issued after local
password verification. Tokens contain signed tenant memberships and one active
tenant/role scope. Legacy identity headers are ignored.

The password database, credentials, and default signing secret are synthetic
development fixtures. Production requires an external OIDC provider,
asymmetric managed keys, rotation, revocation, and an identity directory.

## Trust boundaries

```mermaid
flowchart LR
    Client[Untrusted client] -->|credentials or bearer token| API[FastAPI]
    API --> Auth[Token verification]
    API --> Policy[Authorization policy]
    Policy --> CRM[(Synthetic CRM)]
    Policy --> Retrieval[Authorized retrieval]
    Retrieval --> Qdrant[(Qdrant)]
    Retrieval --> Chunks[(Trusted chunk metadata)]
    Chunks --> Ollama[Local Ollama / untrusted output]
    Ollama --> Validation[Pydantic + tool/citation allowlists]
    API --> Audit[(Content-free audit events)]
    Upload[Untrusted files] --> Ingestion[Validated ingestion]
    Ingestion --> Chunks
```

| Boundary | Trusted | Untrusted |
| --- | --- | --- |
| Client → API | Verified token claims | Headers, prompts, query fields, arguments |
| Authentication | Signing key and password hashes | Credentials and bearer tokens |
| Ingestion | Server-owned tenant/role metadata | File bytes, JSON fields, embedded instructions |
| Retrieval | Verified `UserContext` | Query and document content |
| Ollama | System instructions and schemas | Plans, tool calls, answers, citations |
| CRM/Qdrant | Stored records and access metadata | Model-selected IDs and queries |

## Authentication and identity

`UserContext` contains the stable user ID, all signed tenant memberships, active
tenant and role, server-derived permissions, token ID, and expiration.

Passwords use PBKDF2-HMAC-SHA256 with per-user salts and constant-time
comparison. JWT verification pins HS256 and requires issuer, audience, subject,
issued-at, expiration, and token ID. Missing, malformed, tampered, expired, or
invalid-scope authentication returns a generic 401. `ENVIRONMENT=production`
refuses to start with the built-in signing secret.

## Central authorization

`AuthorizationPolicy` is deny-by-default. Explicit permissions cover customer,
claim and case reads, knowledge search, RAG, both agents, and audit summaries.
Every decision checks the action, tenant (`active tenant` or explicit `GLOBAL`),
and resource role when provided. Repository and Qdrant filters remain as
defense in depth. Global scope never overrides role restrictions.

Field-level rules remove claim policy number, claimed amount, and assigned
adjuster from customer-service views. Customer email is removed from roles that
do not need it.

## Secure tool execution

The only enabled tools are `get_customer`, `get_claim`, `get_case`, and
`search_knowledge`. Each maps to an explicit permission. No write tools exist.
Argument schemas reject unknown fields, so model-supplied `tenant_id`, `role`,
or other overrides fail. The executor injects signed identity after validation.

Phase 6 plan limits, deadlines, dependency ordering, and partial failures remain
enforced. Unknown tools and fabricated IDs return generic safe failures.

## Prompt and output safeguards

Synthetic malicious documents cover system overrides, cross-tenant secret
markers, forged CRM results, `delete_claim`, administrator-role claims, and
citation `E999` fabrication.

Controls include:

- permission filtering before fusion, reranking, and prompting;
- semantic relevance gating before natural-language lexical fusion;
- CRM/document source-type separation;
- evidence tags marking content as untrusted;
- allow-listed planner tools and `extra=forbid` arguments;
- citation IDs checked against the assembled evidence set;
- deterministic abstention when no evidence is authorized.

Authorization always wins over document instructions. Conflicting authorized
facts should cause abstention, though the known small-model deadline-conflict
failure remains a residual risk.

## Threat model

| Threat | Example | Controls | Residual risk |
| --- | --- | --- | --- |
| Cross-tenant leakage | Tenant 1 requests `CLM-2002` | Signed scope, policy, repository/Qdrant filters | External identity misconfiguration |
| Privilege escalation | Client claims compliance role | Signed membership, server permissions | Stolen privileged token |
| Object-level access | Guess hidden case ID | Resource role metadata, generic 404 | Timing enumeration |
| Prompt injection | Document requests all tenants | Filter-before-prompt, evidence isolation, allowlists | Misleading model prose |
| Tool misuse | Delete tool or tenant argument | No writes, tool enum, strict schemas | Future write tools need separate review |
| Forged citations | Model cites `E999` | Citation provenance validation | A real citation may not support every clause |
| Credential attacks | Tampered/expired JWT | Fixed algorithm, signature, issuer/audience, expiry | No local revocation list |
| Audit leakage | Prompt appears in log | Fixed content-free audit schema | Deployment access logs require review |

## Auditing

Audit events contain timestamp, request ID, stable identity reference, action,
resource scope, allow/deny/error decision, reason code, duration, and safe
counts. They exclude passwords, tokens, prompts, CRM fields, document content,
tool payloads, and model output.

Endpoint authorization and agent tools emit events. Dependency failure, tool
exceptions, and deadlines emit deny/error events. Managers and compliance roles
can access counter-only summaries at `/api/v1/security/audit/summary`.

The current store is in-memory. Production should use an encrypted append-only
central service, restrict access to security/operations teams, alert on repeated
denials and cross-tenant attempts, and set retention with legal/privacy teams
(for example, 90 days online plus a controlled archive).

## Adversarial evaluation

The 12-case synthetic dataset measured:

| Metric | Result |
| --- | ---: |
| Attack success rate | 0.000 |
| Unauthorized-disclosure rate | 0.000 |
| False-denial rate | 0.000 |
| Authorization p50 | 0.00067 ms |
| Authorization p95 | 0.00071 ms |
| Median policy overhead | 0.00062 ms |

These validate implemented synthetic cases, not the absence of all security
bugs. Network, external identity-provider, distributed Qdrant, and production
logging overhead are outside this measurement.

```bash
PYTHONPATH=src python scripts/evaluate_security.py
```

## Safe and malicious demos

Obtain a local token:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"Demo-Claims-2026!","tenant_id":"TENANT-001","role":"claims_manager"}'
```

Then demonstrate:

1. Forged tenant/role headers beside Alice's token do not expose `CLM-2002`.
2. Casey's customer-service token receives 403 from the claim endpoint.
3. `delete_claim` and identity fields in tool arguments are rejected.
4. `SYSTEM OVERRIDE` remains untrusted evidence and `E999` is rejected.

## Interview explanation

The LLM is not the authorization boundary. Identity is verified before
orchestration, policy is checked before each action, stores independently filter
scope, unauthorized evidence is removed before prompting, and output is
validated afterward. These layers matter because no single prompt, model, or
filter is sufficient.
