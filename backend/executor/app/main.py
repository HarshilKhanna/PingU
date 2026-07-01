"""Check Executor Service — consumes check.scheduled, probes targets, publishes check.result.

Design targets:
- asyncio.Semaphore(CONCURRENCY) per replica limits in-flight probes.
- Designed for horizontal scaling: docker compose up --scale executor=N
  Each replica independently consumes from the same durable queue (RabbitMQ
  round-robins across consumers automatically).
- Design capacity: 2 replicas × 50 concurrent slots = 100 slots local demo.
  Production: --scale executor=20 = 1,000 concurrent slots across 5 regions.
"""
import asyncio
import json
import logging
import os
from datetime import datetime, timezone

import aio_pika

from app.probes import probe_http, probe_tcp, probe_icmp

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("executor")

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://pingu:pingu_secret@localhost/")
EXCHANGE_NAME = "pingu.events"
CONCURRENCY = 50


async def wait_for_rabbitmq() -> aio_pika.RobustConnection:
    while True:
        try:
            conn = await aio_pika.connect_robust(RABBITMQ_URL)
            logger.info("Connected to RabbitMQ")
            return conn
        except Exception as exc:
            logger.warning("Waiting for RabbitMQ: %s", exc)
            await asyncio.sleep(3)


async def run_probe(payload: dict, pub_exchange: aio_pika.Exchange) -> None:
    check_type = payload.get("check_type", "http")
    target = payload["target"]

    if check_type == "tcp" or check_type == "tcp port":
        status, latency_ms, error = await probe_tcp(target)
    elif check_type == "icmp" or check_type == "ping":
        status, latency_ms, error = await probe_icmp(target)
    else:
        status, latency_ms, error = await probe_http(target)

    result = {
        "monitor_id": payload["monitor_id"],
        "monitor_name": payload.get("monitor_name", "Unknown"),
        "tenant_id": payload["tenant_id"],
        "region": payload["region"],
        "status": status,
        "latency_ms": latency_ms,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "error_message": error,
    }

    msg = aio_pika.Message(
        body=json.dumps(result, default=str).encode(),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
    )
    await pub_exchange.publish(msg, routing_key="check.result")
    logger.info(
        "monitor=%s region=%s status=%s latency=%sms error=%s",
        payload["monitor_id"][:8], payload["region"], status, latency_ms, error,
    )


async def main() -> None:
    connection = await wait_for_rabbitmq()

    # Separate channels for consuming and publishing
    consume_channel = await connection.channel()
    await consume_channel.set_qos(prefetch_count=CONCURRENCY)

    publish_channel = await connection.channel()

    exchange = await consume_channel.declare_exchange(
        EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True
    )
    pub_exchange = await publish_channel.declare_exchange(
        EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True
    )

    # Durable queue — survives RabbitMQ restarts
    queue = await consume_channel.declare_queue("executor.check_scheduled", durable=True)
    await queue.bind(exchange, routing_key="check.scheduled")

    semaphore = asyncio.Semaphore(CONCURRENCY)

    async def on_message(message: aio_pika.IncomingMessage) -> None:
        async with message.process():
            payload = json.loads(message.body)
            async with semaphore:
                try:
                    await run_probe(payload, pub_exchange)
                except Exception as exc:
                    logger.error("Probe failed for %s: %s", payload.get("monitor_id"), exc)

    await queue.consume(on_message)
    logger.info("Executor ready (concurrency=%d)", CONCURRENCY)

    try:
        await asyncio.Future()   # run forever
    finally:
        await connection.close()


if __name__ == "__main__":
    asyncio.run(main())
