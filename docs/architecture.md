# Architecture Overview

## Monorepo Layout

- `frontend/`: Next.js 15 (App Router), React 19, TypeScript. Communicates with the FastAPI backend over typed HTTP JSON and WebSocket endpoints.
- `backend/`: Python 3.11+, FastAPI, SQLAlchemy 2.x, Alembic migrations (`0001`–`0003`), `psycopg` (v3), `cryptography`, `python-docx`, `pypdf`, and Pytest.
- `sources/`, `seed_data.json`, `source_manifest.json`, `ai_cases.json`: Provided assignment input data and source documents.

## Modular Backend Design

`WorkspaceService` acts as a thin facade composing single-responsibility domain services:
- `security.py`: PBKDF2-HMAC-SHA256 password hashing, session token hashing, Fernet encryption-at-rest, and upload magic-byte/size validation.
- `base_service.py`: Dual authentication resolution (Bearer `UserSession` token or local `X-Demo-User-Id` header) and server-side `_require_firm_partner` / `_require_case_access` guards.
- `auth_service.py`: Login/logout, single-use expiring invitations, case/firm role mutations, and instant WebSocket revocation on access removal.
- `document_service.py`: Encrypted file storage (`.enc`), decrypted streaming/inline PDF view (`Cache-Control: no-store`), nested folder hierarchy, case-scoped search, and v2 source-replacement activation.
- `doc_rich.py`: Rich DOCX block/run parser and exporter (Title, Headings, Bullet/Numbered lists, Bold/Italic, Devanagari Hindi) and structured fact extraction (`effective_date`, `liability_cap`, `Unknown` notice period).
- `editor_service.py`: Document-scoped editor state, lawyer fact corrections (distinct from partner approval), and branch-scoped + paragraph-anchored comments (`resolved` / `unresolved`).
- `merge_engine.py` & `merge_service.py`: Revision DAG Lowest Common Ancestor (LCA) traversal, move/delete/comment-aware 3-way diff, exact combined-snapshot approval locking (`source + target + merged_content_hash`), and single-transaction atomic merges with `MergeConflictLog`.
- `collab_engine.py` & `collab_service.py`: Clause-level 3-way offline merge engine preserving non-conflicting edits while surfacing same-clause conflicts.
- `ai_service.py`: Async AI rewrite state machine (`queued`, `running`, `waiting_for_review`, `completed`, `failed`, `cancelled`), attempt isolation, sourced `CaseContext` governance, and AI service allowlist.
