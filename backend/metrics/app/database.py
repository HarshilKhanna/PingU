"""Metrics Service owns pingu_metrics (TimescaleDB)."""
import asyncpg
import os

_pool: asyncpg.Pool | None = None

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://pingu:pingu_secret@localhost/pingu_metrics")

DDL = """
CREATE TABLE IF NOT EXISTS check_results (
    time        TIMESTAMPTZ NOT NULL,
    monitor_id  UUID        NOT NULL,
    region      TEXT        NOT NULL,
    status      TEXT        NOT NULL,
    latency_ms  DOUBLE PRECISION
);

-- Create hypertable only if not already one
DO $$ BEGIN
    PERFORM create_hypertable('check_results', 'time', if_not_exists => TRUE);
EXCEPTION WHEN others THEN NULL;
END $$;

-- Continuous aggregate: hourly uptime/latency rollup (best-effort; skipped if already exists)
DO $$ BEGIN
    CREATE MATERIALIZED VIEW IF NOT EXISTS uptime_hourly
    WITH (timescaledb.continuous) AS
    SELECT
        time_bucket('1 hour', time) AS bucket,
        monitor_id,
        region,
        COUNT(*) FILTER (WHERE status = 'up') * 100.0 / COUNT(*) AS uptime_pct,
        AVG(latency_ms) AS avg_latency_ms
    FROM check_results
    GROUP BY bucket, monitor_id, region
    WITH NO DATA;
EXCEPTION WHEN others THEN NULL;
END $$;
"""


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=20)
    return _pool


async def init_db() -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(DDL)
