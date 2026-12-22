from fastapi.testclient import TestClient
import pytest

from app.main import app
from scripts.seed import seed_workspace


@pytest.fixture(autouse=True, scope="module")
def reset_db_around_tests():
    seed_workspace(reset_first=True)
    yield
    seed_workspace(reset_first=True)


def test_websocket_live_clause_edit_broadcast():
    with TestClient(app) as client:
        with client.websocket_connect(
            "/api/v1/ws/cases/A-ACQ-001?user_id=A-EDITOR-1"
        ) as ws_arjun:
            with client.websocket_connect(
                "/api/v1/ws/cases/A-ACQ-001?user_id=A-EDITOR-2"
            ) as ws_nisha:
                # Drain initial presence frame on Nisha's socket
                init_msg = ws_nisha.receive_json()
                assert init_msg["type"] in {"presence", "presence_snapshot", "presence_update"}

                ws_arjun.send_json(
                    {
                        "type": "clause_edit",
                        "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                        "branch_id": "BR-A-ACQ-001-AMEND",
                        "clause_id": "clause-1",
                        "heading": "1. Effective Date",
                        "text": "Live edited effective date text.",
                        "sent_at_ms": 1700000000000,
                    }
                )

                received = None
                for _ in range(5):
                    msg = ws_nisha.receive_json()
                    if msg.get("type") == "clause_edit":
                        received = msg
                        break

                assert received is not None
                assert received["user_id"] == "A-EDITOR-1"
                assert received["clause_id"] == "clause-1"
                assert received["text"] == "Live edited effective date text."


def test_idempotent_request_id_revision_save():
    with TestClient(app) as client:
        before = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        branch_revs_before = [
            r for r in before["revisions"] if r["branch_id"] == "BR-A-ACQ-001-AMEND"
        ]

        ed = client.get(
            "/api/v1/cases/A-ACQ-001/editor?branch_id=BR-A-ACQ-001-AMEND",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        clauses = ed["clauses"]
        clauses[0]["text"] = clauses[0]["text"] + " [Idempotent Edit]"

        payload = {
            "branch_id": "BR-A-ACQ-001-AMEND",
            "base_revision_id": ed["head_revision_id"],
            "summary": "Idempotent save",
            "clauses": clauses,
            "request_id": "req-idem-1",
        }

        resp1 = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json=payload,
        )
        assert resp1.status_code == 200
        rev1_id = resp1.json()["id"]

        resp2 = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json=payload,
        )
        assert resp2.status_code == 200
        assert resp2.json()["id"] == rev1_id

        after = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        branch_revs_after = [
            r for r in after["revisions"] if r["branch_id"] == "BR-A-ACQ-001-AMEND"
        ]
        assert len(branch_revs_after) == len(branch_revs_before) + 1


def test_smart_three_way_offline_recovery_and_conflict():
    with TestClient(app) as client:
        # Create a clean branch from main for this 3-way test
        revs_state = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        main_branch = next(b for b in revs_state["branches"] if b["is_default"])

        br_resp = client.post(
            "/api/v1/cases/A-ACQ-001/branches",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "name": "offline-smart-merge-test",
                "base_revision_id": main_branch["head_revision_id"],
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
            },
        )
        assert br_resp.status_code == 200
        branch_id = br_resp.json()["id"]
        base_rev_id = br_resp.json()["head_revision_id"]

        ed_base = client.get(
            f"/api/v1/cases/A-ACQ-001/editor?branch_id={branch_id}",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        base_clauses = ed_base["clauses"]

        # Maya edits Clause 3 on server
        maya_clauses = [dict(c) for c in base_clauses]
        for c in maya_clauses:
            if c["id"] == "clause-3":
                c["text"] = "Maya server edit to Clause 3."

        maya_save = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "branch_id": branch_id,
                "base_revision_id": base_rev_id,
                "summary": "Maya server edit on clause-3",
                "clauses": maya_clauses,
            },
        )
        assert maya_save.status_code == 200

        # Arjun edits Clause 1 offline from base_rev_id -> smart_merge succeeds
        arjun_clauses = [dict(c) for c in base_clauses]
        for c in arjun_clauses:
            if c["id"] == "clause-1":
                c["text"] = "Arjun offline edit to Clause 1."

        arjun_rec = client.post(
            "/api/v1/cases/A-ACQ-001/recovery/resolve",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": branch_id,
                "base_revision_id": base_rev_id,
                "resolution": "smart_merge",
                "local_clauses": arjun_clauses,
                "summary": "Arjun smart merge",
            },
        )
        assert arjun_rec.status_code == 200
        merged_by_id = {c["id"]: c["text"] for c in arjun_rec.json()["clauses"]}
        assert merged_by_id["clause-1"] == "Arjun offline edit to Clause 1."
        assert merged_by_id["clause-3"] == "Maya server edit to Clause 3."

        # Nisha also edits Clause 1 differently offline from base_rev_id -> 409 conflict
        nisha_clauses = [dict(c) for c in base_clauses]
        for c in nisha_clauses:
            if c["id"] == "clause-1":
                c["text"] = "Nisha conflicting offline edit to Clause 1."

        nisha_rec = client.post(
            "/api/v1/cases/A-ACQ-001/recovery/resolve",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
            json={
                "branch_id": branch_id,
                "base_revision_id": base_rev_id,
                "resolution": "smart_merge",
                "local_clauses": nisha_clauses,
                "summary": "Nisha conflicting smart merge",
            },
        )
        assert nisha_rec.status_code == 409
        detail = nisha_rec.json()["error"]["message"]
        conflicts = detail["conflicts"]
        assert len(conflicts) >= 1
        c1_conf = next(c for c in conflicts if c["clause_id"] == "clause-1")
        assert c1_conf["local_text"] == "Nisha conflicting offline edit to Clause 1."
        assert c1_conf["server_text"] == "Arjun offline edit to Clause 1."
