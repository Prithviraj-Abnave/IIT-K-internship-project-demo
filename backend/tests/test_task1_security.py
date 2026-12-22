from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.config import ROOT_DIR
from app.main import app
from scripts.seed import seed_workspace


@pytest.fixture(autouse=True, scope="module")
def reset_db_around_tests():
    seed_workspace(reset_first=True)
    yield
    seed_workspace(reset_first=True)


def test_auth_login_bearer_and_logout():
    with TestClient(app) as client:
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "maya@mehtarao.example", "password": "wrong-password"},
        )
        assert bad_login.status_code == 401

        good_login = client.post(
            "/api/v1/auth/login",
            json={"email": "maya@mehtarao.example", "password": "demo-maya-2026"},
        )
        assert good_login.status_code == 200
        token = good_login.json()["access_token"]
        assert good_login.json()["user"]["id"] == "A-PARTNER"

        me_resp = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
        assert me_resp.status_code == 200
        assert me_resp.json()["user"]["id"] == "A-PARTNER"

        logout_resp = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert logout_resp.status_code == 200

        me_after_logout = client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert me_after_logout.status_code == 401


def test_encrypted_upload_download_preview_and_validation():
    with TestClient(app) as client:
        secret_marker = "SECRET_TEST_MARKER_991"
        up_resp = client.post(
            "/api/v1/cases/A-ACQ-001/documents",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            files={"file": ("secret_note.txt", secret_marker.encode("utf-8"), "text/plain")},
            data={"title": "Encrypted Secret Note"},
        )
        assert up_resp.status_code == 200
        doc = up_resp.json()
        doc_id = doc["id"]
        v1 = doc["versions"][0]
        assert v1["is_encrypted"] is True

        # Raw .enc file on disk must NOT contain plaintext secret marker
        enc_path = ROOT_DIR / v1["source_path"]
        assert enc_path.exists()
        raw_bytes = enc_path.read_bytes()
        assert secret_marker.encode("utf-8") not in raw_bytes

        # Download & preview must decrypt and return the marker
        dl_resp = client.get(
            f"/api/v1/documents/{doc_id}/download",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert dl_resp.status_code == 200
        assert secret_marker.encode("utf-8") in dl_resp.content

        prev_resp = client.get(
            f"/api/v1/documents/{doc_id}/preview",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
        )
        assert prev_resp.status_code == 200
        assert any(secret_marker in p for p in prev_resp.json()["paragraphs"])

        # Reject .exe extension
        exe_resp = client.post(
            "/api/v1/cases/A-ACQ-001/documents",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        )
        assert exe_resp.status_code == 400

        # Reject fake .pdf without %PDF header
        fake_pdf_resp = client.post(
            "/api/v1/cases/A-ACQ-001/documents",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            files={"file": ("fake.pdf", b"NOT_A_PDF_HEADER", "application/pdf")},
        )
        assert fake_pdf_resp.status_code == 400


def test_nested_folders_and_move_to_root():
    with TestClient(app) as client:
        parent_resp = client.post(
            "/api/v1/cases/A-ACQ-001/folders",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"name": "Parent Folder"},
        )
        assert parent_resp.status_code == 200
        parent_id = parent_resp.json()["id"]

        child_resp = client.post(
            "/api/v1/cases/A-ACQ-001/folders",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"name": "Child Folder", "parent_folder_id": parent_id},
        )
        assert child_resp.status_code == 200
        child_id = child_resp.json()["id"]
        assert child_resp.json()["parent_folder_id"] == parent_id

        up_resp = client.post(
            "/api/v1/cases/A-ACQ-001/documents",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            files={"file": ("nested.txt", b"Nested content", "text/plain")},
            data={"title": "Nested Doc", "folder_id": child_id},
        )
        assert up_resp.status_code == 200
        doc_id = up_resp.json()["id"]
        assert up_resp.json()["folder_id"] == child_id

        # Move document back to root with folder_id=""
        move_root = client.patch(
            f"/api/v1/documents/{doc_id}",
            headers={"X-Demo-User-Id": "A-EDITOR-1"},
            json={"folder_id": ""},
        )
        assert move_root.status_code == 200
        assert move_root.json()["folder_id"] is None


def test_search_isolation_and_inline_file_denial():
    with TestClient(app) as client:
        maya_search = client.get(
            "/api/v1/search?q=ARAVALI",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        )
        assert maya_search.status_code == 200
        assert len(maya_search.json()["results"]) >= 1

        nisha_search = client.get(
            "/api/v1/search?q=ARAVALI",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
        )
        assert nisha_search.status_code == 200
        assert len(nisha_search.json()["results"]) == 0

        leena_search = client.get(
            "/api/v1/search?q=ARAVALI",
            headers={"X-Demo-User-Id": "B-MEMBER"},
        )
        assert leena_search.status_code == 200
        assert len(leena_search.json()["results"]) == 0

        # Inline /file denial for Nisha and Leena on restricted Aravali brief
        nisha_file = client.get(
            "/api/v1/documents/DOC-A-RESTRICTED-002-SRC-ARAVALI-BRIEF/file",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
        )
        assert nisha_file.status_code == 403

        leena_file = client.get(
            "/api/v1/documents/DOC-A-RESTRICTED-002-SRC-ARAVALI-BRIEF/file",
            headers={"X-Demo-User-Id": "B-MEMBER"},
        )
        assert leena_file.status_code == 403


def test_live_websocket_revocation():
    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/ws/cases/A-ACQ-001?user_id=A-EDITOR-2") as ws:
            # Consume initial presence frame if sent
            initial = ws.receive_json()
            assert initial["type"] in {"presence", "presence_snapshot", "presence_update"}

            # Maya revokes Nisha's membership on A-ACQ-001
            revoke_resp = client.post(
                "/api/v1/cases/A-ACQ-001/members",
                headers={"X-Demo-User-Id": "A-PARTNER"},
                json={
                    "user_id": "A-EDITOR-2",
                    "role": "editor",
                    "invitation_status": "revoked",
                },
            )
            assert revoke_resp.status_code == 200
            assert revoke_resp.json()["invitation_status"] == "revoked"

            # Read frames until access_revoked arrives (sending a heartbeat if needed)
            received_types = []
            for _ in range(5):
                try:
                    msg = ws.receive_json()
                except WebSocketDisconnect:
                    break
                received_types.append(msg.get("type"))
                if msg.get("type") == "access_revoked":
                    break
            assert "access_revoked" in received_types

        # Subsequent reads and writes by Nisha must return 403
        read_after = client.get(
            "/api/v1/cases/A-ACQ-001",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
        )
        assert read_after.status_code == 403

        write_after = client.post(
            "/api/v1/cases/A-ACQ-001/documents",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
            files={"file": ("blocked.txt", b"blocked", "text/plain")},
        )
        assert write_after.status_code == 403
