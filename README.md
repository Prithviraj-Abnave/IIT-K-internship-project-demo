# Vaidh Legal Workspace — Phase 1 Prototype

A local-first collaborative legal-team workspace prototype for law firms, clients, cases, and documents.

> **Disclaimer:** All firms, clients, cases, users, and sample documents in this repository are fictional scenarios created for this assignment. They are not legal advice or templates for legal use.

---

## Project Structure

```text
/
  README.md
  .gitignore
  .env.example
  docker-compose.yml               # Optional local PostgreSQL convenience; Docker is not required
  seed_data.json                   # Provided fictional firms, clients, cases, users, memberships
  source_manifest.json             # Provided source file manifest and replacement relationships
  ai_cases.json                    # Provided AI rewrite behavior scenarios
  sources/                         # Provided sample .docx and .pdf files
  docs/
    architecture.md                # API boundary, server-side access enforcement, schema overview
    phase-1-scope.md               # Implemented vs. Phase 1 scaffolded behavior
  frontend/
    package.json
    next.config.ts
    tsconfig.json
    src/
      app/
        layout.tsx                 # Persistent workspace shell & context provider
        page.tsx                   # Workspace home (/)
        firms/page.tsx             # Firms, clients, members, and case access (/firms)
        documents/page.tsx         # Case workspace, folders, documents, boundary check (/documents)
        editor/page.tsx            # Evidence-linked editor & review table (/editor)
        activity/page.tsx          # Real-time editing & offline recovery (/activity)
        revisions/page.tsx         # Git-style branches, revisions, and merge preview (/revisions)
        reviews/page.tsx           # Partner review requests (/reviews)
        ai/page.tsx                # AI suggestions with demo mode (/ai)
        settings/page.tsx          # Backend/DB health and local demo accounts (/settings)
      components/
        layout/WorkspaceShell.tsx
        navigation/SidebarNav.tsx
        workspace/WorkspaceProvider.tsx
        ui/StateBlocks.tsx
      lib/
        api/client.ts
        config/env.ts
        types/workspace.ts
      styles/globals.css
  backend/
    pyproject.toml
    requirements.txt
    alembic.ini
    app/
      main.py                      # FastAPI entrypoint, CORS, startup DB verification
      api/routes.py                # /api/v1/* endpoints
      core/config.py               # Environment configuration (pydantic-settings)
      core/logging.py              # Operational logging (no secrets or document bodies)
      db/base.py                   # SQLAlchemy DeclarativeBase & timestamp mixin
      db/session.py                # Engine, session factory, actionable DB failure errors
      models/workspace.py          # Core PostgreSQL schema models
      schemas/workspace.py         # Typed Pydantic request/response schemas
      services/workspace_service.py # Repository/service boundary & server-side access checks
    migrations/
      env.py
      script.py.mako
      versions/0001_initial_schema.py
    scripts/
      seed.py                      # Idempotent Phase 1 seed script
      reset.py                     # Resets database to starting Phase 1 state
    tests/
      test_access_boundaries.py    # Health & server-side firm/case/document boundary tests
```

---

## Required Software

- **Node.js** 20+ (tested on Node v24.16.0) and **npm**
- **Python** 3.11+ (tested on Python 3.11.9)
- **PostgreSQL** 15+ (local installation, or optional `docker-compose.yml`)

---

## PostgreSQL & Environment Configuration

1. Copy `.env.example` to `.env` in the repository root:
   - PowerShell: `Copy-Item .env.example .env`
   - bash/zsh: `cp .env.example .env`
2. Create an empty local PostgreSQL database (for example `vaidh_workspace`) on your local PostgreSQL instance.
3. Update `DATABASE_URL` in `.env` with your local PostgreSQL credentials:
   ```env
   DATABASE_URL=postgresql+psycopg://<username>:<password>@localhost:5432/vaidh_workspace
   ```
   > **Note:** Never commit `.env` or real credentials. If `DATABASE_URL` is missing or PostgreSQL is unreachable, backend startup fails immediately with an actionable error message.

*(Optional)* If you prefer Docker for local PostgreSQL, run `docker compose up -d` and use `postgresql+psycopg://postgres:postgres@localhost:5432/vaidh_workspace`.

---

## Install, Migrate, Seed, and Run

### 1. Backend Setup

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

Run database migrations (from `backend/`):

```powershell
Push-Location backend
.\.venv\Scripts\alembic.exe upgrade head
Pop-Location
```

### 2. Seed and Reset Commands

- **Initial seed:**
  ```powershell
  backend\.venv\Scripts\python.exe backend\scripts\seed.py
  ```
- **Reset to starting state** (clears all workspace tables and re-imports `seed_data.json`, `source_manifest.json`, and `ai_cases.json`):
  ```powershell
  backend\.venv\Scripts\python.exe backend\scripts\reset.py
  ```

### 3. Run the Backend API

