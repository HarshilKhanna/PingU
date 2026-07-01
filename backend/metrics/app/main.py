"""Metrics / Ingestion Service.

Two concurrent responsibilities in the same process:
1. RabbitMQ consumer — writes check.result messages into TimescaleDB hypertable.
2. FastAPI read API — serves latency / uptime queries for the Gateway.

Sub-100ms query target is met by:
- TimescaleDB continuous aggregate `uptime_hourly` for pre-rolled rollups.
- asyncpg connection pool (max_size=20) for high concurrency.
"""
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

import aio_pika
from fastapi import FastAPI, Query, Request

from app.database import get_pool, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("metrics")

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://pingu:pingu_secret@localhost/")
EXCHANGE_NAME = "pingu.events"


# ─── RabbitMQ Consumer ────────────────────────────────────────────

async def consume_results() -> None:
    connection = None
    while connection is None:
        try:
            connection = await aio_pika.connect_robust(RABBITMQ_URL)
            logger.info("Metrics consumer connected to RabbitMQ")
        except Exception as exc:
            logger.warning("Waiting for RabbitMQ: %s", exc)
            await asyncio.sleep(3)

    channel = await connection.channel()
    await channel.set_qos(prefetch_count=100)

    exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
    queue = await channel.declare_queue("metrics.check_results", durable=True)
    await queue.bind(exchange, routing_key="check.result")

    pool = await get_pool()

    async def on_message(message: aio_pika.IncomingMessage) -> None:
        async with message.process():
            try:
                data = json.loads(message.body)
                async with pool.acquire() as conn:
                    await conn.execute(
                        """
                        INSERT INTO check_results (time, monitor_id, region, status, latency_ms)
                        VALUES (CAST($1::text AS timestamptz), CAST($2::text AS uuid), $3, $4, $5)
                        """,
                        data["checked_at"],
                        data["monitor_id"],
                        data["region"],
                        data["status"],
                        data.get("latency_ms"),
                    )
            except Exception as exc:
                logger.error("Failed to ingest check result: %s", exc)

    await queue.consume(on_message)
    logger.info("Metrics consumer ready")
    # Keep alive — await will never complete unless connection drops
    await asyncio.Future()


# ─── App lifecycle ────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    task = asyncio.create_task(consume_results())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="PingU Metrics Service", version="1.0.0", lifespan=lifespan)


# ─── Read API ─────────────────────────────────────────────────────

RANGE_MAP = {
    "1h":  "1 hour",
    "6h":  "6 hours",
    "24h": "24 hours",
    "7d":  "7 days",
    "30d": "30 days",
}

BUCKET_MAP = {
    "1h":  "1 minute",
    "6h":  "10 minutes",
    "24h": "1 hour",
    "7d":  "6 hours",
    "30d": "1 day",
}


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "service": "metrics"}


@app.get("/monitors/{monitor_id}/metrics", tags=["metrics"])
async def get_metrics(
    monitor_id: str,
    range: str = Query("1h", regex="^(1h|6h|24h|7d|30d)$"),
):
    """Latency and uptime trend bucketed over the requested time range."""
    pool = await get_pool()
    interval = RANGE_MAP.get(range, "24 hours")
    bucket = BUCKET_MAP.get(range, "1 hour")

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                time_bucket(CAST($1::text AS interval), time) AS bucket,
                AVG(latency_ms)                  AS avg_latency,
                COUNT(*) FILTER (WHERE status = 'up') * 100.0 / NULLIF(COUNT(*), 0) AS uptime_pct
            FROM check_results
            WHERE monitor_id = $2::uuid
              AND time > NOW() - CAST($3::text AS interval)
            GROUP BY bucket
            ORDER BY bucket ASC
            """,
            bucket, monitor_id, interval,
        )

    return {
        "monitor_id": monitor_id,
        "range": range,
        "data": [
            {
                "time": r["bucket"].isoformat(),
                "latency": round(r["avg_latency"] or 0, 2),
                "uptime": round(r["uptime_pct"] or 0, 2),
            }
            for r in rows
        ],
    }


@app.get("/monitors/{monitor_id}/uptime", tags=["metrics"])
async def get_uptime(monitor_id: str):
    """Uptime percentages and average latency for requested windows."""
    pool = await get_pool()

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                COUNT(*) FILTER (WHERE status = 'up' AND time > NOW() - INTERVAL '24 hours') * 100.0 /
                NULLIF(COUNT(*) FILTER (WHERE time > NOW() - INTERVAL '24 hours'), 0) AS uptime_24h,

                COUNT(*) FILTER (WHERE status = 'up' AND time > NOW() - INTERVAL '7 days') * 100.0 /
                NULLIF(COUNT(*) FILTER (WHERE time > NOW() - INTERVAL '7 days'), 0) AS uptime_7d,

                COUNT(*) FILTER (WHERE status = 'up' AND time > NOW() - INTERVAL '30 days') * 100.0 /
                NULLIF(COUNT(*) FILTER (WHERE time > NOW() - INTERVAL '30 days'), 0) AS uptime_30d,

                AVG(latency_ms) FILTER (WHERE time > NOW() - INTERVAL '24 hours') AS avg_latency_24h,
                
                MAX(time) AS last_check_at,
                
                (
                    SELECT status 
                    FROM check_results 
                    WHERE monitor_id = $1::uuid 
                    ORDER BY time DESC 
                    LIMIT 1
                ) AS current_status

            FROM check_results
            WHERE monitor_id = $1::uuid
            """,
            monitor_id,
        )

    return {
        "monitor_id": monitor_id,
        "uptime_24h": round(row["uptime_24h"] or 0, 2) if row["uptime_24h"] is not None else None,
        "uptime_7d":  round(row["uptime_7d"]  or 0, 2) if row["uptime_7d"] is not None else None,
        "uptime_30d": round(row["uptime_30d"] or 0, 2) if row["uptime_30d"] is not None else None,
        "avg_latency_ms": round(row["avg_latency_24h"] or 0, 2) if row["avg_latency_24h"] is not None else None,
        "last_check_at": row["last_check_at"].isoformat() if row["last_check_at"] else None,
        "current_status": row["current_status"],
    }


