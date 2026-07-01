"""Tests for Alerting service incident API: list, get, resolve."""
import uuid
import pytest
import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient


TENANT_A = str(uuid.uuid4())
TENANT_B = str(uuid.uuid4())
INCIDENT_ID = str(uuid.uuid4())
MONITOR_ID = str(uuid.uuid4())


def _incident_row(overrides: dict = {}):
    base = {
        "id": uuid.UUID(INCIDENT_ID),
        "monitor_id": uuid.UUID(MONITOR_ID),
        "tenant_id": uuid.UUID(TENANT_A),
        "started_at": datetime.datetime(2024, 6, 1, 12, 0, tzinfo=datetime.timezone.utc),
        "resolved_at": None,
        "status": "open",
        "severity": "critical",
        "error_message": "Connection refused",
        "region": "us-east",
    }
    base.update(overrides)
    return base


@pytest.fixture
def mock_pool():
    conn = MagicMock()
    conn.__aenter__ = AsyncMock(return_value=conn)
    conn.__aexit__ = AsyncMock(return_value=False)
    pool = MagicMock()
    pool.acquire = MagicMock(return_value=conn)
    return pool, conn


@pytest.fixture
def mock_redis():
    redis = MagicMock()
    redis.lock = MagicMock(return_value=MagicMock(
        __aenter__=AsyncMock(),
        __aexit__=AsyncMock(return_value=False)
    ))
    return redis


@pytest.fixture
def client(mock_pool, mock_redis):
    pool, conn = mock_pool
    from app.main import app
    with patch("app.main.get_pool", AsyncMock(return_value=pool)):
        with patch("app.main._redis", mock_redis):
            with patch("httpx.AsyncClient") as mock_http:
                mock_http.return_value.__aenter__ = AsyncMock(return_value=MagicMock(
                    get=AsyncMock(return_value=MagicMock(status_code=200, json=lambda: []))
                ))
                mock_http.return_value.__aexit__ = AsyncMock(return_value=False)
                yield TestClient(app), conn


# ─── GET /incidents ───────────────────────────────────────────────────────────

class TestListIncidents:
    def test_list_incidents_for_tenant(self, client):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[_incident_row()])

        resp = c.get("/incidents", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["status"] == "open"
        assert data[0]["severity"] == "critical"

    def test_list_incidents_requires_tenant_header(self, client):
        c, conn = client
        resp = c.get("/incidents")
        assert resp.status_code == 400

    def test_empty_result_returns_empty_list(self, client):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[])

        resp = c.get("/incidents", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        assert resp.json() == []

    def test_incident_has_monitor_name_field(self, client):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[_incident_row()])

        resp = c.get("/incidents", headers={"X-Tenant-ID": TENANT_A})
        assert "monitor_name" in resp.json()[0]


# ─── GET /incidents/{id} ──────────────────────────────────────────────────────

class TestGetIncident:
    def test_get_incident_success(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=_incident_row())

        resp = c.get(f"/incidents/{INCIDENT_ID}", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == INCIDENT_ID
        assert data["error_message"] == "Connection refused"

    def test_get_incident_not_found(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.get(f"/incidents/{INCIDENT_ID}", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 404

    def test_cross_tenant_isolation(self, client):
        """Tenant B cannot access Tenant A's incident."""
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)  # DB returns nothing for wrong tenant

        resp = c.get(f"/incidents/{INCIDENT_ID}", headers={"X-Tenant-ID": TENANT_B})
        assert resp.status_code == 404

    def test_resolved_incident_shows_resolved_at(self, client):
        c, conn = client
        resolved_row = _incident_row({
            "status": "resolved",
            "resolved_at": datetime.datetime(2024, 6, 1, 13, 0, tzinfo=datetime.timezone.utc),
        })
        conn.fetchrow = AsyncMock(return_value=resolved_row)

        resp = c.get(f"/incidents/{INCIDENT_ID}", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        assert resp.json()["status"] == "resolved"
        assert resp.json()["resolved_at"] is not None


# ─── POST /incidents/{id}/resolve ─────────────────────────────────────────────

class TestResolveIncident:
    def test_resolve_open_incident(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "id": uuid.UUID(INCIDENT_ID),
            "status": "open",
        })
        conn.execute = AsyncMock()
        conn.fetchval = AsyncMock(return_value=uuid.UUID(MONITOR_ID))

        resp = c.post(f"/incidents/{INCIDENT_ID}/resolve",
                      headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "resolved"
        assert data["id"] == INCIDENT_ID

    def test_resolve_already_resolved_is_idempotent(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "id": uuid.UUID(INCIDENT_ID),
            "status": "resolved",
        })

        resp = c.post(f"/incidents/{INCIDENT_ID}/resolve",
                      headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        assert resp.json()["status"] == "resolved"

    def test_resolve_nonexistent_incident(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.post(f"/incidents/{INCIDENT_ID}/resolve",
                      headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 404

    def test_resolve_requires_tenant_header(self, client):
        c, conn = client
        resp = c.post(f"/incidents/{INCIDENT_ID}/resolve")
        assert resp.status_code == 400

    def test_cross_tenant_cannot_resolve(self, client):
        """Tenant B cannot resolve Tenant A's incident."""
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)  # DB returns nothing for wrong tenant

        resp = c.post(f"/incidents/{INCIDENT_ID}/resolve",
                      headers={"X-Tenant-ID": TENANT_B})
        assert resp.status_code == 404

