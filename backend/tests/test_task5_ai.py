from fastapi.testclient import TestClient
import pytest

from app.main import app
from scripts.seed import seed_workspace


@pytest.fixture(autouse=True, scope="module")
def reset_db_around_tests():
    seed_workspace(reset_first=True)
    yield
    seed_workspace(reset_first=True)


def _get_clause2_text(client: TestClient) -> tuple[str, str, list[dict]]:
    ed = client.get(
        "/api/v1/cases/A-ACQ-001/editor?branch_id=BR-A-ACQ-001-AMEND",
        headers={"X-Demo-User-Id": "A-EDITOR-1"},
    ).json()
    clause2 = next(c for c in ed["clauses"] if c["id"] == "clause-2")
    return ed["head_revision_id"], clause2["text"], ed["clauses"]


def test_ai_normal_accept_and_undo():
    with TestClient(app) as client:
        head_rev, c2_text, _ = _get_clause2_text(client)
        req = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Clarify liability cap wording",
                "selection_text": c2_text,
            },
        )
        assert req.status_code == 200
        req_data = req.json()
        assert req_data["status"] == "waiting_for_review"
        req_id = req_data["id"]

        acc = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert acc.status_code == 200
        assert acc.json()["status"] == "completed"

        undo = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "undo"},
        )
        assert undo.status_code == 200
        assert undo.json()["status"] == "undone"

        _, c2_after_undo, _ = _get_clause2_text(client)
        assert c2_after_undo == c2_text


def test_ai_delayed_result_blocked_after_document_edit():
    with TestClient(app) as client:
        head_rev, c2_text, clauses = _get_clause2_text(client)
        req = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Delayed rewrite",
                "selection_text": c2_text,
                "simulate_mode": "delay",
            },
        )
        assert req.status_code == 200
        req_id = req.json()["id"]

        # Edit and save document while AI is delayed
        updated_clauses = [dict(c) for c in clauses]
        for c in updated_clauses:
            if c["id"] == "clause-2":
                c["text"] = c["text"] + " [Edited during delay]"
        save_resp = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "summary": "Edit while AI delayed",
                "clauses": updated_clauses,
            },
        )
        assert save_resp.status_code == 200

        deliver = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "deliver"},
        )
        assert deliver.status_code == 200

        accept_stale = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert accept_stale.status_code == 409


def test_ai_duplicate_result_idempotency():
    with TestClient(app) as client:
        head_rev, c2_text, _ = _get_clause2_text(client)
        revs_before = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()["revisions"]

        req = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Duplicate delivery test",
                "selection_text": c2_text,
                "simulate_mode": "delay",
            },
        )
        assert req.status_code == 200
        req_id = req.json()["id"]

        d1 = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "deliver"},
        )
        assert d1.status_code == 200
        d2 = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "deliver"},
        )
        assert d2.status_code == 200
        assert len(d2.json()["suggestions"]) == 1

        a1 = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert a1.status_code == 200
        a2 = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert a2.status_code == 200

        revs_after = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()["revisions"]
        assert len(revs_after) == len(revs_before) + 1


