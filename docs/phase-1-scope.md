# Phase 1 Scope & Limitations

## Implemented in Phase 1

1. **Monorepo Foundation**: Separate `frontend/` (Next.js + TypeScript) and `backend/` (FastAPI + SQLAlchemy + Alembic + PostgreSQL).
2. **Database Schema & Migrations**: Initial PostgreSQL schema covering users, firms, firm memberships, clients, cases, case memberships, folders, documents, document versions, branches, revisions, comments, review requests/approvals, AI requests/suggestions, and activity events.
3. **Repeatable Seed & Reset**: `backend/scripts/seed.py` and `backend/scripts/reset.py` load the fictional firms, clients, cases, users, permissions, and placeholder document metadata from `seed_data.json` and `source_manifest.json`.
4. **Server-Side Access Boundaries**: `GET /api/v1/cases`, `GET /api/v1/cases/{case_id}`, and `GET /api/v1/documents/{document_id}` enforce `X-Demo-User-Id` case membership checks on the backend.
5. **Navigable UI Shell & Task Pages**: Shared sidebar/header shell with live demo-user selector, firm/case context, and dedicated pages for all five task areas.

## Scaffolded for Later Phases (Not Yet Functional)

- **Authentication**: Uses a local-only `X-Demo-User-Id` header switcher; no password login, JWT, or session cookies yet.
- **Invitations & Role Management**: UI affordances on `/firms` are labeled as Phase 1 scaffolds; single-use invitation tokens and role mutations are not yet wired.
- **Document Upload / Preview / Download / Rename / Move**: `/documents` displays real seeded metadata and access boundaries, while file upload, DOCX/PDF parsing, download streaming, and folder mutations are UI scaffolds.
- **Evidence-Linked Editor**: `/editor` displays placeholder agreement clauses, a demo review table (effective date, liability cap, notice period), and placeholder comments. Real DOCX/PDF extraction and rich-text editing are not yet implemented.
- **Real-Time Collaboration & Recovery**: `/activity` (and editor collaboration panel) shows participant presence, save status, and conflict/recovery UI scaffolds without WebSockets/CRDTs or offline IndexedDB queueing.
- **Revisions, Branches, Reviews & Merge**: `/revisions` and `/reviews` display seeded branch/revision/review placeholders and diff/merge preview scaffolds; server-side three-way merge and partner approval mutations are future work.
- **AI Suggestions**: `/ai` renders a demo-mode rewrite workflow (`ai_cases.json` scenarios) with accept/reject/cancel/retry/undo controls as UI scaffolds; no external AI API or background worker is invoked.
