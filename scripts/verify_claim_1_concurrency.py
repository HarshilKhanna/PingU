import asyncio
import aio_pika
import json
import uuid
import time
from datetime import datetime, timezone

RABBITMQ_URL = "amqp://pingu:pingu_secret@localhost/"
EXCHANGE_NAME = "pingu.events"
TOTAL_MESSAGES = 1000
REGIONS = ["us-east", "eu-west", "ap-south", "ap-northeast", "sa-east"]

async def publish_results():
    print(f"Connecting to RabbitMQ at {RABBITMQ_URL}...")
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    
    async with connection:
        channel = await connection.channel()
        exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
        
        monitor_id = str(uuid.uuid4())
        tenant_id = str(uuid.uuid4())
        
        print(f"Simulating {TOTAL_MESSAGES} concurrent checks across {len(REGIONS)} regions...")
        start_time = time.time()
        
        messages = []
        for i in range(TOTAL_MESSAGES):
            region = REGIONS[i % len(REGIONS)]
            payload = {
                "monitor_id": monitor_id,
                "tenant_id": tenant_id,
                "region": region,
                "status": "up",
                "latency_ms": 45.2,
                "checked_at": datetime.now(timezone.utc).isoformat()
            }
            message = aio_pika.Message(
                body=json.dumps(payload).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT
            )
            messages.append(message)
            
        # Publish all
        publish_tasks = []
        for msg in messages:
            publish_tasks.append(exchange.publish(msg, routing_key="check.result"))
            
        await asyncio.gather(*publish_tasks)
        
        end_time = time.time()
        print(f"[OK] Published {TOTAL_MESSAGES} messages in {end_time - start_time:.2f} seconds")
        print("\nTo verify consumption, check the RabbitMQ management UI or monitor the logs of the `metrics` and `alerting` containers.")
        print("Wait ~30 seconds and check if the queues `metrics.check_results` and `alerting.check_results` are empty.")

if __name__ == "__main__":
    asyncio.run(publish_results())
