"""Notification Service — pure consumer/dispatcher, no public HTTP API.

Consumes alert.fired from RabbitMQ.
Looks up tenant integrations (cached in Redis for 60s) from Monitor Config.
Dispatches via email / Slack / webhook with retry.
"""
import asyncio
import json
import logging
import os

import aio_pika
import httpx
import redis.asyncio as aioredis

from app.dispatchers import DISPATCHER_MAP

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("notification")

RABBITMQ_URL        = os.getenv("RABBITMQ_URL",        "amqp://pingu:pingu_secret@localhost/")
REDIS_URL           = os.getenv("REDIS_URL",           "redis://localhost:6379")
MONITOR_CONFIG_URL  = os.getenv("MONITOR_CONFIG_URL",  "http://localhost:8001")
EXCHANGE_NAME       = "pingu.events"
INTEGRATION_TTL     = 60   # seconds to cache per-tenant integrations in Redis


async def wait_for_rabbitmq() -> aio_pika.RobustConnection:
    while True:
        try:
            conn = await aio_pika.connect_robust(RABBITMQ_URL)
            logger.info("Connected to RabbitMQ")
            return conn
        except Exception as exc:
            logger.warning("Waiting for RabbitMQ: %s", exc)
            await asyncio.sleep(3)


async def dispatch_payload(payload: dict, redis: aioredis.Redis, client: httpx.AsyncClient) -> None:
    """Route each channel_target in the alert to the correct dispatcher."""
    channel_targets = payload.get("channel_targets", [])

    if not channel_targets:
        logger.info("No channel targets configured for tenant %s; logging alert instead", payload.get("tenant_id", "?")[:8])
        logger.warning("[ALERT] %s (severity=%s, incident=%s)", payload["message"], payload["severity"], payload["incident_id"][:8])
        return

    tasks = []
    for target_str in channel_targets:
        try:
            channel_type, target_value = target_str.split(":", 1)
        except ValueError:
            logger.warning("Malformed channel_target: %s", target_str)
            continue

        dispatcher = DISPATCHER_MAP.get(channel_type)
        if not dispatcher:
            logger.warning("Unknown channel type: %s", channel_type)
            continue

        tasks.append(dispatcher(target_value, payload, client))

    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


async def main() -> None:
    redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    connection = await wait_for_rabbitmq()

    channel = await connection.channel()
    await channel.set_qos(prefetch_count=20)

    exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
    queue = await channel.declare_queue("notification.alerts", durable=True)
    await queue.bind(exchange, routing_key="alert.fired")

    async def on_message(message: aio_pika.IncomingMessage) -> None:
        async with message.process():
            try:
                payload = json.loads(message.body)
                logger.info(
                    "Received alert.fired: incident=%s recovery=%s",
                    payload.get("incident_id", "?")[:8],
                    payload.get("is_recovery", False),
                )
                async with httpx.AsyncClient(timeout=15.0) as client:
                    await dispatch_payload(payload, redis, client)
            except Exception as exc:
                logger.error("Failed to process alert.fired: %s", exc)

    await queue.consume(on_message)
    logger.info("Notification service ready")

    try:
        await asyncio.Future()   # run forever
    finally:
        await connection.close()
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(main())
