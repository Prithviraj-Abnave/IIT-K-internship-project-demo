import io

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
import pytest

from app.main import app
from scripts.seed import seed_workspace


@pytest.fixture(autouse=True, scope="module")
def reset_db_around_tests():
    seed_workspace(reset_first=True)
    yield
    seed_workspace(reset_first=True)


def test_bilingual_docx_round_trip():
    hindi_line = "सूचना की अवधि अभी तय नहीं हुई है।"
    with TestClient(app) as client:
        ed_resp = client.get(
            "/api/v1/cases/A-ACQ-001/editor?document_id=DOC-A-ACQ-001-SRC-CLIENT-NOTE",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert ed_resp.status_code == 200
        ed = ed_resp.json()
        branch_id = ed["branch_id"]

        all_text = "\n".join(
            [c["heading"] + "\n" + c["text"] for c in ed["clauses"]]
        )
        assert hindi_line in all_text

        # Export DOCX
        exp_resp = client.get(
            f"/api/v1/documents/DOC-A-ACQ-001-SRC-CLIENT-NOTE/export?branch_id={branch_id}",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert exp_resp.status_code == 200
        assert len(exp_resp.content) > 500

        # Re-parse with python-docx
        parsed = DocxDocument(io.BytesIO(exp_resp.content))
        para_texts = [p.text for p in parsed.paragraphs if p.text.strip()]
        assert any(hindi_line in t for t in para_texts)

        style_names = [p.style.name for p in parsed.paragraphs if p.style and p.style.name]
        assert any("Heading" in s for s in style_names)
        assert any("List" in s for s in style_names)

        has_bold = any(r.bold for p in parsed.paragraphs for r in p.runs)
        has_italic = any(r.italic for p in parsed.paragraphs for r in p.runs)
        assert has_bold or has_italic


def test_structured_review_table_and_lawyer_correction():
    with TestClient(app) as client:
        ed_resp = client.get(
            "/api/v1/cases/A-ACQ-001/editor?document_id=DOC-A-ACQ-001-SRC-AGREEMENT",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert ed_resp.status_code == 200
        facts = {f["detail_key"]: f for f in ed_resp.json()["facts"]}

        eff = facts["effective_date"]
        assert "15 June 2027" in eff["value_found"]
        assert "1 July 2027" in eff["value_found"]
        assert eff["status"] == "Different values — needs review"

        cap = facts["liability_cap"]
        assert "INR 3,000,000" in cap["value_found"]
        assert "INR 5,000,000" in cap["value_found"]

        notice = facts["notice_period"]
        assert "Unknown" in notice["value_found"]
        assert "0 days" not in notice["value_found"]

        # Lawyer saves correction for liability_cap
        corr_resp = client.post(
            "/api/v1/cases/A-ACQ-001/facts",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "document_id": "DOC-A-ACQ-001-SRC-AGREEMENT",
                "detail_key": "liability_cap",
                "correction_value": "INR 4,000,000",
                "correction_note": "Negotiated midpoint pending partner sign-off",
            },
        )
        assert corr_resp.status_code == 200
        updated_facts = {f["detail_key"]: f for f in corr_resp.json()}
        assert updated_facts["liability_cap"]["correction_value"] == "INR 4,000,000"
        assert updated_facts["liability_cap"]["is_partner_approved"] is False


def test_activate_replacement_preserves_archived_v1():
    with TestClient(app) as client:
        act_resp = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/activate-replacement?version_number=2",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        )
        assert act_resp.status_code == 200
        doc = act_resp.json()
        assert doc["current_version_number"] == 2
        versions = {v["version_number"]: v for v in doc["versions"]}
        assert versions[1]["is_archived"] is True

        # v1 remains accessible via ?version_number=1 (not redirected to v2)
        prev_v1 = client.get(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/preview?version_number=1",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert prev_v1.status_code == 200
        assert prev_v1.json()["version_number"] == 1

        dl_v1 = client.get(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/download?version_number=1",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert dl_v1.status_code == 200

        # Check source_links mark older version
        ed_resp = client.get(
            "/api/v1/cases/A-ACQ-001/editor?document_id=DOC-A-ACQ-001-SRC-AGREEMENT",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert ed_resp.status_code == 200
        all_links = [
            lnk
            for f in ed_resp.json()["facts"]
            for lnk in f["source_links"]
            if lnk["document_id"] == "DOC-A-ACQ-001-SRC-AGREEMENT"
        ]
        assert any(lnk["is_older_version"] is True for lnk in all_links)


def test_comment_anchoring_becomes_unresolved_when_clause_deleted():
    with TestClient(app) as client:
        cmt_resp = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/comments",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "anchor_location": "clause-2",
                "branch_id": "BR-A-ACQ-001-AMEND",
                "body": "Keep track of clause-2 liability wording.",
            },
        )
        assert cmt_resp.status_code == 200
        cmt_id = cmt_resp.json()["id"]

        # Load current editor state on BR-A-ACQ-001-AMEND and delete clause-2
        ed = client.get(
            "/api/v1/cases/A-ACQ-001/editor?branch_id=BR-A-ACQ-001-AMEND",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        remaining = [c for c in ed["clauses"] if c["id"] != "clause-2"]
        assert len(remaining) < len(ed["clauses"])

        rev_resp = client.post(
            "/api/v1/documents/DOC-A-ACQ-001-SRC-AGREEMENT/revisions",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={
                "branch_id": "BR-A-ACQ-001-AMEND",
                "base_revision_id": ed["head_revision_id"],
                "summary": "Delete clause-2",
                "clauses": remaining,
            },
        )
        assert rev_resp.status_code == 200

        ed_after = client.get(
            "/api/v1/cases/A-ACQ-001/editor?branch_id=BR-A-ACQ-001-AMEND",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        ).json()
        matching = [c for c in ed_after["comments"] if c["id"] == cmt_id]
        assert len(matching) == 1
        assert matching[0]["anchor_status"] == "unresolved"
