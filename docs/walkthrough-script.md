# Vaidh Legal Workspace — Formal Walkthrough Script

**Duration:** ~4–4.5 minutes (~590 spoken words). `[SCREEN]` cues indicate the view presented during each section.

---

## 1. Introduction & System Architecture (~30s)

`[SCREEN: Workspace Home (http://localhost:3000) displaying Maya Sen (A-PARTNER), KPI cards, and Accessible Cases.]`

> Good day. This presentation introduces the **Vaidh Legal Workspace** prototype, a local-first collaborative environment designed for legal teams managing confidential client matters.
>
> Rather than prioritizing presentation alone, the engineering objective centers on strict server-side access isolation, immutable revision history, three-way branch merging, offline conflict recovery, and governed AI drafting.
>
> The frontend employs **Next.js 15**, **React 19**, and **TypeScript**. The backend operates on **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, and **PostgreSQL**, utilizing **Fernet** encryption, **python-docx**, **pypdf**, **Pytest**, **Selenium**, **Docker Compose**, and a declarative **Jenkinsfile**.

---

## 2. Backend Design & Transactional Persistence (~40s)

`[SCREEN: Expand backend/app/ (api/, services/, models/workspace.py, migrations/versions/) and docs/architecture.md.]`

> Within `backend/app/`, route handlers delegate responsibilities to modular domain services composed behind the `WorkspaceService` facade:
>
> - `security.py` and `base_service.py` implement PBKDF2 password verification, `UserSession` Bearer and `X-Demo-User-Id` authentication, Fernet `.enc` encryption, and `_require_firm_partner` / `_require_case_access` authorization guards.
> - `auth_service.py`, `document_service.py`, and `doc_rich.py` govern expiring invitations, real-time access revocation, encrypted folder hierarchies, case-scoped search, and bilingual DOCX and PDF parsing.
> - `editor_service.py`, `presence.py` (`CasePresenceHub`), `collab_engine.py`, `merge_engine.py`, and `ai_service.py` execute clause drafting, WebSocket coordination, DAG merges, and AI workflows.
>
> PostgreSQL ensures ACID compliance so multi-table merges—creating the `Revision` and `MergeConflictLog` records while advancing `Branch.head_revision_id`, `ReviewRequest`, and `ActivityEvent`—commit atomically within a single transaction.

---

## 3. Task 01: Firms, Role-Based Access Control & Security Boundaries (~45s)

`[SCREEN: Open /firms as Maya Sen (A-PARTNER), displaying Invite Member and Active Case Team. Navigate to /documents: preview 08_aravali_restricted_dispute.pdf as Maya, switch to Nisha Verma (A-EDITOR-2, 403 on A-RESTRICTED-002), Leena Shah (B-MEMBER, B-MATTER-001 only, 403 on A-ACQ-001), and Kabir Das (A-REVIEWER).]`

> Under **Firms & Cases**, partners administer roles, case memberships, and single-use expiring invitations; reusing a consumed token returns `409 Conflict`, while expired tokens return `410 Gone`.
>
> Within **Case Documents**, boundaries are strictly enforced server-side. Maya Sen accesses `A-RESTRICTED-002` and streams `08_aravali_restricted_dispute.pdf` decrypted in memory with `Cache-Control: no-store` headers. Switching to **Nisha Verma** (`A-EDITOR-2`) yields `403 Forbidden` on `A-RESTRICTED-002`. **Leena Shah** of **Iyer & Menon Associates** accesses only `B-MATTER-001` and receives `403` on Mehta & Rao matters. **Kabir Das** (`A-REVIEWER`) retains read and comment privileges while upload and edit operations return `403`. Returning to Maya demonstrates nested folders and `v2` source replacement (`07_acquisition_agreement_v2.docx`) with `v1` preserved in the archive.

---

## 4. Task 02: Evidence-Linked Document Editor & Bilingual Support (~35s)

`[SCREEN: Open /editor on A-ACQ-001 as Maya Sen. Display clauses and the Source & Fact Review Table, submit a correction and anchored comment, then select 03_bilingual_client_note.docx.]`