def test_ai_cancelled_and_retry_old_reply():
    with TestClient(app) as client:
        head_rev, c2_text, _ = _get_clause2_text(client)
        req = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Cancel and retry test",
                "selection_text": c2_text,
                "simulate_mode": "delay",
            },
        )
        assert req.status_code == 200
        attempt1_id = req.json()["id"]

        # Cancel attempt 1 -> deliver and accept must both return 409
        cancel = client.post(
            f"/api/v1/ai/{attempt1_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "cancel"},
        )
        assert cancel.status_code == 200
        assert cancel.json()["status"] == "cancelled"

        deliv_cancelled = client.post(
            f"/api/v1/ai/{attempt1_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "deliver"},
        )
        assert deliv_cancelled.status_code == 409

        acc_cancelled = client.post(
            f"/api/v1/ai/{attempt1_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert acc_cancelled.status_code == 409

        # Retry creates attempt 2; delivering on attempt 1 is still blocked with 409
        retry = client.post(
            f"/api/v1/ai/{attempt1_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "retry"},
        )
        assert retry.status_code == 200
        assert retry.json()["attempt_number"] == 2

        deliv_old = client.post(
            f"/api/v1/ai/{attempt1_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "deliver", "attempt_number": 1},
        )
        assert deliv_old.status_code == 409


def test_ai_failed_then_retry_succeeds():
    with TestClient(app) as client:
        head_rev, c2_text, _ = _get_clause2_text(client)
        req = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Simulated failure test",
                "selection_text": c2_text,
                "simulate_mode": "fail",
            },
        )
        assert req.status_code == 200
        assert req.json()["status"] == "failed"
        failed_id = req.json()["id"]

        retry = client.post(
            f"/api/v1/ai/{failed_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "retry"},
        )
        assert retry.status_code == 200
        assert retry.json()["attempt_number"] == 2
        assert retry.json()["status"] == "waiting_for_review"


def test_ai_context_removed_untrusted_service_and_selection_edited_out():
    with TestClient(app) as client:
        # 1) Unauthorized target_service="external-untrusted" -> 403
        head_rev, c2_text, clauses = _get_clause2_text(client)
        untrusted = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Send to external",
                "selection_text": c2_text,
                "target_service": "external-untrusted",
            },
        )
        assert untrusted.status_code == 403

        # 2) CONTEXT_REMOVED: create context, create AI request, deactivate context -> accept 409
        ctx = client.post(
            "/api/v1/cases/A-ACQ-001/contexts",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"title": "Temp Rule", "instruction_text": "Use formal tone."},
        )
        assert ctx.status_code == 200
        ctx_id = ctx.json()["id"]

        req_ctx = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Rewrite with context",
                "selection_text": c2_text,
            },
        )
        assert req_ctx.status_code == 200
        req_ctx_id = req_ctx.json()["id"]

        deact = client.patch(
            f"/api/v1/contexts/{ctx_id}",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"is_active": False},
        )
        assert deact.status_code == 200

        acc_ctx_removed = client.post(
            f"/api/v1/ai/{req_ctx_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert acc_ctx_removed.status_code == 409

        # 3) Refusing silent overwrite when selection_text was edited out of the clause (409)
        req_sel = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Rewrite clause-2",
                "selection_text": c2_text,
            },
        )
        assert req_sel.status_code == 200
        req_sel_id = req_sel.json()["id"]

        # Replace clause-2 text completely so selection_text is no longer present
        new_clauses = [dict(c) for c in clauses]
        for c in new_clauses:
            if c["id"] == "clause-2":
                c["text"] = "Completely rewritten clause-2 text without original selection."
        save_new = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "summary": "Overwrite clause-2 text",
                "clauses": new_clauses,
            },
        )
        assert save_new.status_code == 200

        acc_missing_sel = client.post(
            f"/api/v1/ai/{req_sel_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"action": "accept"},
        )
        assert acc_missing_sel.status_code == 409


def test_ai_access_removed_blocks_accept():
    with TestClient(app) as client:
        head_rev, c2_text, _ = _get_clause2_text(client)
        req = client.post(
            "/api/v1/ai/rewrite",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
            json={
                "case_id": "A-ACQ-001",
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": head_rev,
                "clause_id": "clause-2",
                "instruction": "Nisha rewrite",
                "selection_text": c2_text,
            },
        )
        assert req.status_code == 200
        req_id = req.json()["id"]

        # Maya revokes Nisha
        revoke = client.post(
            "/api/v1/cases/A-ACQ-001/members",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "user_id": "A-EDITOR-2",
                "role": "editor",
                "invitation_status": "revoked",
            },
        )
        assert revoke.status_code == 200

        acc_revoked = client.post(
            f"/api/v1/ai/{req_id}/action",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
            json={"action": "accept"},
        )
        assert acc_revoked.status_code == 403
