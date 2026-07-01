"""Alerting Service — consumes check.result, detects incidents, exposes incident read API."""
import asyncio
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import aio_pika
import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, Request, HTTPException

from app.database import get_pool, init_db
from app.sliding_window import (
    record_result,
    set_active_incident,
    get_active_incident,
    clear_active_incident,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("alerting")

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://pingu:pingu_secret@localhost/")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
MONITOR_CONFIG_URL = os.getenv("MONITOR_CONFIG_URL", "http://localhost:8001")
GATEWAY_URL = os.getenv("GATEWAY_URL", "http://gateway:8000")
EXCHANGE_NAME = "pingu.events"

_redis: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    return _redis


# ─── Incident helpers ─────────────────────────────────────────────

async def create_incident(
    monitor_id: str,
    tenant_id: str,
    severity: str = "critical",
    error_message: str | None = None,
    region: str | None = None,
) -> str:
    pool = await get_pool()
    incident_id = str(uuid.uuid4())
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO incidents (id, monitor_id, tenant_id, severity, error_message, region)
            VALUES ($1::uuid, $2::uuid, $3::uuid, $4, $5, $6)
            """,
            incident_id, monitor_id, tenant_id, severity, error_message, region,
        )
    return incident_id


async def resolve_all_open_incidents(monitor_id: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE incidents SET status = 'resolved', resolved_at = NOW() WHERE monitor_id = $1::uuid AND status = 'open'",
            monitor_id,
        )

async def get_incident_severity(incident_id: str) -> str | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "SELECT severity FROM incidents WHERE id = $1::uuid",
            incident_id,
        )


async def publish_alert(
    channel: aio_pika.Channel,
    tenant_id: str,
    monitor_id: str,
    incident_id: str,
    message: str,
    severity: str = "critical",
    is_recovery: bool = False,
    monitor_name: str = "Unknown",
) -> None:
    """Fetch integrations for the tenant and publish alert.fired."""
    channel_targets: list[str] = []
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{MONITOR_CONFIG_URL}/internal/tenants/{tenant_id}/integrations"
            )
            if resp.status_code == 200:
                for integration in resp.json():
                    channel_targets.append(f"{integration['type']}:{integration['target']}")
    except Exception as exc:
        logger.warning("Could not fetch integrations for tenant %s: %s", tenant_id, exc)

    should_send_default_email = False
    if severity == "critical":
        should_send_default_email = True
    elif is_recovery and incident_id:
        inc_severity = await get_incident_severity(incident_id)
        if inc_severity == "critical":
            should_send_default_email = True

    if should_send_default_email:
        try:
            logger.info("Attempting to fetch owner email for tenant %s from %s", tenant_id, GATEWAY_URL)
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{GATEWAY_URL}/auth/internal/tenants/{tenant_id}/email")
                logger.info("Gateway response: %s %s", resp.status_code, resp.text)
                if resp.status_code == 200:
                    email = resp.json()["email"]
                    if f"email:{email}" not in channel_targets:
                        channel_targets.append(f"email:{email}")
                        logger.info("Added email:%s to channel_targets", email)
                else:
                    logger.warning("Gateway returned %s: %s", resp.status_code, resp.text)
        except Exception as exc:
            logger.warning("Could not fetch owner email for tenant %s: %s", tenant_id, exc)


    payload = {
        "tenant_id": tenant_id,
        "monitor_id": monitor_id,
        "incident_id": incident_id,
        "severity": severity,
        "message": message,
        "is_recovery": is_recovery,
        "monitor_name": monitor_name,
        "channel_targets": channel_targets,
    }
    exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
    msg = aio_pika.Message(
        body=json.dumps(payload, default=str).encode(),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
    )
    await exchange.publish(msg, routing_key="alert.fired")
    logger.info(
        "alert.fired: monitor=%s incident=%s recovery=%s",
        monitor_id[:8], incident_id[:8], is_recovery,
    )


# ─── Consumer ─────────────────────────────────────────────────────

async def consume_results(redis: aioredis.Redis) -> None:
    connection = None
    while connection is None:
        try:
            connection = await aio_pika.connect_robust(RABBITMQ_URL)
            logger.info("Alerting consumer connected to RabbitMQ")
        except Exception as exc:
            logger.warning("Waiting for RabbitMQ: %s", exc)
            await asyncio.sleep(3)

    consume_channel = await connection.channel()
    await consume_channel.set_qos(prefetch_count=50)

    pub_channel = await connection.channel()

    exchange = await consume_channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
    queue = await consume_channel.declare_queue("alerting.check_results", durable=True)
    await queue.bind(exchange, routing_key="check.result")

    async def on_message(message: aio_pika.IncomingMessage) -> None:
        async with message.process():
            try:
                data = json.loads(message.body)
                monitor_id = data["monitor_id"]
                tenant_id  = data["tenant_id"]
                status     = data["status"]
                latency_ms = data.get("latency_ms")
                error_msg  = data.get("error_message")   # executor publishes as 'error_message'
                region     = data.get("region")
                monitor_name = data.get("monitor_name", f"Monitor {monitor_id[:8]}…")

                async with redis.lock(f"lock:alerting:{monitor_id}", timeout=5.0):
                    should_open_critical, should_open_warning, should_close, is_spike = await record_result(
                        redis, monitor_id, status, latency_ms
                    )

                    if should_open_critical:
                        incident_id = await create_incident(
                            monitor_id, tenant_id,
                            error_message=error_msg,
                            region=region,
                        )
                        await set_active_incident(redis, monitor_id, incident_id)
                        await publish_alert(
                            pub_channel, tenant_id, monitor_id, incident_id,
                            message=f"{monitor_name} is down",
                            severity="critical",
                            monitor_name=monitor_name,
                        )
                        logger.warning("Incident opened: %s for monitor %s", incident_id[:8], monitor_id[:8])

                    elif should_open_warning or is_spike:
                        incident_id = await create_incident(
                            monitor_id, tenant_id,
                            severity="warning",
                            error_message=error_msg,
                            region=region,
                        )
                        await set_active_incident(redis, monitor_id, incident_id)
                        await publish_alert(
                            pub_channel, tenant_id, monitor_id, incident_id,
                            message=f"High latency or spike on {monitor_name}",
                            severity="warning",
                            monitor_name=monitor_name,
                        )

                    elif should_close:
                        incident_id = await get_active_incident(redis, monitor_id)
                        if incident_id:
                            await resolve_all_open_incidents(monitor_id)
                            await clear_active_incident(redis, monitor_id)
                            await publish_alert(
                                pub_channel, tenant_id, monitor_id, incident_id,
                                message=f"{monitor_name} has recovered",
                                severity="info",
                                is_recovery=True,
                                monitor_name=monitor_name,
                            )
                            logger.info("Incident resolved: %s", incident_id[:8])

            except Exception as exc:
                logger.error("Error processing check.result: %s", exc)

    await queue.consume(on_message)
    logger.info("Alerting consumer ready")
    await asyncio.Future()


# ─── App lifecycle ────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _redis
    await init_db()
    _redis = aioredis.from_url(REDIS_URL, decode_responses=False)
    task = asyncio.create_task(consume_results(_redis))
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    await _redis.aclose()


app = FastAPI(title="PingU Alerting Service", version="1.0.0", lifespan=lifespan)


# ─── Incident read API ────────────────────────────────────────────

@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "service": "alerting"}


@app.get("/incidents", tags=["incidents"])
async def list_incidents(request: Request):
    tenant_id = request.headers.get("X-Tenant-ID")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="X-Tenant-ID header required")

    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, monitor_id, tenant_id, started_at, resolved_at, status, severity, error_message, region
            FROM incidents
            WHERE tenant_id = $1::uuid
            ORDER BY started_at DESC
            LIMIT 200
            """,
            tenant_id,
        )

    if not rows:
        return []

    # Resolve monitor names with a single bulk fetch
    monitor_ids = list({str(r["monitor_id"]) for r in rows})
    monitor_names: dict[str, str] = {}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{MONITOR_CONFIG_URL}/internal/monitors")
            if resp.status_code == 200:
                for m in resp.json():
                    if m["id"] in monitor_ids:
                        monitor_names[m["id"]] = m["name"]
    except Exception as exc:
        logger.warning("Could not fetch monitor names: %s", exc)

    return [
        {
            "id": str(r["id"]),
            "monitor_id": str(r["monitor_id"]),
            "monitor_name": monitor_names.get(str(r["monitor_id"]), f"Monitor {str(r['monitor_id'])[:8]}"),
            "tenant_id": str(r["tenant_id"]),
            "started_at": r["started_at"].isoformat(),
            "resolved_at": r["resolved_at"].isoformat() if r["resolved_at"] else None,
            "status": r["status"],
            "severity": r["severity"],
            "error_message": r["error_message"],
            "region": r["region"],
        }
        for r in rows
    ]