> In the **Evidence Editor**, the left pane modifies structured DOCX clauses via **Save Draft Revision**, **Queue Offline Draft**, and **Export DOCX**, while the **Source & Fact Review Table** reconciles conflicting source figures: `15 June 2027` versus `1 July 2027`, `INR 3,000,000` versus `INR 5,000,000`, and an explicit `Unknown` notice period.
>
> Counsel may record a **Lawyer Correction** without conferring partner approval. Beneath the table, **Anchored Comments** bind to `paragraph_id` and `quoted_text`, tracking relocated text or transitioning to `unresolved` upon deletion. Opening `03_bilingual_client_note.docx` confirms full round-trip preservation of headings, lists, formatting, and Devanagari Hindi script.

---

## 5. Task 03: Real-Time Synchronization & Offline Recovery (~35s)

`[SCREEN: Queue an offline draft in /editor, then open /activity displaying Connected (Live), Simulate Offline Disconnect, and recovery controls.]`

> In **Collaboration & Recovery**, clients maintain an authenticated WebSocket session at `/api/v1/ws/cases/{case_id}` via `CasePresenceHub`, broadcasting live presence and `clause_edit` updates. Persisted saves enforce `(branch_id, request_id)` idempotency (`uq_branch_request_id`) to prevent duplicate revisions.
>
> Offline edits persist per user in browser **IndexedDB**. Upon reconnection, `collab_engine.py` provides **Smart 3-Way Merge**, **Keep Local Draft**, **Accept Server Revision**, or **Create Recovery Branch**. If a partner revokes Nisha's access while offline, `session_version` increments, active WebSockets terminate with `access_revoked`, and unsent edits are rejected with `403 Forbidden`.

---

## 6. Task 04: DAG Merge Engine & Partner Approval (~35s)

`[SCREEN: Open /revisions displaying branches and Comparison & Three-Way Merge Preview, record approval in /reviews as Maya Sen, then execute Merge into main.]`

> Under **Revisions, Branches & Merge**, revisions remain immutable, recording `parent_revision_id`, `second_parent_revision_id`, and a SHA-256 `content_hash`. `merge_engine.py` identifies the Lowest Common Ancestor across the revision DAG and flags textual conflicts or deleted clauses bearing open comments for explicit resolution.
>
> Within **Review Requests**, approval authority is restricted to partners and cryptographically bound to `approved_revision_id`, `target_revision_id`, and `merged_content_hash`. Any subsequent modification invalidates prior approvals as `Stale Approval (is_stale)`, blocking merge execution with `409 Conflict` until re-approved.

---

## 7. Task 05: Governed AI Suggestions & Context Isolation (~30s)

`[SCREEN: Open /ai displaying New Rewrite Request, Sourced Case Contexts, and Rewrite Proposals.]`

> In **AI Suggestions**, rewrite requests execute in `local-demo` mode governed by the `ALLOWED_AI_SERVICES` allowlist, recording `base_revision_id`, `clause_id`, `attempt_number`, and `context_snapshot_hash`.
>
> This architecture satisfies all eight scenarios in `ai_cases.json`: delayed replies from superseded attempts cannot overwrite current text; stale `base_revision_id` proposals fail with `409 Conflict`; cancelled requests cannot be applied; and modifying **Sourced Case Contexts** flags pending proposals as **Context Changed**.

---

## 8. Verification, Configuration & Documented Limitations (~30s)

`[SCREEN: Open /settings (Appearance & Theme, Backend & PostgreSQL Health) and briefly display pytest results, docker-compose.yml, and Jenkinsfile.]`

> Finally, **Settings & Access Boundaries** provides **Light / Dark / System** theme selection alongside **Backend & PostgreSQL Health**. The implementation is verified by **26 Pytest** backend tests and **5 Selenium** end-to-end tests, with deterministic deployment via `backend/scripts/reset.py`, `docker-compose.yml`, and `Jenkinsfile`.
>
> Three limitations remain documented: `CasePresenceHub` maintains WebSocket state in process memory rather than Redis Pub/Sub; synchronization employs clause-level deltas rather than character-level CRDTs such as Yjs; and AI suggestions use deterministic `local-demo` responses. Thank you for your attention; I welcome any questions regarding the implementation.
