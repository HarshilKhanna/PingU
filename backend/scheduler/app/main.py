"""Scheduler Service — dispatches check.scheduled events to RabbitMQ.

Design targets:
- Runs a tight loop every POLL_INTERVAL seconds.
- Reads enabled monitors from Monitor Config REST API (cached in Redis for CACHE_TTL seconds).
- For each monitor × region, acquires a Redis lock keyed by lock:{monitor_id}:{region}
  with TTL = interval_seconds, guaranteeing at-most-once scheduling per interval.
- Restart-safe: Redis locks survive service restarts.
- Horizontally safe: Run only ONE scheduler replica (Redis locks prevent duplicate dispatch
  even if two replicas somehow run concurrently).
"""
import asyncio
import json
import logging
import os
from datetime import datetime, timezone

import aio_pika
import httpx
import redis.asyncio as aioredis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("scheduler")

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://pingu:pingu_secret@localhost/")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
MONITOR_CONFIG_URL = os.getenv("MONITOR_CONFIG_URL", "http://localhost:8001")
EXCHANGE_NAME = "pingu.events"
POLL_INTERVAL = 5        # seconds between scheduler ticks
CACHE_TTL = 15           # seconds to cache monitor list in Redis


async def wait_for_rabbitmq() -> aio_pika.RobustConnection:
    while True:
        try:
            conn = await aio_pika.connect_robust(RABBITMQ_URL)
            logger.info("Connected to RabbitMQ")
            return conn
        except Exception as exc:
            logger.warning("Waiting for RabbitMQ: %s", exc)
            await asyncio.sleep(3)


async def get_monitors(http: httpx.AsyncClient, redis: aioredis.Redis) -> list[dict]:
    """Fetch enabled monitors, with short Redis cache to avoid hammering Postgres."""
    cache_key = "scheduler:monitors_cache"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    try:
        resp = await http.get(f"{MONITOR_CONFIG_URL}/internal/monitors", timeout=10.0)
        resp.raise_for_status()
        monitors = resp.json()
        await redis.setex(cache_key, CACHE_TTL, json.dumps(monitors))
        logger.info("Fetched %d enabled monitors from Monitor Config", len(monitors))
        return monitors
    except Exception as exc:
        logger.error("Failed to fetch monitors: %s", exc)
        return []


async def dispatch_checks(
    monitors: list[dict],
    exchange: aio_pika.Exchange,
    redis: aioredis.Redis,
) -> None:
    scheduled = 0
    for monitor in monitors:
        for region in monitor.get("regions", ["us-east"]):
            lock_key = f"lock:{monitor['id']}:{region}"

            # NX = only set if not exists; EX = TTL in seconds
            acquired = await redis.set(
                lock_key, "1",
                ex=monitor["interval_seconds"],
                nx=True,
            )
            if not acquired:
                continue  # Already scheduled within this interval window

            payload = {
                "monitor_id": monitor["id"],
                "monitor_name": monitor.get("name", "Unknown"),
                "tenant_id": monitor["tenant_id"],
                "check_type": monitor["check_type"],
                "target": monitor["url"],
                "region": region,
                "scheduled_at": datetime.now(timezone.utc).isoformat(),
            }
            msg = aio_pika.Message(
                body=json.dumps(payload).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            )
            await exchange.publish(msg, routing_key="check.scheduled")
            scheduled += 1

    if scheduled:
        logger.info("Dispatched %d check.scheduled messages", scheduled)


async def main() -> None:
    redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    connection = await wait_for_rabbitmq()

    channel = await connection.channel()
    exchange = await channel.declare_exchange(
        EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True
    )

    logger.info("Scheduler started (poll_interval=%ds)", POLL_INTERVAL)

    async with httpx.AsyncClient() as http:
        while True:
            try:
                monitors = await get_monitors(http, redis)
                await dispatch_checks(monitors, exchange, redis)
            except Exception as exc:
                logger.error("Scheduler tick failed: %s", exc)
            await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    asyncio.run(main())
