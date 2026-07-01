import asyncio
import aio_pika
import json
import uuid
import time
from datetime import datetime, timezone
import uvicorn
from fastapi import FastAPI, Request

RABBITMQ_URL = "amqp://pingu:pingu_secret@localhost/"
EXCHANGE_NAME = "pingu.events"
WEBHOOK_PORT = 8099

app = FastAPI()
received_alerts = []

@app.post("/webhook")
async def receive_webhook(request: Request):
    payload = await request.json()
    received_alerts.append({
        "payload": payload,
        "received_at": time.time()
    })
    return {"status": "ok"}

async def run_webhook_server():
    config = uvicorn.Config(app, host="0.0.0.0", port=WEBHOOK_PORT, log_level="error")
    server = uvicorn.Server(config)
    await server.serve()

async def simulate_failure():
    print(f"Connecting to RabbitMQ at {RABBITMQ_URL}...")
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    
    async with connection:
        channel = await connection.channel()
        exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
        
        # We need a tenant that has an integration configured for this webhook.
        # However, for simplicity of the test script without manually mocking the integration API,
        # we can just observe if the alerting pipeline generated the `alert.fired` message!
        # Even better, we can inject `alert.fired` directly to test the notification delivery speed,
        # OR we inject `check.result` and listen for `alert.fired`.
        
        # Let's listen for `alert.fired` to measure the pipeline from check.result -> alerting -> alert.fired
        alert_queue = await channel.declare_queue("test.alert.fired", auto_delete=True)
        await alert_queue.bind(exchange, routing_key="alert.*")
        
        monitor_id = str(uuid.uuid4())
        tenant_id = str(uuid.uuid4())
        
        print("Waiting for consumer to bind...")
        await asyncio.sleep(2)
        
        payload = {
            "monitor_id": monitor_id,
            "tenant_id": tenant_id,
            "region": "us-east",
            "status": "down",
            "latency_ms": None,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "error_message": "Connection refused"
        }
        message = aio_pika.Message(
            body=json.dumps(payload).encode(),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT
        )
        
        print("Injecting 3 simulated failures (to trip sliding window threshold)...")
        start_time = time.time()
        for _ in range(3):
            await exchange.publish(message, routing_key="check.result")
        
        print("Waiting for alert.fired event...")
        async with alert_queue.iterator() as queue_iter:
            async for message in queue_iter:
                async with message.process():
                    data = json.loads(message.body)
                    if data.get("monitor_id") == monitor_id:
                        end_time = time.time()
                        delta = end_time - start_time
                        print(f"[OK] Alert fired in {delta:.3f} seconds!")
                        if delta < 5.0:
                            print("SLA MET: Alert generated within 5 seconds.")
                        else:
                            print("SLA FAILED: Alert took longer than 5 seconds.")
                        break

if __name__ == "__main__":
    asyncio.run(simulate_failure())
