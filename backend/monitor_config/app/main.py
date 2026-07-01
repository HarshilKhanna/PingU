"""Monitor Config Service — CRUD for monitors, settings, and internal APIs."""
import uuid
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

from app.config import settings
from app.database import get_pool, init_db


# ─── Schemas ──────────────────────────────────────────────────────

class TenantCreate(BaseModel):
    id: str
    name: str
    plan: str = "free"


class MonitorCreate(BaseModel):
    name: str
    url: str
    check_type: str = "http"
    interval_seconds: int = 30
    regions: List[str] = ["us-east"]


class MonitorUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    check_type: Optional[str] = None
    interval_seconds: Optional[int] = None
    regions: Optional[List[str]] = None
    enabled: Optional[bool] = None


class NotificationPreferences(BaseModel):
    incident_alerts: bool = True
    recovery_alerts: bool = True
    security_alerts: bool = True
    weekly_summary: bool = True


AVAILABLE_REGIONS = [
    {"id": "us-east",    "name": "US East (N. Virginia)"},
    {"id": "us-west",    "name": "US West (Oregon)"},
    {"id": "eu-central", "name": "EU (Frankfurt)"},
    {"id": "ap-south",   "name": "AP (Singapore)"},
    {"id": "ap-sydney",  "name": "AP (Sydney)"},
]


# ─── App lifecycle ────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="PingU Monitor Config Service",
    version="1.0.0",
    lifespan=lifespan,
)


def _tenant_id(x_tenant_id: str = Header(...)) -> str:
    return x_tenant_id


# ─── Internal endpoints (called by Gateway / Scheduler) ───────────

@app.post("/internal/tenants", status_code=201, tags=["internal"])
async def create_tenant_internal(body: TenantCreate):
    """Provisioned by Gateway on signup."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        existing = await conn.fetchval("SELECT id FROM tenants WHERE id = $1::uuid", body.id)
        if existing:
            return {"id": body.id, "status": "already_exists"}
        await conn.execute(
            "INSERT INTO tenants (id, name, plan) VALUES ($1::uuid, $2, $3)",
            body.id, body.name, body.plan,
        )
        # Seed default notification preferences
        await conn.execute(
            "INSERT INTO notification_preferences (tenant_id) VALUES ($1::uuid) ON CONFLICT DO NOTHING",
            body.id,
        )
    return {"id": body.id, "status": "created"}


@app.get("/internal/monitors", tags=["internal"])
async def list_all_enabled_monitors():
    """Used by Scheduler to fetch all enabled monitors across all tenants."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, tenant_id, name, url, check_type, interval_seconds, regions "
            "FROM monitors WHERE enabled = true"
        )
    return [
        {
            "id": str(r["id"]),
            "tenant_id": str(r["tenant_id"]),
            "name": r["name"],
            "url": r["url"],
            "check_type": r["check_type"],
            "interval_seconds": r["interval_seconds"],
            "regions": list(r["regions"]),
        }
        for r in rows
    ]


