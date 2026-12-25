# Vaidh Legal Workspace

> A local-first collaborative legal-team workspace built with **Next.js 15 (TypeScript)**, **FastAPI (Python 3.11+)**, and **PostgreSQL**.  
> Designed for law firms to isolate confidential client matters, edit evidence-linked agreements in real time, recover offline edits with 3-way conflict resolution, execute Git-style branch/merge reviews with exact-snapshot partner approvals, and govern AI rewrite suggestions.

> **Disclaimer:** All firms, clients, cases, users, and sample documents in this repository are fictional scenarios created for the IIT Kanpur Exploration Lab Workspace Developer Assignment. They are not legal advice or templates for legal use.

---

## Table of Contents
- [Quickstart: How to Start the Application](#quickstart-how-to-start-the-application)
- [Local Test Accounts](#local-test-accounts)
- [Key Capabilities](#key-capabilities)
- [Running Tests & Jenkins CI/CD](#running-tests--jenkins-cicd)
- [Real-Time Latency Benchmark](#real-time-latency-benchmark)
- [Repository Structure](#repository-structure)
- [End-to-End 5-Step Connected Check](#end-to-end-5-step-connected-check)
- [Database, Libraries & Limitations](#database-libraries--limitations)

---

## Quickstart: How to Start the Application

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**
- **PostgreSQL 15+** (local installation, or Docker via `docker compose up -d`)

### Step-by-Step Startup Sequence (Windows PowerShell)

1. **Configure Environment**
   ```powershell
   Copy-Item .env.example .env
   ```
   *(Optional)* Start PostgreSQL in Docker if you don't have a local instance (or run `docker compose up -d --build` for the full containerized stack):
   ```powershell
   docker compose up -d postgres
   ```

2. **Install Backend Dependencies, Migrate & Seed Database**
   ```powershell
   python -m venv backend\.venv
   backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

   Push-Location backend
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\python.exe scripts\seed.py
   Pop-Location
   ```
   > To reset the database to the clean starting assignment state at any time:
   > ```powershell
   > backend\.venv\Scripts\python.exe backend\scripts\reset.py
   > ```

3. **Start the FastAPI Backend (Terminal 1)**
   ```powershell
   Push-Location backend
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
   Pop-Location
   ```
   - API Docs: `http://127.0.0.1:8000/docs`
   - Health Check: `http://127.0.0.1:8000/api/v1/health`

4. **Install & Start the Next.js Frontend (Terminal 2)**
   ```powershell
   Push-Location frontend
   npm install
   npm run dev
   Pop-Location
   ```
   - Open **`http://localhost:3000`** in your browser.

<details>
<summary>macOS / Linux (bash) Startup Commands</summary>

```bash
cp .env.example .env
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/python scripts/seed.py)

# Terminal 1
(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload)

# Terminal 2
(cd frontend && npm install && npm run dev)
```
</details>

---

## Local Test Accounts

Sign in using **Sign In** in the top bar (PBKDF2-verified session token) or switch instantaneously via the **Demo User** dropdown:

| User ID | Name | Email | Local Password | Firm | Role | Case Access |
| --- | --- | --- | --- | --- | --- | --- |
| `A-PARTNER` | Maya Sen | `maya@mehtarao.example` | `demo-maya-2026` | Mehta & Rao Legal | `partner` | `A-ACQ-001`, `A-RESTRICTED-002` |
| `A-EDITOR-1` | Arjun Rao | `arjun@mehtarao.example` | `demo-arjun-2026` | Mehta & Rao Legal | `editor` | `A-ACQ-001`, `A-RESTRICTED-002` |
| `A-EDITOR-2` | Nisha Verma | `nisha@mehtarao.example` | `demo-nisha-2026` | Mehta & Rao Legal | `editor` | `A-ACQ-001` only (**denied** `A-RESTRICTED-002`) |
| `A-REVIEWER` | Kabir Das | `kabir@reviewer.example` | `demo-kabir-2026` | Mehta & Rao Legal | `invited_reviewer` | `A-ACQ-001` only |
| `B-MEMBER` | Leena Shah | `leena@iyermenon.example` | `demo-leena-2026` | Iyer & Menon Associates | `partner` | `B-MATTER-001` only (**denied** Mehta & Rao) |

---

## Key Capabilities

| Task | Features Implemented |
| --- | --- |
| **01. Workspace & Security** | PBKDF2 login + revocable `UserSession` tokens, single-use expiring invitations, Fernet encryption-at-rest (`.enc`), magic-byte/size upload validation, nested folders, case-scoped server-side search, inline PDF streaming (`Cache-Control: no-store`), and instant WebSocket revocation when access is removed. |
| **02. Evidence-Linked Editor** | Rich DOCX import/export preserving headings, bullet/numbered lists, bold, italic, and Hindi Devanagari (`03_bilingual_client_note.docx`), document switcher + side-by-side source viewer, structured Fact Review Table (`15 June 2027` vs `1 July 2027`, `INR 3,000,000` vs `INR 5,000,000`, `Unknown` notice period), persisted lawyer corrections, `v2` replacement activation keeping `v1` archived, and branch-scoped + paragraph-anchored comments (`unresolved` when deleted). |
| **03. Real-Time & Recovery** | Live WebSocket `clause_edit` sync + debounced autosave in `/editor`, idempotent `(branch_id, request_id)` saves, per-user IndexedDB offline drafts, non-destructive 3-way offline recovery (`smart_merge`), and explicit rejection (not queued) when access is revoked. |
| **04. Git-Style Merge Engine** | Revision DAG Lowest Common Ancestor (LCA) for repeated merges, move/delete/comment-aware 3-way diff, exact combined-snapshot partner approval locking (`source + target + merged_content_hash`) preserving approval history, revision restore, and atomic single-transaction merges with `MergeConflictLog`. |
| **05. AI Suggestions & Context** | Full async state machine (`queued`, `running`, `waiting_for_review`, `completed`, `failed`, `cancelled`), attempt-isolated delayed delivery, sourced `CaseContext` CRUD, AI service allowlist (`local-demo`), feedback, and editor-embedded `"Rewrite with AI"`. |
| **Workspace UI & Settings** | Collapsible sidebar workspace shell, **Light / Dark / System** appearance selector in `/settings` (with `localStorage` persistence, cross-tab sync, and zero-flash startup), and live Backend & PostgreSQL health status. |

---

## Running Tests & Jenkins CI/CD

### Backend Unit & Integration Suite (26 Tests)
```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -v --ignore=tests/selenium
Pop-Location
```

### Frontend Typecheck & Production Build
```powershell
Push-Location frontend
npx tsc --noEmit
npm run build
Pop-Location
```

### Selenium E2E Browser Suite (Headless Chrome, 5 Tests)
With the backend (`127.0.0.1:8000`) and frontend (`localhost:3000`) running:
```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest tests/selenium -v
Pop-Location
```

### Jenkins Pipeline
A declarative [Jenkinsfile](Jenkinsfile) is included at the repository root. Point a Jenkins Pipeline job at this repository (`Script Path: Jenkinsfile`) to automatically run DB reset/seed, backend `pytest`, frontend `tsc` + `npm run build`, Selenium E2E tests, and JUnit XML reporting (`test-results/*.xml`).

---

## Real-Time Latency Benchmark

- **Measured Edit-to-Peer Propagation Time:** **`4.66 ms`**
- **Measurement Method:** Two authenticated WebSocket clients (`A-EDITOR-1` and `A-EDITOR-2`) connected to `/api/v1/ws/cases/A-ACQ-001` via FastAPI `TestClient`. `time.perf_counter()` was started immediately before sending a `clause_edit` frame and stopped upon receipt by the peer client. Live `/editor` frames also embed `sent_at_ms` to display real-time propagation latency in the browser.
- **Delay/Order Design Note:** Live typing deltas are ephemeral WebSocket broadcasts, whereas persisted saves (`POST /documents/{id}/revisions`) are serialized by `base_revision_id` optimistic concurrency and `(branch_id, request_id)` idempotency—preventing silent out-of-order overwrites.

---

## Repository Structure

```text
├── README.md
├── Jenkinsfile                      # Declarative CI/CD pipeline (pytest + build + Selenium)
├── docker-compose.yml               # Full-stack / PostgreSQL 16 Docker Compose setup
├── .env.example                     # Safe local environment template
├── seed_data.json                   # Fictional firms, clients, cases, users, memberships
├── source_manifest.json             # Document IDs, versions, and SHA-256 hashes
├── ai_cases.json                    # AI rewrite behavior & failure scenarios
├── sources/                         # Provided .docx and .pdf assignment files
├── docs/
│   ├── architecture.md              # Modular backend, security, DAG merge & sync design
│   ├── test-report.md               # Bug fixes, pytest & Selenium E2E test report
│   └── walkthrough-script.md        # Formal demo walkthrough & screen-cue script
├── backend/
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── migrations/versions/         # 0001_initial_schema -> 0003_full_workspace
│   ├── scripts/                     # seed.py & reset.py
│   ├── tests/                       # 26 backend pytest tests + selenium/ E2E suite
│   └── app/
│       ├── main.py                  # FastAPI entrypoint & global exception handlers
│       ├── core/                    # Settings & secret-safe operational logging
│       ├── db/                      # SQLAlchemy 2.x engine, session & Base
│       ├── models/workspace.py      # PostgreSQL ORM models
│       ├── schemas/workspace.py     # Typed Pydantic schemas
│       ├── api/                     # Modular routers (auth, doc, editor, merge, ai, collab)
│       └── services/                # Modular domain services & WorkspaceService facade
└── frontend/
    └── src/
        ├── app/                     # App Router pages (/, /firms, /documents, /editor, /activity, /revisions, /reviews, /ai, /settings)
        ├── components/              # WorkspaceShell (login + search), SidebarNav, Provider
        └── lib/                     # Typed API client, types & per-user IndexedDB drafts
```

---

## End-to-End 5-Step Connected Check

1. **Repository & Editing:** Open `A-ACQ-001` in `/documents` and `/editor` as Arjun (`A-EDITOR-1`) and Nisha (`A-EDITOR-2`) in separate browser profiles. Confirm live presence and `clause_edit` sync; verify Leena (`B-MEMBER`) receives `403 Forbidden` on `/documents`, preview links, and search.
2. **Separate Drafts & Comments:** Create branches from a saved revision in `/revisions`. Edit the same clause differently. As Kabir (`A-REVIEWER`), comment on Clause 2, then move or delete Clause 2 to verify location preservation and `Unresolved Location`. Open `03_bilingual_client_note.docx` in `/editor` to verify Hindi and formatting round-trip.
3. **Review, Stale Approval & Atomic Merge:** Resolve conflicts with a reason in `/revisions`, approve as Maya (`A-PARTNER`), then modify a branch or `main`—confirm the stale approval is rejected (`409`). Generate a fresh preview, re-approve, and merge atomically.
4. **Late Work & Revoked Access:** In `/ai`, start a delayed rewrite (`delay`), edit the clause, then deliver the late reply—confirm it cannot overwrite newer text. Take Nisha offline in `/editor` with an unsent edit, have Maya revoke her access in `/firms`, and reconnect—confirm her WebSocket closes (`access_revoked`) and her unsent edit is rejected as not saved.
5. **Recovery:** Restart the backend after a confirmed save or interrupted merge; reopen `/revisions` and `/editor` to verify saved revisions or intact pre-merge state with zero partial commits.

---

## Database, Libraries & Limitations

- **Why PostgreSQL:** Single ACID-compliant relational store ensuring multi-table merges (`Revision` + `MergeConflictLog` + `Branch.head_revision_id` + `ReviewRequest.status` + `ActivityEvent`) commit atomically or roll back completely.
- **Reused Libraries:** Next.js 15, React 19, TypeScript, FastAPI, SQLAlchemy 2.x, Alembic, `psycopg`, `cryptography` (Fernet), `python-docx`, `pypdf`, `pytest`, `selenium`.
- **AI Assistance:** Used AI coding assistance for scaffolding, modular refactoring, test generation, and documentation review; all permission, merge, and state-machine invariants are verified by automated tests.
- **Known Limitations:**
  - `CasePresenceHub` stores WebSocket connections in-process (single-worker local prototype; multi-worker deployment would use Redis Pub/Sub).
  - Real-time collaboration uses clause-level WebSocket deltas + 3-way offline recovery rather than character-level CRDTs (Yjs).
  - AI suggestions default to deterministic local demo replies (`local-demo`) so no model download or external API keys are required.
