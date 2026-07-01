"""API Gateway — public entry point for the PingU frontend."""
import redis.asyncio as aioredis
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.auth import get_current_user, router as auth_router
from app.billing import router as billing_router
from app.config import settings
from app.database import init_db
from app.proxy import ProxyClient
from app.rate_limit import check_rate_limit


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    app.state.redis = aioredis.from_url(settings.REDIS_URL, decode_responses=False)
    app.state.proxy = ProxyClient()
    yield
    await app.state.redis.aclose()
    await app.state.proxy.close()


app = FastAPI(
    title="PingU API Gateway",
    version="1.0.0",
    description="Public-facing API for the PingU monitoring platform.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(billing_router, prefix="/billing", tags=["billing"])


# ─── Health ───────────────────────────────────────────────────────

@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "service": "gateway"}


# ─── Monitor Config routes ────────────────────────────────────────

@app.get("/monitors", tags=["monitors"])
async def list_monitors(request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, "/monitors", user["tenant_id"]
    )


@app.post("/monitors", tags=["monitors"], status_code=201)
async def create_monitor(request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, "/monitors", user["tenant_id"]
    )


@app.get("/monitors/{monitor_id}", tags=["monitors"])
async def get_monitor(monitor_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, f"/monitors/{monitor_id}", user["tenant_id"]
    )


@app.put("/monitors/{monitor_id}", tags=["monitors"])
async def update_monitor(monitor_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, f"/monitors/{monitor_id}", user["tenant_id"]
    )


@app.delete("/monitors/{monitor_id}", tags=["monitors"])
async def delete_monitor(monitor_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, f"/monitors/{monitor_id}", user["tenant_id"]
    )


@app.post("/monitors/{monitor_id}/pause", tags=["monitors"])
async def pause_monitor(monitor_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, f"/monitors/{monitor_id}/pause", user["tenant_id"]
    )


# ─── Metrics routes (forwarded to Metrics Service) ────────────────

@app.get("/monitors/{monitor_id}/metrics", tags=["metrics"])
async def get_metrics(monitor_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.METRICS_URL, f"/monitors/{monitor_id}/metrics", user["tenant_id"]
    )


@app.get("/monitors/{monitor_id}/uptime", tags=["metrics"])
async def get_uptime(monitor_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.METRICS_URL, f"/monitors/{monitor_id}/uptime", user["tenant_id"]
    )


@app.get("/dashboard/summary", tags=["metrics"])
async def dashboard_summary(request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.METRICS_URL, "/dashboard/summary", user["tenant_id"]
    )


@app.get("/analytics", tags=["metrics"])
async def get_analytics(request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.METRICS_URL, "/analytics", user["tenant_id"]
    )


# ─── Incidents routes (forwarded to Alerting Service) ─────────────

@app.get("/incidents", tags=["incidents"])
async def list_incidents(request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.ALERTING_URL, "/incidents", user["tenant_id"]
    )


@app.get("/incidents/{incident_id}", tags=["incidents"])
async def get_incident(incident_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.ALERTING_URL, f"/incidents/{incident_id}", user["tenant_id"]
    )


@app.post("/incidents/{incident_id}/resolve", tags=["incidents"])
async def resolve_incident(incident_id: str, request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.ALERTING_URL, f"/incidents/{incident_id}/resolve", user["tenant_id"]
    )


# ─── Settings routes (forwarded to Monitor Config) ────────────────

@app.get("/settings/notifications", tags=["settings"])
async def get_notification_settings(request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, "/settings/notifications", user["tenant_id"]
    )


@app.put("/settings/notifications", tags=["settings"])
async def update_notification_settings(request: Request, user=Depends(get_current_user)):
    await check_rate_limit(request, user["tenant_id"])
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, "/settings/notifications", user["tenant_id"]
    )


@app.get("/regions", tags=["monitors"])
async def list_regions(request: Request, user=Depends(get_current_user)):
    return await request.app.state.proxy.forward(
        request, settings.MONITOR_CONFIG_URL, "/regions", user["tenant_id"]
    )
