# Backend security audit — 2026-12-19

## Scope and verification status

Repository: `kwry9zjc2p-commits/visa-copilot`
Base: `main` at `97221ef335d1c29937b6a551e9096992628cac97`
Audited paths: authentication/JWT, refresh and revocation, MFA, CSRF/CORS, rate limiting, uploads/storage, dossier/document/automation routes, retention, engine, SQLAlchemy models, startup migrations, and existing backend tests.

**This is an evidence-based preliminary audit, not a production sign-off.** Source was inspected through GitHub's repository API. The environment available for this run does not provide a local checkout or Python execution environment connected to this private repository, so pytest, runtime tests, PostgreSQL tests, and race-condition reproductions have NOT been run. No application-code changes are claimed in this commit.

## Executive assessment

**Preliminary score: 5/10 (security design has meaningful controls, but several critical concurrency and request-origin gaps remain).**

Top risks:
1. **HIGH — CSRF policy fails open when both Origin and Referer are absent.** `csrf_violation()` returns false for unsafe methods unless `Sec-Fetch-Site: cross-site` is present. This does not meet the requested strict Origin/Referer validation policy.
2. **HIGH — refresh-token rotation is not atomic.** `/api/auth/refresh` checks revocation, then revokes and issues a replacement in separate logical steps. Two concurrent requests can both pass the initial check and both receive new sessions. The unique revocation row does not make the check-and-consume operation atomic.
3. **HIGH — TOTP replay protection is vulnerable across concurrent challenges.** The code checks `mfa_last_step` before committing the new step. The challenge consumption update is atomic per challenge, but two different valid challenges can race against the same user step; MFA settings verification has the same read-then-write shape.

## Findings

| Severity | File | Finding | Impact | Required remediation |
|---|---|---|---|---|
| HIGH | `backend/app/security.py` — `csrf_violation` | Unsafe requests with neither Origin nor Referer are accepted unless Fetch Metadata explicitly says cross-site. | Requests without browser provenance bypass the requested strict policy; cookie-authenticated endpoints rely on middleware. | Define explicit trusted non-browser policy if required; otherwise reject missing, malformed, opaque/null, and foreign origins on every unsafe method. Add endpoint/middleware tests. |
| HIGH | `backend/app/routes/auth.py` — `refresh`; `backend/app/token_store.py` | Refresh validation and revocation are separate operations; `revoke()` is idempotent but does not provide an atomic consume-if-unused primitive. | Concurrent replay of one refresh token may mint multiple successor sessions. | Add atomic conditional consume/rotation in one DB transaction (row lock where supported or insert-on-conflict/conditional state transition); test simultaneous requests on PostgreSQL. |
| HIGH | `backend/app/routes/auth.py` — `mfa_verify`; `backend/app/routes/mfa.py`; `backend/app/security.py` | TOTP step is checked in Python then persisted without a conditional compare-and-set on the user's previous step. | Same time-step OTP may be accepted concurrently on separate challenges or settings requests. | Persist accepted step with an atomic `UPDATE ... WHERE mfa_last_step IS NULL OR mfa_last_step < :step`; require exactly one row updated in the same transaction as challenge consumption. |
| HIGH | `backend/app/rate_limit.py` — `is_blocked` / `record` / `enforce` | Block check and hit increment are separate transactions. Increment itself is atomic, but enforcement is not. | Concurrent requests can all pass the threshold check before any increment commits. | Replace with one atomic DB operation that increments only below limit and returns the resulting count; add concurrency tests. |
| HIGH | `backend/app/routes/documents.py` — `upload` | Per-user file-count and byte quotas are read before file persistence and insert, without an atomic reservation/lock. | Concurrent uploads can exceed 500 files / 500 MiB even though each request individually passes the check. | Serialize quota reservation per user or use a transactionally maintained usage row and release reservation on failed storage/DB writes. |
| MEDIUM | `backend/app/main.py` — `run_light_migrations` | Startup performs schema changes and a dossier status rewrite outside a versioned migration framework. SQLite table rebuild and PostgreSQL DDL paths differ; startup migration has no explicit migration ledger. | Deploy-time locks, repeated DDL, partial upgrade risk, and difficult rollback/compatibility review. | Move changes to versioned Alembic migrations; test upgrade from representative SQLite and PostgreSQL snapshots; back up before rollout. |
| MEDIUM | `backend/app/security.py` — `encrypt_secret` / `decrypt_secret` | Encryption is optional in the helper and legacy plaintext MFA secrets remain readable. Production startup checks the key, but existing plaintext records are not migrated/re-encrypted here. | Existing TOTP secrets may remain plaintext at rest after enabling the production key. | Add a controlled data migration to encrypt legacy values, verify completion, then reject plaintext MFA secrets in production. |
| MEDIUM | `backend/app/routes/documents.py` — `quality_check`, `analyze` | OCR/quality processing is synchronous inside regular route handlers. | Worker thread/event-loop capacity and latency can degrade under concurrent large-document workloads. | Move CPU/blocking processing to bounded worker execution; apply timeouts and per-user concurrency limits. |
| MEDIUM | `backend/app/routes/documents.py` — upload | Streaming body limit is enforced by ASGI middleware and route reads are chunked, but multipart overhead is allowed separately and quota accounting remains race-prone. | Validate reverse-proxy/server limits and test chunked requests without Content-Length end-to-end. | Add integration tests through the deployed ASGI stack and proxy; ensure the 10 MiB file limit and total request limit are independently enforced. |
| MEDIUM | `backend/app/main.py` — middleware | The generic in-memory limiter is per-process, not shared across workers. | Horizontal scaling multiplies effective global request limits. | Treat it only as a burst guard; use shared storage/gateway limiting for global controls. |
| MEDIUM | `backend/app/routes/auth.py` — `_revoke_cookie` / logout | Logout revokes presented cookies, but access/refresh revocation is not a single atomic transaction and logout-all relies on token-version checks at access validation. | Operationally inconsistent revocation under concurrent requests; confirm every authenticated route uses the dependency. | Consolidate session state transitions and test access + refresh revocation under concurrent logout/refresh. |

## Controls observed (not proof of complete coverage)

- JWT decode pins an explicit algorithm allow-list, issuer, audience, required claims, and expected token type; access and refresh use different keys.
- Production startup defaults ENV to production and requires distinct sufficiently long JWT secrets, HTTPS origins, and a Fernet key.
- Login for unknown users performs a dummy bcrypt verification.
- MFA challenge cookie is HttpOnly, SameSite=Strict, and five minutes; challenge attempts are capped.
- Document uploads read in chunks, check magic MIME against extension, sanitize display filenames, and store files under random IDs with restrictive local permissions.
- Document and dossier lookups shown in the inspected routes scope by user/owner and return not-found for foreign resources.
- Pending-action decision uses a conditional update, preventing two successful decisions.
- Automation live runs use an HMAC input fingerprint and a 30-second duplicate window (database uniqueness/atomicity under concurrent identical requests still needs validation).
- CSV formula neutralization, import non-destructiveness, dossier version conflicts, archived-state restrictions, and retention rules require targeted tests against the full route/service code before being signed off.

## Delivery gate

No code fix, pytest run, PostgreSQL test, race reproduction, or production validation is represented as complete in this commit. Do not deploy based on this report. The high-severity findings above must be fixed and covered by automated tests in follow-up commits on this branch. In particular, the current state should not be described as having passed the requested hardening work.
