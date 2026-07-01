"""Tests for Metrics service read API: /metrics, /uptime, /dashboard/summary, /analytics."""
import uuid
import pytest
import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient


MONITOR_ID = str(uuid.uuid4())
TENANT_ID = str(uuid.uuid4())


def _make_bucket_row(bucket_offset_hours: int, latency: float, uptime: float):
    return {
        "bucket": datetime.datetime(2024, 6, 1, bucket_offset_hours, 0, tzinfo=datetime.timezone.utc),
        "avg_latency": latency,
        "uptime_pct": uptime,
    }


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
        with patch("app.database.init_db", AsyncMock()):
            with patch.object(app, "state", MagicMock()):
                yield TestClient(app), conn


# ─── GET /monitors/{id}/metrics ───────────────────────────────────────────────

class TestGetMetrics:
    def test_returns_data_for_1h(self, client):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[
            _make_bucket_row(0, 120.5, 99.9),
            _make_bucket_row(1, 130.0, 100.0),
        ])

        resp = c.get(f"/monitors/{MONITOR_ID}/metrics?range=1h")
        assert resp.status_code == 200
        body = resp.json()
        assert body["monitor_id"] == MONITOR_ID
        assert body["range"] == "1h"
        assert len(body["data"]) == 2
        assert body["data"][0]["latency"] == 120.5
        assert body["data"][0]["uptime"] == 99.9

    def test_returns_data_for_7d(self, client):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[_make_bucket_row(0, 200.0, 95.0)])

        resp = c.get(f"/monitors/{MONITOR_ID}/metrics?range=7d")
        assert resp.status_code == 200
        assert resp.json()["range"] == "7d"

    def test_invalid_range_rejected(self, client):
        c, conn = client
        resp = c.get(f"/monitors/{MONITOR_ID}/metrics?range=3d")
        assert resp.status_code == 422

    def test_empty_data_returns_empty_list(self, client):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[])

        resp = c.get(f"/monitors/{MONITOR_ID}/metrics?range=24h")
        assert resp.status_code == 200
        assert resp.json()["data"] == []

    def test_null_latency_handled(self, client):
        """Rows with NULL latency (no checks) must not crash."""
        c, conn = client
        conn.fetch = AsyncMock(return_value=[{
            "bucket": datetime.datetime(2024, 6, 1, tzinfo=datetime.timezone.utc),
            "avg_latency": None,
            "uptime_pct": None,
        }])

        resp = c.get(f"/monitors/{MONITOR_ID}/metrics?range=1h")
        assert resp.status_code == 200
        assert resp.json()["data"][0]["latency"] == 0.0
        assert resp.json()["data"][0]["uptime"] == 0.0

    @pytest.mark.parametrize("range_val", ["1h", "6h", "24h", "7d", "30d"])
    def test_all_ranges_accepted(self, client, range_val):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[])
        resp = c.get(f"/monitors/{MONITOR_ID}/metrics?range={range_val}")
        assert resp.status_code == 200


# ─── GET /monitors/{id}/uptime ────────────────────────────────────────────────

class TestGetUptime:
    def test_returns_uptime_percentages(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "uptime_24h": 99.5,
            "uptime_7d": 98.2,
            "uptime_30d": 97.8,
            "avg_latency_24h": 145.6,
            "last_check_at": datetime.datetime(2024, 6, 1, 12, 0, tzinfo=datetime.timezone.utc),
            "current_status": "up",
        })

        resp = c.get(f"/monitors/{MONITOR_ID}/uptime")
        assert resp.status_code == 200
        data = resp.json()
        assert data["uptime_24h"] == 99.5
        assert data["uptime_7d"] == 98.2
        assert data["uptime_30d"] == 97.8
        assert data["avg_latency_ms"] == 145.6
        assert data["current_status"] == "up"
        assert data["last_check_at"] is not None

    def test_all_nulls_handled_gracefully(self, client):
        """Monitor with no checks yet must not error."""
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "uptime_24h": None,
            "uptime_7d": None,
            "uptime_30d": None,
            "avg_latency_24h": None,
            "last_check_at": None,
            "current_status": None,
        })

        resp = c.get(f"/monitors/{MONITOR_ID}/uptime")
        assert resp.status_code == 200
        data = resp.json()
        assert data["uptime_24h"] is None
        assert data["last_check_at"] is None


# ─── GET /dashboard/summary ───────────────────────────────────────────────────

class TestDashboardSummary:
    def test_returns_aggregated_summary(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "overall_uptime": 99.1,
            "avg_latency": 132.5,
            "total_monitors_seen": 7,
        })

        resp = c.get("/dashboard/summary",
                     headers={"X-Tenant-ID": TENANT_ID})
        assert resp.status_code == 200
        data = resp.json()
        assert data["overall_uptime_24h"] == 99.1
        assert data["avg_latency_ms"] == 132.5
        assert data["total_monitors_seen"] == 7

    def test_null_aggregates_handled(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value={
            "overall_uptime": None,
            "avg_latency": None,
            "total_monitors_seen": 0,
        })

        resp = c.get("/dashboard/summary",
                     headers={"X-Tenant-ID": TENANT_ID})
        assert resp.status_code == 200
        data = resp.json()
        assert data["overall_uptime_24h"] == 0.0
        assert data["total_monitors_seen"] == 0


# ─── GET /analytics ───────────────────────────────────────────────────────────

class TestAnalytics:
    def _make_region_row(self, region: str, uptime: float):
        return {"region": region, "uptime_pct": uptime}

    def _make_latency_row(self, region: str, latency: float):
        return {"region": region, "avg_latency": latency}

    def _make_checks_row(self, hour_offset: int, count: int):
        return {
            "bucket": datetime.datetime(2024, 6, 1, hour_offset, 0, tzinfo=datetime.timezone.utc),
            "checks": count,
        }

    def test_analytics_24h(self, client):
        c, conn = client
        conn.fetch = AsyncMock(side_effect=[
            [self._make_checks_row(0, 100), self._make_checks_row(1, 95)],
            [self._make_region_row("us-east", 99.5)],
            [self._make_latency_row("us-east", 120.0)],
        ])

        resp = c.get("/analytics?range=24h")
        assert resp.status_code == 200
        data = resp.json()
        assert "checks_chart" in data
        assert "uptime_by_region" in data
        assert "top_regions_latency" in data
        assert len(data["checks_chart"]) == 2

    @pytest.mark.parametrize("range_val", ["24h", "7d", "30d"])
    def test_all_analytics_ranges_accepted(self, client, range_val):
        c, conn = client
        conn.fetch = AsyncMock(return_value=[])
        resp = c.get(f"/analytics?range={range_val}")
        assert resp.status_code == 200

    def test_invalid_analytics_range_rejected(self, client):
        c, conn = client
        resp = c.get("/analytics?range=1h")
        assert resp.status_code == 422