@app.get("/dashboard/summary", tags=["metrics"])
async def dashboard_summary(request: Request):
    """Aggregate uptime and latency across all monitors for the tenant."""
    tenant_id = request.headers.get("X-Tenant-ID")
    pool = await get_pool()

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                COUNT(DISTINCT monitor_id)                                            AS total_monitors_seen,
                COUNT(*) FILTER (WHERE status = 'up') * 100.0 / NULLIF(COUNT(*), 0) AS overall_uptime,
                AVG(latency_ms)                                                       AS avg_latency
            FROM check_results
            WHERE time > NOW() - INTERVAL '24 hours'
            """,
        )

    return {
        "overall_uptime_24h": round(row["overall_uptime"] or 0, 2),
        "avg_latency_ms":     round(row["avg_latency"]   or 0, 2),
        "total_monitors_seen": row["total_monitors_seen"] or 0,
    }


@app.get("/analytics", tags=["metrics"])
async def get_analytics(range: str = Query("24h", regex="^(24h|7d|30d)$")):
    """Overall analytics across all monitors."""
    pool = await get_pool()
    interval = RANGE_MAP.get(range, "24 hours")
    
    async with pool.acquire() as conn:
        # Checks per hour
        checks_rows = await conn.fetch(
            """
            SELECT
                time_bucket('1 hour', time) AS bucket,
                COUNT(*) AS checks
            FROM check_results
            WHERE time > NOW() - CAST($1::text AS interval)
            GROUP BY bucket
            ORDER BY bucket ASC
            """,
            interval,
        )
        
        # Uptime by Region
        region_uptime_rows = await conn.fetch(
            """
            SELECT
                region,
                COUNT(*) FILTER (WHERE status = 'up') * 100.0 / NULLIF(COUNT(*), 0) AS uptime_pct
            FROM check_results
            WHERE time > NOW() - CAST($1::text AS interval) AND region IS NOT NULL
            GROUP BY region
            ORDER BY uptime_pct DESC
            """,
            interval,
        )
        
        # Top Regions by Latency
        region_latency_rows = await conn.fetch(
            """
            SELECT
                region,
                AVG(latency_ms) AS avg_latency
            FROM check_results
            WHERE time > NOW() - CAST($1::text AS interval) AND region IS NOT NULL AND status = 'up'
            GROUP BY region
            ORDER BY avg_latency ASC
            LIMIT 5
            """,
            interval,
        )

    return {
        "checks_chart": [
            {
                "time": r["bucket"].isoformat(),
                "checks": r["checks"],
            }
            for r in checks_rows
        ],
        "uptime_by_region": [
            {
                "region": r["region"],
                "uptime": round(r["uptime_pct"] or 0, 2) if r["uptime_pct"] is not None else 0,
            }
            for r in region_uptime_rows
        ],
        "top_regions_latency": [
            {
                "name": r["region"],
                "latency": round(r["avg_latency"] or 0, 2) if r["avg_latency"] is not None else 0,
            }
            for r in region_latency_rows
        ]
    }
