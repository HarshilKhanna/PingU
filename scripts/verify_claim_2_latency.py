import asyncio
import asyncpg
import uuid
import time
from datetime import datetime, timedelta, timezone

DATABASE_URL = "postgresql://pingu:pingu_secret@localhost:5432/pingu_auth"
TOTAL_ROWS = 10_000_000
BATCH_SIZE = 500_000

async def generate_data():
    print(f"Connecting to TimescaleDB at {DATABASE_URL}...")
    conn = await asyncpg.connect(DATABASE_URL)
    
    tenant_id = str(uuid.uuid4())
    monitor_id = str(uuid.uuid4())
    
    print(f"Ensuring hypertable exists...")
    # Table should exist, but let's make sure
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS check_results (
            time TIMESTAMPTZ NOT NULL,
            monitor_id UUID NOT NULL,
            region VARCHAR(50) NOT NULL,
            status VARCHAR(20) NOT NULL,
            latency_ms FLOAT
        );
    """)
    try:
        await conn.execute("SELECT create_hypertable('check_results', 'time', if_not_exists => TRUE);")
    except asyncpg.exceptions.QueryCanceledError:
        pass
    except Exception as e:
        if "already a hypertable" not in str(e):
            print(f"Notice: {e}")

    print(f"Generating {TOTAL_ROWS} rows for monitor {monitor_id}...")
    
    start_time = time.time()
    now = datetime.now(timezone.utc)
    
    # We will use copy_records_to_table for fast ingestion
    for batch_num in range(TOTAL_ROWS // BATCH_SIZE):
        records = []
        batch_start_time = now - timedelta(days=1) + timedelta(seconds=batch_num * (86400 / (TOTAL_ROWS // BATCH_SIZE)))
        for i in range(BATCH_SIZE):
            # simulate 1 ping every few milliseconds
            record_time = batch_start_time + timedelta(milliseconds=i)
            records.append((
                record_time,
                uuid.UUID(monitor_id),
                "us-east",
                "up",
                45.2 + (i % 10)
            ))
        
        await conn.copy_records_to_table(
            "check_results",
            records=records,
            columns=["time", "monitor_id", "region", "status", "latency_ms"]
        )
        print(f"Inserted batch {batch_num + 1}/{TOTAL_ROWS // BATCH_SIZE} ({BATCH_SIZE} rows)")

    end_time = time.time()
    print(f"[OK] Inserted {TOTAL_ROWS} rows in {end_time - start_time:.2f} seconds")
    
    # Now let's test the query latency
    print("\n--- Benchmarking Query Latency ---")
    query_start = time.time()
    # Call the metrics service API
    import httpx
    async with httpx.AsyncClient() as client:
        # We query the metrics service locally
        # The metrics service listens on port 8002
        try:
            api_start = time.time()
            res = await client.get(f"http://localhost:8002/metrics/{monitor_id}?range=24h")
            api_end = time.time()
            print(f"API /metrics/{monitor_id} returned {res.status_code} in {(api_end - api_start) * 1000:.2f}ms")
            
            api_start = time.time()
            res2 = await client.get(f"http://localhost:8002/metrics/{monitor_id}/uptime")
            api_end = time.time()
            print(f"API /metrics/{monitor_id}/uptime returned {res2.status_code} in {(api_end - api_start) * 1000:.2f}ms")
            
        except Exception as e:
            print(f"Failed to call API: {e}")

    await conn.close()

if __name__ == "__main__":
    asyncio.run(generate_data())