```powershell
Push-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
Pop-Location
```

- Health check URL: `http://127.0.0.1:8000/api/v1/health`

### 4. Frontend Setup & Run

```powershell
Push-Location frontend
npm install
npm run dev
Pop-Location
```

- Frontend URL: `http://localhost:3000`
- Production build check: `npm run build` (inside `frontend/`)

---

## Local Demo Accounts & Permissions

In Phase 1, the UI uses a **Demo User** selector in the top bar (sent as the `X-Demo-User-Id` header) to simulate switching between accounts. This is a local-only prototype mechanism and **not** production authentication.

| User ID | Name | Email | Local Demo Password Label | Firm | Role | Case Access |
| --- | --- | --- | --- | --- | --- | --- |
| `A-PARTNER` | Maya Sen | `maya@mehtarao.example` | `demo-maya-2026` | Mehta & Rao Legal | `partner` | `A-ACQ-001`, `A-RESTRICTED-002` |
| `A-EDITOR-1` | Arjun Rao | `arjun@mehtarao.example` | `demo-arjun-2026` | Mehta & Rao Legal | `editor` | `A-ACQ-001`, `A-RESTRICTED-002` |
| `A-EDITOR-2` | Nisha Verma | `nisha@mehtarao.example` | `demo-nisha-2026` | Mehta & Rao Legal | `editor` | `A-ACQ-001` only (**denied** `A-RESTRICTED-002`) |
| `A-REVIEWER` | Kabir Das | `kabir@reviewer.example` | `demo-kabir-2026` | Mehta & Rao Legal | `invited_reviewer` | `A-ACQ-001` only |
| `B-MEMBER` | Leena Shah | `leena@iyermenon.example` | `demo-leena-2026` | Iyer & Menon Associates | `partner` | `B-MATTER-001` only (**denied** all Mehta & Rao cases) |

---

## Available Routes & Pages

- `/` — **Workspace Home**: Accessible cases, active demo user, and links to all five task areas.
- `/firms` — **Firms & Cases**: Firm team members, accessible cases, and invitation/role-change UI scaffolds.
- `/documents` — **Case Workspace & Documents**: Folders, imported source metadata, branches, activity, and a case-boundary tester (`403 Forbidden` on unauthorized cases).
- `/editor` — **Evidence-Linked Editor**: Placeholder agreement clauses, demo review table (effective date, liability cap, notice period), and placeholder comments.
- `/activity` — **Real-Time Editing & Recovery**: Simulated online/offline presence, save status, and conflict/recovery scaffolds.
- `/revisions` — **Revisions, Branches & Merge**: Branch list, review lifecycle badges, comparison/merge preview scaffolds.
- `/reviews` — **Review Requests**: Partner review queue scaffold.
- `/ai` — **AI Suggestions (Demo)**: Case-scoped rewrite request UI using `ai_cases.json` example data with accept/reject/cancel/retry/undo scaffolds.
- `/settings` — **Settings & Access Boundaries**: Live API/DB health indicator and demo account table.

---

## Implemented vs. Scaffolded in Phase 1

- **Implemented:** Monorepo structure, PostgreSQL schema + Alembic migration (`0001_initial_schema`), repeatable `seed.py` and `reset.py`, FastAPI health/identity/firm/case/document endpoints, server-side firm/case access enforcement (`403` on unauthorized case/document access), and navigable Next.js UI for all five task areas.
- **Scaffolded for Later Phases:** Real authentication/session cookies, single-use invitation tokens & role mutations, file upload/download/DOCX/PDF parsing, rich-text editing & citation extraction, WebSocket/CRDT real-time collaboration & offline IndexedDB conflict recovery, server-side three-way merge & partner approval mutations, and background AI worker/request-state transitions.

---

## Running Checks

- **Backend tests** (requires PostgreSQL configured in `.env`, migrated, and seeded):
  ```powershell
  Push-Location backend
  .\.venv\Scripts\pytest.exe -v
  Pop-Location
  ```
- **Frontend production build**:
  ```powershell
  Push-Location frontend
  npm run build
  Pop-Location
  ```

---

## Known Limitations

1. **Authentication:** `X-Demo-User-Id` header is a local-only convenience; real password/session authentication is not yet implemented.
2. **Encryption & File Storage:** Source documents are referenced by metadata (`source_manifest.json`) in Phase 1; binary upload, encryption-at-rest, and DOCX/PDF text extraction are pending.
3. **Real-Time Collaboration:** Presence and offline recovery on `/activity` are simulated UI scaffolds without WebSockets or CRDTs.
4. **Merge & Approvals:** Branch creation, partner-only approval enforcement, and three-way merges are pending backend implementation.
5. **AI Suggestions:** `/ai` runs in local demo mode only and does not call any external AI API or background queue yet.
#   I I T - K - i n t e r n s h i p - p r o j e c t - d e m o  
 