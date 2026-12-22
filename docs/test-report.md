# Testing & Bug Report

Date: 2026-12-22

## Tools & Environment Verified
- **Jenkins:** Installed and running as a Windows service (`C:\Program Files\Jenkins`). A declarative pipeline is provided in [Jenkinsfile](../Jenkinsfile).
- **Selenium:** `selenium 4.55.0` with headless **Google Chrome** (`C:\Program Files\Google\Chrome\Application\chrome.exe`).
- **Pytest:** `pytest 8.4.2` (26 backend tests + 5 Selenium E2E tests).
- **Frontend:** Next.js 15.5.0 / TypeScript (`npx tsc --noEmit` & `npm run build`).

## Bugs Found & Fixed During Testing

| # | Area | Bug / Root Cause | Fix Applied |
| --- | --- | --- | --- |
| 1 | `document_service.py` (`preview_document`, `search_workspace`) | On Windows, `NamedTemporaryFile(delete=True)` held an exclusive file lock, raising `PermissionError` when `extract_text_paragraphs()` re-opened the decrypted temp file by path. | Switched to `NamedTemporaryFile(delete=False)` with explicit `try / finally` cleanup (`unlink(missing_ok=True)`). |
| 2 | `editor_service.py` (`get_editor_state`) | When `branch_id` was provided without `document_id`, the editor picked `docs[0]` alphabetically (so a newly uploaded `DOC-<hex>` file could replace the branch's real document and cause missing-clause delete conflicts on merge). | Resolved `effective_doc_id = document_id or branch.document_id` so branch editors default to their bound document. |
| 3 | `test_task3_collab.py` (`test_websocket_live_clause_edit_broadcast`) | Nisha's WebSocket waited for 2 initial presence frames instead of 1, causing the test to hang before Arjun sent `clause_edit`. | Updated the test to drain the single initial presence frame before broadcasting `clause_edit`. |

## Automated Test Results

### Backend Suite (`pytest -v --ignore=tests/selenium`)
- **26 passed, 0 failed** (Tasks 01–05: auth/sessions, encryption, validation, nested folders, case-scoped search, live WS revocation, bilingual Hindi DOCX round-trip, Fact Review Table + lawyer corrections, v2 replacement, unresolved comments, idempotent retries, smart 3-way offline recovery, DAG LCA repeated merges, exact-snapshot approvals, and all 8 `ai_cases.json` scenarios).

### Selenium E2E Suite (`pytest tests/selenium -v`)
- **5 passed, 0 failed** in `26.20s` (headless Google Chrome against live FastAPI + Next.js servers):
  1. `test_home_loads_and_shows_accessible_cases` — PASSED
  2. `test_access_boundaries_on_documents_page` — PASSED (Nisha denied `403` on Aravali; Leena denied `403` on Sahyadri)
  3. `test_editor_review_table_and_bilingual_hindi` — PASSED (verifies `15 June 2027` / `1 July 2027`, `INR 3,000,000` / `INR 5,000,000`, `Unknown` notice period, no `0 days`, and Hindi text `सूचना की अवधि अभी तय नहीं हुई है।`)
  4. `test_activity_websocket_live_presence` — PASSED (`Connected (Live)`)
  5. `test_revisions_reviews_ai_and_settings_pages` — PASSED

## Running via Jenkins
The Jenkins Windows service is running locally. To execute this pipeline in Jenkins:
1. Create a new **Pipeline** job in Jenkins.
2. Under **Pipeline → Definition**, select **Pipeline script from SCM** → **Git**.
3. Set the repository URL to `https://github.com/Prithviraj-Abnave/IIT-K-internship-project-demo.git`, branch `*/main`, and Script Path `Jenkinsfile`.
4. Click **Build Now**. Jenkins will run DB reset/seed, backend `pytest`, frontend `tsc` + `npm run build`, Selenium E2E tests, and publish JUnit XML reports from `test-results/*.xml`.
