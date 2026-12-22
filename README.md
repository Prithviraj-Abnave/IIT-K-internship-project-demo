# Vaidh Legal Workspace

A local-first collaborative legal-team workspace prototype built with **Next.js (TypeScript)**, **FastAPI (Python)**, and **PostgreSQL**, enabling law firms to manage restricted client matters, edit evidence-linked agreements in real time, collaborate offline with 3-way conflict recovery, run Git-style branch/merge reviews with exact-snapshot partner approvals, and govern AI rewrite suggestions.

> **Disclaimer:** All firms, clients, cases, users, and sample documents in this repository are fictional scenarios created for the IIT Kanpur Exploration Lab Workspace Developer Assignment. They are not legal advice or templates for legal use.

---

## Architecture & Modular Structure

The backend follows a **modular domain-service architecture** (`backend/app/services/`) paired with **feature-scoped FastAPI routers** (`backend/app/api/`):

```text
sample_data/
├── README.md
├── docker-compose.yml               # Optional local PostgreSQL 16 container
├── .env.example                     # Safe local environment template
├── seed_data.json                   # Fictional firms, clients, cases, users, memberships
├── source_manifest.json             # Document IDs, versions, and SHA-256 hashes
├── ai_cases.json                    # AI rewrite behavior & failure scenarios
├── sources/                         # Provided .docx and .pdf assignment files
├── docs/
│   └── architecture.md              # Database, security, DAG merge & sync design
├── backend/
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── migrations/versions/         # 0001_initial_schema -> 0003_full_workspace
│   ├── scripts/
│   │   ├── seed.py                  # Idempotent seed script
│   │   └── reset.py                 # Clean reset to starting assignment state
│   ├── tests/                       # 26 automated pytest tests (Tasks 01-05)
│   └── app/
│       ├── main.py                  # FastAPI entrypoint & global exception handlers
│       ├── core/                    # Settings (pydantic-settings) & secret-safe logging
│       ├── db/                      # SQLAlchemy 2.x engine, session & Base
│       ├── models/workspace.py      # PostgreSQL ORM models
│       ├── schemas/workspace.py     # Typed Pydantic request/response schemas
│       ├── api/
│       │   ├── routes.py            # /api/v1 router aggregator & /health
│       │   ├── auth_routes.py       # Login, logout, firms, invitations, roles
│       │   ├── doc_routes.py        # Encrypted upload/download, PDF view, search, folders
│       │   ├── editor_routes.py     # Editor state, fact corrections, comments, DOCX export
│       │   ├── merge_routes.py      # Branches, revisions, DAG diff, approvals, atomic merge
│       │   ├── ai_routes.py         # Async AI rewrite lifecycle & sourced case contexts
│       │   └── collab_routes.py     # WebSocket presence, live clause sync & offline recovery
│       └── services/
│           ├── workspace_service.py # Facade combining all domain services
│           ├── base_service.py      # Auth/session resolution & server-side access guards
│           ├── security.py          # PBKDF2 password hashing, Fernet encryption, validation
│           ├── auth_service.py      # Sessions, single-use invites, live WS revocation
│           ├── document_service.py  # Encrypted storage, nested folders, case-scoped search
│           ├── doc_rich.py          # Rich DOCX (headings/lists/bold/italic/Hindi) & fact parser
│           ├── editor_service.py    # Branch-scoped comments, lawyer corrections, source links
│           ├── merge_engine.py      # DAG LCA merge-base, 3-way diff, snapshot hash validation
│           ├── merge_service.py     # Atomic merges, approval history, idempotency
│           ├── ai_service.py        # Queued/running/review/cancelled AI state machine & policy
│           ├── collab_engine.py     # Clause-level 3-way offline merge engine
│           ├── collab_service.py    # Presence & smart offline conflict resolution
│           └── presence.py          # In-memory WebSocket hub with instant revocation
└── frontend/
    └── src/
        ├── app/
        │   ├── page.tsx             # Workspace Home (/)
        │   ├── firms/page.tsx       # Firms, invitations, cases & access revocation (/firms)
        │   ├── documents/page.tsx   # Nested folders, encrypted files, PDF & v2 check (/documents)
        │   ├── editor/page.tsx      # Rich evidence editor, source panel & live WS (/editor)
        │   ├── activity/page.tsx    # Presence & 3-way offline conflict recovery (/activity)
        │   ├── revisions/page.tsx   # Branches, DAG 3-way diff, restore & merge (/revisions)
        │   ├── reviews/page.tsx     # Partner review queue & approval history (/reviews)
        │   ├── ai/page.tsx          # AI suggestions, sourced contexts & policy (/ai)
        │   └── settings/page.tsx    # Health check & demo credentials (/settings)
        ├── components/              # WorkspaceShell (login + search), SidebarNav, Provider
        └── lib/                     # Typed API client, types & per-user IndexedDB draft store
```

