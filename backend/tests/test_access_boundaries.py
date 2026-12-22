from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint():
    with TestClient(app) as client:
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["database"] == "connected"


def test_access_boundaries():
    with TestClient(app) as client:
        # Nisha (A-EDITOR-2) can access Sahyadri (A-ACQ-001)
        resp = client.get("/api/v1/cases/A-ACQ-001", headers={"X-Demo-User-Id": "A-EDITOR-2"})
        assert resp.status_code == 200

        # Nisha (A-EDITOR-2) MUST NOT access Aravali restricted dispute (A-RESTRICTED-002)
        resp = client.get(
            "/api/v1/cases/A-RESTRICTED-002", headers={"X-Demo-User-Id": "A-EDITOR-2"}
        )
        assert resp.status_code == 403

        # Nisha MUST NOT access Aravali brief document directly
        resp = client.get(
            "/api/v1/documents/DOC-A-RESTRICTED-002-SRC-ARAVALI-BRIEF",
            headers={"X-Demo-User-Id": "A-EDITOR-2"},
        )
        assert resp.status_code == 403

        # Maya (A-PARTNER) CAN access Aravali brief
        resp = client.get(
            "/api/v1/documents/DOC-A-RESTRICTED-002-SRC-ARAVALI-BRIEF",
            headers={"X-Demo-User-Id": "A-PARTNER"},
        )
        assert resp.status_code == 200

        # Leena (B-MEMBER) CANNOT access any Mehta & Rao case
        resp = client.get("/api/v1/cases/A-ACQ-001", headers={"X-Demo-User-Id": "B-MEMBER"})
        assert resp.status_code == 403

        # Kabir (A-REVIEWER) is limited to Sahyadri case only
        kabir_cases = client.get("/api/v1/cases", headers={"X-Demo-User-Id": "A-REVIEWER"}).json()
        assert [c["id"] for c in kabir_cases] == ["A-ACQ-001"]
