"""Monitor Config owns the pingu_config database."""
import asyncpg
from app.config import settings

_pool: asyncpg.Pool | None = None

DDL = """
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS tenants (
    id          UUID PRIMARY KEY,
    name        TEXT NOT NULL,
    plan        TEXT NOT NULL DEFAULT 'free',
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS monitors (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name             TEXT NOT NULL,
    url              TEXT NOT NULL,
    check_type       TEXT NOT NULL DEFAULT 'http',
    interval_seconds INT  NOT NULL DEFAULT 30,
    regions          TEXT[] NOT NULL DEFAULT ARRAY['us-east'],
    enabled          BOOL NOT NULL DEFAULT true,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notification_preferences (
    tenant_id        UUID PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
    incident_alerts  BOOL DEFAULT true,
    recovery_alerts  BOOL DEFAULT true,
    security_alerts  BOOL DEFAULT true,
    weekly_summary   BOOL DEFAULT true
);

CREATE TABLE IF NOT EXISTS integrations (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id  UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    type       TEXT NOT NULL,   -- email | slack | webhook
    target     TEXT NOT NULL,
    enabled    BOOL DEFAULT true
);
"""


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(settings.DATABASE_URL, min_size=2, max_size=10)
    return _pool


async def init_db() -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(DDL)
