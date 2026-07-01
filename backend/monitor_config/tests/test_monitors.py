"""Tests for Monitor Config CRUD + multi-tenant isolation."""
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
import datetime


TENANT_A = str(uuid.uuid4())
TENANT_B = str(uuid.uuid4())
MONITOR_ID = str(uuid.uuid4())


def _row(overrides: dict = {}):
    """Build a fake asyncpg record-like dict for a monitor row."""
    base = {
        "id": uuid.UUID(MONITOR_ID),
        "tenant_id": uuid.UUID(TENANT_A),
        "name": "My Monitor",
        "url": "https://example.com",
        "status": None,
        "check_type": "http",
        "interval_seconds": 60,
        "regions": ["us-east"],
        "enabled": True,
        "created_at": datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc),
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
def client(mock_pool):
    pool, conn = mock_pool
    from app.main import app
    with patch("app.main.get_pool", AsyncMock(return_value=pool)):
        yield TestClient(app), conn


# ─── List Monitors ────────────────────────────────────────────────────────────

class TestListMonitors:
    def test_returns_monitors_for_tenant(self, client):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[_row()])

        resp = c.get("/monitors", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "My Monitor"

    def test_status_is_not_hardcoded_up(self, client):
        """Verify we removed the placeholder 'up' status."""
        c, conn = client
        conn.fetch = AsyncMock(return_value=[_row()])

        resp = c.get("/monitors", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        monitor = resp.json()[0]
        # Status must be null/None (not the fake "up")
        assert monitor["status"] is None

    def test_tenant_header_required(self, client):
        c, conn = client
        resp = c.get("/monitors")
        assert resp.status_code == 422


# ─── Create Monitor ───────────────────────────────────────────────────────────

class TestCreateMonitor:
    def test_create_monitor_success(self, client):
        c, conn = client
        conn.fetchval = AsyncMock(return_value=str(uuid.UUID(TENANT_A)))  # tenant exists
        conn.fetchrow = AsyncMock(return_value=_row())

        resp = c.post("/monitors",
                      json={"name": "API Check", "url": "https://api.example.com"},
                      headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 201
        assert resp.json()["name"] == "My Monitor"

    def test_create_monitor_tenant_not_found(self, client):
        c, conn = client
        conn.fetchval = AsyncMock(return_value=None)  # tenant does not exist

        resp = c.post("/monitors",
                      json={"name": "API Check", "url": "https://api.example.com"},
                      headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 404

    def test_create_monitor_default_check_type_is_http(self, client):
        c, conn = client
        conn.fetchval = AsyncMock(return_value=str(uuid.UUID(TENANT_A)))
        row = _row({"check_type": "http"})
        conn.fetchrow = AsyncMock(return_value=row)

        resp = c.post("/monitors",
                      json={"name": "Test", "url": "https://test.com"},
                      headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 201
        assert resp.json()["check_type"] == "http"


# ─── Get Single Monitor ───────────────────────────────────────────────────────

class TestGetMonitor:
    def test_get_monitor_success(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=_row())

        resp = c.get(f"/monitors/{MONITOR_ID}", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        assert resp.json()["id"] == MONITOR_ID

    def test_get_monitor_not_found(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.get(f"/monitors/{MONITOR_ID}", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 404

    def test_cross_tenant_isolation(self, client):
        """Tenant B must not see Tenant A's monitors."""
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)  # simulate DB returning nothing for wrong tenant

        resp = c.get(f"/monitors/{MONITOR_ID}", headers={"X-Tenant-ID": TENANT_B})
        assert resp.status_code == 404


# ─── Update Monitor ───────────────────────────────────────────────────────────

class TestUpdateMonitor:
    def test_update_monitor_success(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "id": uuid.UUID(MONITOR_ID),
            "name": "Updated Name",
            "enabled": True,
        })

        resp = c.put(f"/monitors/{MONITOR_ID}",
                     json={"name": "Updated Name"},
                     headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Name"

    def test_update_no_fields_rejected(self, client):
        c, conn = client

        resp = c.put(f"/monitors/{MONITOR_ID}",
                     json={},
                     headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 400

    def test_update_nonexistent_monitor(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.put(f"/monitors/{MONITOR_ID}",
                     json={"name": "Ghost"},
                     headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 404


# ─── Delete Monitor ───────────────────────────────────────────────────────────

class TestDeleteMonitor:
    def test_delete_success(self, client):
        c, conn = client
        conn.execute = AsyncMock(return_value="DELETE 1")

        resp = c.delete(f"/monitors/{MONITOR_ID}", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 204

    def test_delete_nonexistent(self, client):
        c, conn = client
        conn.execute = AsyncMock(return_value="DELETE 0")

        resp = c.delete(f"/monitors/{MONITOR_ID}", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 404


# ─── Pause / Resume Monitor ───────────────────────────────────────────────────

class TestPauseMonitor:
    def test_pause_toggles_enabled(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "id": uuid.UUID(MONITOR_ID),
            "enabled": False,  # toggled off
        })

        resp = c.post(f"/monitors/{MONITOR_ID}/pause", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        assert resp.json()["enabled"] is False

    def test_pause_not_found(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.post(f"/monitors/{MONITOR_ID}/pause", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 404


# ─── Notification Settings ────────────────────────────────────────────────────

class TestNotificationSettings:
    def test_get_default_prefs_when_none_exist(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.get("/settings/notifications", headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        data = resp.json()
        assert "incident_alerts" in data
        assert data["incident_alerts"] is True  # default

    def test_save_and_retrieve_prefs(self, client):
        c, conn = client
        conn.execute = AsyncMock()
        prefs = {
            "incident_alerts": False,
            "recovery_alerts": True,
            "security_alerts": False,
            "weekly_summary": True,
        }

        resp = c.put("/settings/notifications",
                     json=prefs,
                     headers={"X-Tenant-ID": TENANT_A})
        assert resp.status_code == 200
        assert resp.json()["incident_alerts"] is False