---

## Database & Design Choices

- **PostgreSQL + SQLAlchemy 2.x + Alembic:** Chosen as a single ACID-compliant relational store so multi-table operations—especially **merges** (`Revision` + `MergeConflictLog` + `Branch.head_revision_id` + `ReviewRequest.status` + `ActivityEvent`)—commit atomically or roll back completely without partial state.
- **Idempotency Constraints:** `UniqueConstraint("branch_id", "request_id")` on `revisions` and `request_id` checks on approvals/merges ensure lost-reply retries never create duplicate records.
- **Encryption at Rest:** Uploaded case files are encrypted on disk using `cryptography.fernet.Fernet` (AES-128-CBC + HMAC-SHA256) with `.enc` storage and decrypted only on authorized server reads.

---

## Prerequisites

- **Node.js** 20+ and **npm**
- **Python** 3.11+
- **PostgreSQL** 15+ (local install, or use the included `docker-compose.yml`)

---

## Local Setup & Startup

### 1. Configure Environment & Database

Copy `.env.example` to `.env` in `sample_data/`:

```powershell
Copy-Item .env.example .env
```

*(Optional)* Start PostgreSQL with Docker if you don't have a local instance:

```powershell
docker compose up -d
```

Ensure `DATABASE_URL` in `.env` points to your database (default: `postgresql+psycopg://postgres:postgres@localhost:5432/vaidh_workspace`).

### 2. Backend Install, Migrate & Seed

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

Push-Location backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\seed.py
Pop-Location
```

To reset the database back to the clean starting assignment state before any scenario:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\reset.py
```

### 3. Run Backend & Frontend

**Terminal 1 — FastAPI Backend (`http://127.0.0.1:8000`):**

```powershell
Push-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
Pop-Location
```

**Terminal 2 — Next.js Frontend (`http://localhost:3000`):**

```powershell
Push-Location frontend
npm install
npm run dev
Pop-Location
```

---

## Local Test Accounts

You can either sign in via **Sign In** in the top bar (real PBKDF2-verified session token) or switch quickly using the **Demo User** selector:

| User ID | Name | Email | Local Password | Firm | Role | Case Access |
| --- | --- | --- | --- | --- | --- | --- |
| `A-PARTNER` | Maya Sen | `maya@mehtarao.example` | `demo-maya-2026` | Mehta & Rao Legal | `partner` | `A-ACQ-001`, `A-RESTRICTED-002` |
| `A-EDITOR-1` | Arjun Rao | `arjun@mehtarao.example` | `demo-arjun-2026` | Mehta & Rao Legal | `editor` | `A-ACQ-001`, `A-RESTRICTED-002` |
| `A-EDITOR-2` | Nisha Verma | `nisha@mehtarao.example` | `demo-nisha-2026` | Mehta & Rao Legal | `editor` | `A-ACQ-001` only (**denied** `A-RESTRICTED-002`) |
| `A-REVIEWER` | Kabir Das | `kabir@reviewer.example` | `demo-kabir-2026` | Mehta & Rao Legal | `invited_reviewer` | `A-ACQ-001` only |
| `B-MEMBER` | Leena Shah | `leena@iyermenon.example` | `demo-leena-2026` | Iyer & Menon Associates | `partner` | `B-MATTER-001` only (**denied** Mehta & Rao) |

