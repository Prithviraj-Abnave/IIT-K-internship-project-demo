from fastapi.testclient import TestClient
import pytest

from app.main import app
from scripts.seed import seed_workspace


@pytest.fixture(autouse=True, scope="module")
def reset_db_around_tests():
    seed_workspace(reset_first=True)
    yield
    seed_workspace(reset_first=True)


def test_dag_lca_repeated_merges():
    with TestClient(app) as client:
        revs_state = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        main_branch = next(b for b in revs_state["branches"] if b["is_default"])
        main_id = main_branch["id"]
        initial_main_head = main_branch["head_revision_id"]

        # Create a feature branch from main
        br_resp = client.post(
            "/api/v1/cases/A-ACQ-001/branches",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "name": "dag-lca-feature",
                "base_revision_id": initial_main_head,
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
            },
        )
        assert br_resp.status_code == 200
        branch_id = br_resp.json()["id"]

        # Edit clause-1 on branch
        ed_br = client.get(
            f"/api/v1/cases/A-ACQ-001/editor?branch_id={branch_id}",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        c_br_1 = [dict(c) for c in ed_br["clauses"]]
        c_br_1[0]["text"] = "Branch edit 1 on clause-1."
        rev1 = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": branch_id,
                "base_revision_id": ed_br["head_revision_id"],
                "summary": "Branch edit 1",
                "clauses": c_br_1,
            },
        ).json()

        # Create review request, approve, and merge into main (Merge 1)
        rr = client.post(
            "/api/v1/cases/A-ACQ-001/review-requests",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "source_branch_id": branch_id,
                "target_branch_id": main_id,
                "title": "LCA Repeated Merge Review",
            },
        ).json()
        rr_id = rr["id"]

        app1 = client.post(
            f"/api/v1/reviews/{rr_id}/decision",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "decision": "Approved",
                "approved_revision_id": rev1["id"],
                "target_revision_id": initial_main_head,
            },
        )
        assert app1.status_code == 200

        merge1 = client.post(
            f"/api/v1/branches/{branch_id}/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"target_branch_id": main_id},
        )
        assert merge1.status_code == 200
        assert merge1.json()["merged"] is True
        merge1_rev_id = merge1.json()["merge_revision_id"]

        # Now make new edits on BOTH branch (clause-1) and main (clause-3)
        ed_br2 = client.get(
            f"/api/v1/cases/A-ACQ-001/editor?branch_id={branch_id}",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        c_br_2 = [dict(c) for c in ed_br2["clauses"]]
        c_br_2[0]["text"] = "Branch edit 2 on clause-1."
        rev2 = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": branch_id,
                "base_revision_id": ed_br2["head_revision_id"],
                "summary": "Branch edit 2",
                "clauses": c_br_2,
            },
        ).json()

        ed_main = client.get(
            f"/api/v1/cases/A-ACQ-001/editor?branch_id={main_id}",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        c_main_2 = [dict(c) for c in ed_main["clauses"]]
        for c in c_main_2:
            if c["id"] == "clause-3":
                c["text"] = "Main edit 2 on clause-3."
        main_rev2 = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "branch_id": main_id,
                "base_revision_id": merge1_rev_id,
                "summary": "Main edit 2",
                "clauses": c_main_2,
            },
        ).json()

        # Diff must pick rev1 (the Merge 1 ancestor on source), NOT initial_main_head!
        diff_resp = client.get(
            f"/api/v1/branches/{branch_id}/diff?target_branch_id={main_id}",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        )
        assert diff_resp.status_code == 200
        diff_data = diff_resp.json()
        assert diff_data["base_revision_id"] != initial_main_head
        assert diff_data["base_revision_id"] == rev1["id"]
        assert diff_data["has_conflicts"] is False

        # Approve and Merge 2 cleanly
        app2 = client.post(
            f"/api/v1/reviews/{rr_id}/decision",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "decision": "Approved",
                "approved_revision_id": rev2["id"],
                "target_revision_id": main_rev2["id"],
            },
        )
        assert app2.status_code == 200

        merge2 = client.post(
            f"/api/v1/branches/{branch_id}/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"target_branch_id": main_id},
        )
        assert merge2.status_code == 200
        assert merge2.json()["merged"] is True

        # Both edits must be present on main
        ed_final = client.get(
            f"/api/v1/cases/A-ACQ-001/editor?branch_id={main_id}",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        final_by_id = {c["id"]: c["text"] for c in ed_final["clauses"]}
        assert final_by_id["clause-1"] == "Branch edit 2 on clause-1."
        assert final_by_id["clause-3"] == "Main edit 2 on clause-3."


def test_exact_snapshot_approval_invalidation_and_history():
    with TestClient(app) as client:
        revs_state = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        main_branch = next(b for b in revs_state["branches"] if b["is_default"])
        main_id = main_branch["id"]
        m1_head = main_branch["head_revision_id"]

        br_resp = client.post(
            "/api/v1/cases/A-ACQ-001/branches",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "name": "snapshot-invalidation-branch",
                "base_revision_id": m1_head,
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
            },
        ).json()
        branch_id = br_resp["id"]

        # Edit clause-1 on branch
        ed_br = client.get(
            f"/api/v1/cases/A-ACQ-001/editor?branch_id={branch_id}",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        c_br = [dict(c) for c in ed_br["clauses"]]
        c_br[0]["text"] = "Branch conflicting text for clause-1."
        br_rev = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": branch_id,
                "base_revision_id": ed_br["head_revision_id"],
                "summary": "Branch edit clause-1",
                "clauses": c_br,
            },
        ).json()

        rr = client.post(
            "/api/v1/cases/A-ACQ-001/review-requests",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "source_branch_id": branch_id,
                "target_branch_id": main_id,
                "title": "Snapshot Invalidation Review",
            },
        ).json()
        rr_id = rr["id"]

        # 1) Approve against main head M1
        app_m1 = client.post(
            f"/api/v1/reviews/{rr_id}/decision",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "decision": "Approved",
                "approved_revision_id": br_rev["id"],
                "target_revision_id": m1_head,
                "request_id": "req-approve-1",
            },
        )
        assert app_m1.status_code == 200

        # Idempotent approval retry with same request_id
        app_m1_dup = client.post(
            f"/api/v1/reviews/{rr_id}/decision",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "decision": "Approved",
                "approved_revision_id": br_rev["id"],
                "target_revision_id": m1_head,
                "request_id": "req-approve-1",
            },
        )
        assert app_m1_dup.status_code == 200
        assert len(app_m1_dup.json()["approvals"]) == 1

        # 2) Edit main to M2 (creating a conflict on clause-1) WITHOUT touching source branch
        ed_main = client.get(
            f"/api/v1/cases/A-ACQ-001/editor?branch_id={main_id}",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        c_main = [dict(c) for c in ed_main["clauses"]]
        c_main[0]["text"] = "Main M2 conflicting text for clause-1."
        m2_rev = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "branch_id": main_id,
                "base_revision_id": m1_head,
                "summary": "Main edit to M2",
                "clauses": c_main,
            },
        ).json()

        # Merge MUST be blocked with 409 because target moved M1 -> M2
        blocked_m2 = client.post(
            f"/api/v1/branches/{branch_id}/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"target_branch_id": main_id},
        )
        assert blocked_m2.status_code == 409

        # 3) Approve against M2 with conflict resolution R1
        r1 = {"clause-1": "Resolution R1 chosen wording."}
        r2 = {"clause-1": "Resolution R2 DIFFERENT wording."}
        app_r1 = client.post(
            f"/api/v1/reviews/{rr_id}/decision",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "decision": "Approved",
                "approved_revision_id": br_rev["id"],
                "target_revision_id": m2_rev["id"],
                "resolutions": r1,
                "request_id": "req-approve-2",
            },
        )
        assert app_r1.status_code == 200
        # ReviewApproval history retains multiple rows (not overwritten)
        assert len(app_r1.json()["approvals"]) == 2

        # 4) Call merge with different resolution R2 -> blocked with 409!
        blocked_r2 = client.post(
            f"/api/v1/branches/{branch_id}/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={"target_branch_id": main_id, "resolutions": r2},
        )
        assert blocked_r2.status_code == 409

        # 5) Atomic crash recovery: simulate_crash_before_commit=True rolls back completely
        with TestClient(app, raise_server_exceptions=False) as crash_client:
            crash_resp = crash_client.post(
                f"/api/v1/branches/{branch_id}/merge",
                headers={"X-Demo-User-Id": "A-PARTNER"},
                json={
                    "target_branch_id": main_id,
                    "resolutions": r1,
                    "request_id": "req-merge-atomic-1",
                    "simulate_crash_before_commit": True,
                },
            )
            assert crash_resp.status_code == 500

        # Verify main head and ReviewRequest.status remained intact
        state_after_crash = client.get(
            "/api/v1/cases/A-ACQ-001/revisions",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        ).json()
        main_after_crash = next(b for b in state_after_crash["branches"] if b["id"] == main_id)
        rr_after_crash = next(r for r in state_after_crash["review_requests"] if r["id"] == rr_id)
        assert main_after_crash["head_revision_id"] == m2_rev["id"]
        assert rr_after_crash["status"] == "Approved"

        # 6) Retry merge without crash using same request_id -> succeeds, and duplicate request_id is idempotent
        merge_ok = client.post(
            f"/api/v1/branches/{branch_id}/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "target_branch_id": main_id,
                "resolutions": r1,
                "request_id": "req-merge-atomic-1",
            },
        )
        assert merge_ok.status_code == 200
        assert merge_ok.json()["merged"] is True
        merge_rev_id = merge_ok.json()["merge_revision_id"]

        merge_idem = client.post(
            f"/api/v1/branches/{branch_id}/merge",
            headers={"X-Demo-User-Id": "A-PARTNER"},
            json={
                "target_branch_id": main_id,
                "resolutions": r1,
                "request_id": "req-merge-atomic-1",
            },
        )
        assert merge_idem.status_code == 200
        assert merge_idem.json()["merge_revision_id"] == merge_rev_id