@app.get("/incidents/{incident_id}", tags=["incidents"])
async def get_incident(incident_id: str, request: Request):
    tenant_id = request.headers.get("X-Tenant-ID")
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM incidents WHERE id = $1::uuid AND tenant_id = $2::uuid",
            incident_id, tenant_id,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Incident not found")

    # Fetch monitor name — targeted single call
    monitor_name = f"Monitor {str(row['monitor_id'])[:8]}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{MONITOR_CONFIG_URL}/internal/monitors")
            if resp.status_code == 200:
                for m in resp.json():
                    if m["id"] == str(row["monitor_id"]):
                        monitor_name = m["name"]
                        break
    except Exception:
        pass

    return {
        "id": str(row["id"]),
        "monitor_id": str(row["monitor_id"]),
        "monitor_name": monitor_name,
        "tenant_id": str(row["tenant_id"]),
        "started_at": row["started_at"].isoformat(),
        "resolved_at": row["resolved_at"].isoformat() if row["resolved_at"] else None,
        "status": row["status"],
        "severity": row["severity"],
        "error_message": row.get("error_message"),
        "region": row.get("region"),
    }


@app.post("/incidents/{incident_id}/resolve", tags=["incidents"])
async def resolve_incident(incident_id: str, request: Request):
    """Manually resolve/acknowledge an open incident from the UI."""
    tenant_id = request.headers.get("X-Tenant-ID")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="X-Tenant-ID header required")

    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, status FROM incidents WHERE id = $1::uuid AND tenant_id = $2::uuid",
            incident_id, tenant_id,
        )
        if not row:
            raise HTTPException(status_code=404, detail="Incident not found")
        if row["status"] == "resolved":
            return {"id": incident_id, "status": "resolved", "message": "Already resolved"}

        await conn.execute(
            "UPDATE incidents SET status = 'resolved', resolved_at = NOW() WHERE id = $1::uuid",
            incident_id,
        )

    # Clear the active incident Redis key if it matches
    redis = get_redis()
    if redis:
        try:
            monitor_row = await pool.acquire().__aenter__()
        except Exception:
            pass
        try:
            async with pool.acquire() as conn2:
                monitor_id = await conn2.fetchval(
                    "SELECT monitor_id FROM incidents WHERE id = $1::uuid", incident_id
                )
            if monitor_id:
                active = await get_active_incident(redis, str(monitor_id))
                if active == incident_id:
                    await clear_active_incident(redis, str(monitor_id))
        except Exception as exc:
            logger.warning("Could not clear Redis incident key: %s", exc)

    logger.info("Incident %s manually resolved by tenant %s", incident_id[:8], tenant_id[:8])
    return {"id": incident_id, "status": "resolved"}