@app.get("/internal/tenants/{tenant_id}/integrations", tags=["internal"])
async def get_tenant_integrations(tenant_id: str):
    """Used by Notification Service to look up delivery channels."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT type, target FROM integrations WHERE tenant_id = $1::uuid AND enabled = true",
            tenant_id,
        )
    return [{"type": r["type"], "target": r["target"]} for r in rows]


# ─── Monitors CRUD ────────────────────────────────────────────────

@app.get("/monitors", tags=["monitors"])
async def list_monitors(tenant_id: str = Header(..., alias="X-Tenant-ID")):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM monitors WHERE tenant_id = $1::uuid ORDER BY created_at DESC",
            tenant_id,
        )
    return [
        {
            "id": str(r["id"]),
            "tenant_id": str(r["tenant_id"]),
            "name": r["name"],
            "url": r["url"],
            "status": None,   # status is computed by Alerting service; fetched separately
            "check_type": r["check_type"],
            "interval_seconds": r["interval_seconds"],
            "regions": list(r["regions"]),
            "enabled": r["enabled"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


@app.post("/monitors", status_code=201, tags=["monitors"])
async def create_monitor(
    body: MonitorCreate,
    tenant_id: str = Header(..., alias="X-Tenant-ID"),
):
    pool = await get_pool()
    async with pool.acquire() as conn:
        # Ensure tenant exists
        t = await conn.fetchval("SELECT id FROM tenants WHERE id = $1::uuid", tenant_id)
        if not t:
            raise HTTPException(status_code=404, detail="Tenant not found")

        row = await conn.fetchrow(
            """
            INSERT INTO monitors (tenant_id, name, url, check_type, interval_seconds, regions)
            VALUES ($1::uuid, $2, $3, $4, $5, $6)
            RETURNING *
            """,
            tenant_id, body.name, body.url, body.check_type,
            body.interval_seconds, body.regions,
        )
    return {
        "id": str(row["id"]),
        "tenant_id": str(row["tenant_id"]),
        "name": row["name"],
        "url": row["url"],
        "check_type": row["check_type"],
        "interval_seconds": row["interval_seconds"],
        "regions": list(row["regions"]),
        "enabled": row["enabled"],
        "created_at": row["created_at"].isoformat(),
    }


@app.get("/monitors/{monitor_id}", tags=["monitors"])
async def get_monitor(
    monitor_id: str,
    tenant_id: str = Header(..., alias="X-Tenant-ID"),
):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM monitors WHERE id = $1::uuid AND tenant_id = $2::uuid",
            monitor_id, tenant_id,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return {
        "id": str(row["id"]),
        "tenant_id": str(row["tenant_id"]),
        "name": row["name"],
        "url": row["url"],
        "check_type": row["check_type"],
        "interval_seconds": row["interval_seconds"],
        "regions": list(row["regions"]),
        "enabled": row["enabled"],
        "created_at": row["created_at"].isoformat(),
    }


@app.put("/monitors/{monitor_id}", tags=["monitors"])
async def update_monitor(
    monitor_id: str,
    body: MonitorUpdate,
    tenant_id: str = Header(..., alias="X-Tenant-ID"),
):
    pool = await get_pool()
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    set_clauses = ", ".join(f"{k} = ${i+3}" for i, k in enumerate(updates.keys()))
    values = list(updates.values())

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"UPDATE monitors SET {set_clauses} WHERE id = $1::uuid AND tenant_id = $2::uuid RETURNING *",
            monitor_id, tenant_id, *values,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return {"id": str(row["id"]), "name": row["name"], "enabled": row["enabled"]}


@app.delete("/monitors/{monitor_id}", status_code=204, tags=["monitors"])
async def delete_monitor(
    monitor_id: str,
    tenant_id: str = Header(..., alias="X-Tenant-ID"),
):
    pool = await get_pool()
    async with pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM monitors WHERE id = $1::uuid AND tenant_id = $2::uuid",
            monitor_id, tenant_id,
        )
    if result == "DELETE 0":
        raise HTTPException(status_code=404, detail="Monitor not found")


@app.post("/monitors/{monitor_id}/pause", tags=["monitors"])
async def pause_monitor(
    monitor_id: str,
    tenant_id: str = Header(..., alias="X-Tenant-ID"),
):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "UPDATE monitors SET enabled = NOT enabled WHERE id = $1::uuid AND tenant_id = $2::uuid RETURNING id, enabled",
            monitor_id, tenant_id,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return {"id": str(row["id"]), "enabled": row["enabled"]}


# ─── Notification settings ────────────────────────────────────────

@app.get("/settings/notifications", tags=["settings"])
async def get_notification_settings(tenant_id: str = Header(..., alias="X-Tenant-ID")):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM notification_preferences WHERE tenant_id = $1::uuid", tenant_id
        )
    if not row:
        return NotificationPreferences().model_dump()
    return {
        "incident_alerts": row["incident_alerts"],
        "recovery_alerts": row["recovery_alerts"],
        "security_alerts": row["security_alerts"],
        "weekly_summary": row["weekly_summary"],
    }


@app.put("/settings/notifications", tags=["settings"])
async def update_notification_settings(
    body: NotificationPreferences,
    tenant_id: str = Header(..., alias="X-Tenant-ID"),
):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO notification_preferences (tenant_id, incident_alerts, recovery_alerts, security_alerts, weekly_summary)
            VALUES ($1::uuid, $2, $3, $4, $5)
            ON CONFLICT (tenant_id) DO UPDATE SET
                incident_alerts = EXCLUDED.incident_alerts,
                recovery_alerts = EXCLUDED.recovery_alerts,
                security_alerts = EXCLUDED.security_alerts,
                weekly_summary  = EXCLUDED.weekly_summary
            """,
            tenant_id, body.incident_alerts, body.recovery_alerts,
            body.security_alerts, body.weekly_summary,
        )
    return body.model_dump()


# ─── Regions ──────────────────────────────────────────────────────

@app.get("/regions", tags=["regions"])
async def list_regions():
    return AVAILABLE_REGIONS


# ─── Health ───────────────────────────────────────────────────────

@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "service": "monitor_config"}
