from fastapi.testclient import TestClient
import pytest

from app.main import app
from scripts.seed import seed_workspace


@pytest.fixture(autouse=True, scope="module")
def reset_db_around_tests():
    seed_workspace(reset_first=True)
    yield
    seed_workspace(reset_first=True)


def test_invitations_roles_and_case_creation():
    with TestClient(app) as client:
        # Non-partner cannot invite
        resp = client.post(
            "/api/v1/firms/FIRM-A/invitations",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "full_name": "Blocked Invite",
                "email": "blocked@example.com",
                "role": "editor",
            },
        )
        assert resp.status_code == 403

        # Partner creates an expired invitation -> accept returns 410
        expired_resp = client.post(
            "/api/v1/firms/FIRM-A/invitations",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "full_name": "Expired Guest",
                "email": "expired@example.com",
                "role": "invited_reviewer",
                "expires_in_hours": -2,
            },
        )
        assert expired_resp.status_code == 200
        expired_token = expired_resp.json()["token"]
        assert client.post(f"/api/v1/invitations/{expired_token}/accept").status_code == 410

        # Partner creates valid single-use invitation -> first accept succeeds, second returns 409
        inv_resp = client.post(
            "/api/v1/firms/FIRM-A/invitations",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "full_name": "Riya Patel",
                "email": "riya@reviewer.example",
                "role": "invited_reviewer",
                "case_id": "A-ACQ-001",
                "expires_in_hours": 24,
            },
        )
        assert inv_resp.status_code == 200
        token = inv_resp.json()["token"]

        accept_1 = client.post(f"/api/v1/invitations/{token}/accept")
        assert accept_1.status_code == 200
        assert accept_1.json()["firm_role"] == "invited_reviewer"

        accept_2 = client.post(f"/api/v1/invitations/{token}/accept")
        assert accept_2.status_code == 409

        # Partner creates a new case
        case_resp = client.post(
            "/api/v1/firms/FIRM-A/cases",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "title": "Test Acquisition Matter",
                "client_name": "Sahyadri Components Private Limited",
                "is_restricted": False,
            },
        )
        assert case_resp.status_code == 200
        assert case_resp.json()["title"] == "Test Acquisition Matter"


def test_documents_editor_reviews_and_merge_lifecycle():
    with TestClient(app) as client:
        # Invited reviewer can preview & comment, but cannot upload or save revisions
        prev_resp = client.get(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/preview",
            headers={"X-Demo-User-Id": "A-REVIEWER"},
        )
        assert prev_resp.status_code == 200
        assert len(prev_resp.json()["paragraphs"]) > 0

        cmt_resp = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/comments",
            headers={"X-Demo-User-Id": "A-REVIEWER"},
            json={"anchor_location": "clause-1", "body": "Reviewer checked effective date."},
        )
        assert cmt_resp.status_code == 200

        upload_blocked = client.post(
            "/api/v1/cases/A-ACQ-001/documents",
            headers={"X-Demo-User-Id": "A-REVIEWER"},
            files={"file": ("note.txt", b"hello", "text/plain")},
        )
        assert upload_blocked.status_code == 403

        # Editor uploads a file, downloads it, and renames it
        up_resp = client.post(
            "/api/v1/cases/A-ACQ-001/documents",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            files={"file": ("supplement.txt", b"Supplemental clause text", "text/plain")},
            data={"title": "Supplemental Note"},
        )
        assert up_resp.status_code == 200
        new_doc_id = up_resp.json()["id"]

        dl_resp = client.get(
            f"/api/v1/documents/{new_doc_id}/download",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert dl_resp.status_code == 200
        assert b"Supplemental clause text" in dl_resp.content

        # Editor cannot approve review request
        deny_approve = client.post(
            "/api/v1/reviews/RR-A-ACQ-001-01/decision",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"decision": "Approved", "approved_revision_id": "REV-A-ACQ-001-002"},
        )
        assert deny_approve.status_code == 403

        # Partner approves exact head REV-A-ACQ-001-002
        ok_approve = client.post(
            "/api/v1/reviews/RR-A-ACQ-001-01/decision",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"decision": "Approved", "approved_revision_id": "REV-A-ACQ-001-002"},
        )
        assert ok_approve.status_code == 200
        assert ok_approve.json()["is_head_approved"] is True

        # Editor saves a new revision on the branch -> invalidates prior approval!
        ed_state = client.get(
            "/api/v1/cases/A-ACQ-001/editor?branch_id=BR-A-ACQ-001-AMEND",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        clauses = ed_state["clauses"]
        clauses[0]["text"] = clauses[0]["text"] + " [Updated after approval]"
        save_resp = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": ed_state["head_revision_id"],
                "summary": "Edit after approval",
                "clauses": clauses,
            },
        )
        assert save_resp.status_code == 200
        new_head = save_resp.json()["id"]

        # Merge MUST be blocked until partner re-approves new head
        blocked_merge = client.post(
            "/api/v1/branches/BR-A-ACQ-001-AMEND/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={},
        )
        assert blocked_merge.status_code == 409

        # Partner re-approves new head & merges cleanly
        reapprove = client.post(
            "/api/v1/reviews/RR-A-ACQ-001-01/decision",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"decision": "Approved", "approved_revision_id": new_head},
        )
        assert reapprove.status_code == 200

        merge_ok = client.post(
            "/api/v1/branches/BR-A-ACQ-001-AMEND/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={},
        )
        assert merge_ok.status_code == 200
        assert merge_ok.json()["merged"] is True

        # Export DOCX
        exp = client.get(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/export",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        )
        assert exp.status_code == 200
        assert len(exp.content) > 500


def test_ai_safeguards_and_offline_recovery():
    with TestClient(app) as client:
        # Cancel blocks accept
        ai_req = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "instruction": "Clarify notice clause",
                "selection_text": "The Seller's aggregate liability under this agreement shall not exceed INR 3,000,000.",
            },
        )
        assert ai_req.status_code == 200
        req_id = ai_req.json()["id"]

        cancel_resp = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "cancel"},
        )
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"

        accept_cancelled = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert accept_cancelled.status_code == 409

        # Retry produces attempt 2
        retry_resp = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "retry"},
        )
        assert retry_resp.status_code == 200
        assert retry_resp.json()["attempt_number"] == 2

        # Context change invalidates pending proposals
        attempt2_id = retry_resp.json()["id"]
        ctx_resp = client.patch(
            "/api/v1/cases/A-ACQ-001/context",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"context_instruction": "Updated private rule"},
        )
        assert ctx_resp.status_code == 200

        accept_after_ctx = client.post(
            f"/api/v1/ai/{attempt2_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert accept_after_ctx.status_code == 409

        # Offline recovery branch creation
        rec_resp = client.post(
            "/api/v1/cases/A-ACQ-001/recovery/resolve",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": "BR-A-ACQ-001-AMEND",
                "resolution": "create_recovery_branch",
                "local_clauses": [
                    {"id": "clause-1", "heading": "1. Recovered", "text": "Offline draft text"}
                ],
                "summary": "Offline recovery test",
            },
        )
        assert rec_resp.status_code == 200