---

## Running Automated Checks

**Backend Pytest Suite (26 tests covering Tasks 01–05):**

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -v
Pop-Location
```

**Frontend Typecheck & Production Build:**

```powershell
Push-Location frontend
npx tsc --noEmit
npm run build
Pop-Location
```

---

## Real-Time Latency Measurement (Task 03)

- **Measured Edit-to-Peer Propagation Time:** **`4.66 ms`**
- **How Measured:** Connected two authenticated WebSocket clients (`A-EDITOR-1` Arjun and `A-EDITOR-2` Nisha) to `/api/v1/ws/cases/A-ACQ-001` via FastAPI `TestClient`, recorded `time.perf_counter()` immediately before Arjun sent a `clause_edit` frame, and stopped the timer when Nisha received the broadcast `clause_edit` frame. In the `/editor` UI, each `clause_edit` frame also embeds `sent_at_ms` so the receiving browser displays live propagation latency in milliseconds.
- **Design Note on Delay/Order Tests:** Live typing broadcasts are ephemeral clause-level deltas over WebSockets, while persisted saves (`POST /documents/{id}/revisions`) are serialized by `base_revision_id` optimistic concurrency + `(branch_id, request_id)` idempotency. Out-of-order saves cannot silently overwrite each other; stale saves return `409 Conflict` and route to the 3-way offline recovery engine (`collab_engine.py`).

---

## End-to-End Connected Check (5-Step Verification)

1. **Repository & Editing:** Open `A-ACQ-001` in `/documents` and `/editor` as Arjun (`A-EDITOR-1`) and Nisha (`A-EDITOR-2`) in two browser profiles. Verify live presence and `clause_edit` sync. Switch to Leena (`B-MEMBER`) and confirm `403 Forbidden` on `/documents`, preview links, and search.
2. **Separate Drafts & Comments:** Create branches from a saved revision in `/revisions`. Edit the same clause differently. As Kabir (`A-REVIEWER`), add a comment on Clause 2; move or delete Clause 2 to verify comment preservation and `Unresolved Location` tracking. Import/edit/export `03_bilingual_client_note.docx` to verify Hindi and formatting preservation.
3. **Review, Stale Approval & Atomic Merge:** Resolve conflicts with a reason in `/revisions`, approve as Maya (`A-PARTNER`), then edit a branch or target `main` before merging—confirm the old approval is rejected (`409`). Generate a fresh preview, obtain fresh approval, and merge atomically.
4. **Late Work & Revoked Access:** In `/ai`, start a delayed rewrite (`simulate_mode: delay`), edit the clause, then deliver the late reply—confirm it cannot overwrite newer text. Take Nisha offline in `/editor` with an unsent edit, have Maya revoke her access in `/firms`, and reconnect—confirm her WebSocket closes (`access_revoked`) and her unsent edit is rejected as not saved.
5. **Recovery:** Restart the backend after a confirmed save or interrupted merge; reopen `/revisions` and `/editor` to confirm saved work and intact pre-merge state with no partial commits.

---

## Reused Libraries, AI Assistance & Limitations

- **Libraries:** Next.js 15, React 19, TypeScript, FastAPI, SQLAlchemy 2.x, Alembic, `psycopg`, `cryptography` (Fernet), `python-docx`, `pypdf`, `pytest`.
- **AI Assistance:** Used AI coding assistance for scaffolding, modular refactoring, test generation, and documentation review; all permission, merge, and state-machine invariants were verified via automated tests.
- **Known Prototype Limitations:**
  - `CasePresenceHub` stores live WebSocket connections in-process (single-worker local prototype; multi-worker deployment would use Redis Pub/Sub).
  - Real-time collaboration uses clause-level WebSocket deltas + 3-way offline recovery rather than character-level CRDTs (Yjs).
  - AI suggestions default to deterministic local demo replies (`local-demo`) so no model download or external API keys are required.
