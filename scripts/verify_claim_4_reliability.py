import asyncio
import aio_pika
import json
import uuid
import time
import random
import uvicorn
from fastapi import FastAPI, Request, HTTPException

RABBITMQ_URL = "amqp://pingu:pingu_secret@localhost/"
EXCHANGE_NAME = "pingu.events"
WEBHOOK_PORT = 8099
TOTAL_ALERTS = 1000
FAIL_RATE = 0.10 # 10% of requests will fail

app = FastAPI()
received_alerts = set()
failed_attempts = 0
success_attempts = 0

@app.post("/webhook")
async def receive_webhook(request: Request):
    global failed_attempts, success_attempts
    
    payload = await request.json()
    alert_id = payload.get("incident_id")
    
    # Simulate random failure
    if random.random() < FAIL_RATE:
        failed_attempts += 1
        raise HTTPException(status_code=503, detail="Simulated flaky webhook failure")
        
    success_attempts += 1
    received_alerts.add(alert_id)
    return {"status": "ok"}

async def run_webhook_server():
    config = uvicorn.Config(app, host="0.0.0.0", port=WEBHOOK_PORT, log_level="error")
    server = uvicorn.Server(config)
    await server.serve()

async def inject_alerts():
    print(f"Connecting to RabbitMQ at {RABBITMQ_URL}...")
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    
    async with connection:
        channel = await connection.channel()
        exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
        
        print(f"Injecting {TOTAL_ALERTS} notifications into the queue...")
        start_time = time.time()
        
        messages = []
        for i in range(TOTAL_ALERTS):
            payload = {
                "tenant_id": str(uuid.uuid4()),
                "monitor_id": str(uuid.uuid4()),
                "incident_id": str(uuid.uuid4()), # unique ID per alert
                "message": f"Test alert {i}",
                "severity": "critical",
                "is_recovery": False,
                "channel_targets": [f"webhook:http://host.docker.internal:{WEBHOOK_PORT}/webhook"]
            }
            message = aio_pika.Message(
                body=json.dumps(payload).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT
            )
            messages.append(message)
            
        publish_tasks = []
        for msg in messages:
            publish_tasks.append(exchange.publish(msg, routing_key="alert.fired"))
            
        await asyncio.gather(*publish_tasks)
        print("Finished injecting alerts.")
        
        # Wait for them to be processed and retried
        print("Waiting for notifications to be processed (including retries)...")
        last_count = -1
        stalls = 0
        while len(received_alerts) < TOTAL_ALERTS:
            await asyncio.sleep(2)
            if len(received_alerts) == last_count:
                stalls += 1
                if stalls > 15: # wait 30 seconds of inactivity
                    print(f"Stalled at {len(received_alerts)}. Exiting loop.")
                    break
            else:
                stalls = 0
            last_count = len(received_alerts)
            print(f"Received {len(received_alerts)}/{TOTAL_ALERTS} unique alerts so far... (Failed attempts: {failed_attempts})")
            
        end_time = time.time()
        
        success_rate = (len(received_alerts) / TOTAL_ALERTS) * 100
        print("\n--- Reliability Report ---")
        print(f"Total Initial Injections: {TOTAL_ALERTS}")
        print(f"Total Unique Alerts Received: {len(received_alerts)}")
        print(f"Total Simulated Webhook Failures (503s): {failed_attempts}")
        print(f"Total Successful Webhook Deliveries (200s): {success_attempts}")
        print(f"Final Delivery Rate: {success_rate:.2f}%")
        print(f"Time Taken: {end_time - start_time:.2f} seconds")
        
        if success_rate >= 99.9:
            print("[OK] CLAIM VERIFIED: 99.9% delivery reliability met despite massive flaky failures.")
        else:
            print("[FAIL] CLAIM FAILED.")

async def main():
    server_task = asyncio.create_task(run_webhook_server())
    await asyncio.sleep(1) # wait for server to start
    await inject_alerts()
    server_task.cancel()

if __name__ == "__main__":
    asyncio.run(main())
