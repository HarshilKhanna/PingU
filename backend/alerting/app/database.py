"""Alerting Service — pingu_alerting database."""
import asyncpg
import os

_pool: asyncpg.Pool | None = None
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://pingu:pingu_secret@localhost/pingu_alerting")

DDL = """
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS incidents (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    monitor_id   UUID NOT NULL,
    tenant_id    UUID NOT NULL,
    started_at   TIMESTAMPTZ DEFAULT NOW(),
    resolved_at  TIMESTAMPTZ,
    status       TEXT NOT NULL DEFAULT 'open',   -- open | resolved
    severity     TEXT NOT NULL DEFAULT 'critical',
    error_message TEXT,
    region       TEXT
);

CREATE INDEX IF NOT EXISTS idx_incidents_tenant ON incidents (tenant_id);
CREATE INDEX IF NOT EXISTS idx_incidents_monitor ON incidents (monitor_id);
"""


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=10)
    return _pool


async def init_db() -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(DDL)
