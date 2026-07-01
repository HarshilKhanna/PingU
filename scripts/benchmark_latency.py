import asyncio
import asyncpg
import time
import httpx

DATABASE_URL = "postgresql://pingu:pingu_secret@localhost:5432/pingu_auth"

async def benchmark():
    print("Fetching a monitor_id that has data...")
    conn = await asyncpg.connect(DATABASE_URL)
    monitor_id = await conn.fetchval("SELECT monitor_id FROM check_results LIMIT 1")
    await conn.close()
    
    if not monitor_id:
        print("No data in check_results.")
        return

    print(f"Benchmarking metrics for monitor_id: {monitor_id}")
    
    async with httpx.AsyncClient() as client:
        # Metrics endpoint
        for _ in range(3):
            start = time.time()
            res = await client.get(f"http://localhost:8002/monitors/{monitor_id}/metrics?range=24h")
            end = time.time()
            print(f"/monitors/{monitor_id}/metrics returned {res.status_code} in {(end - start) * 1000:.2f}ms")
            
        print("---")
        
        # Uptime summary endpoint
        for _ in range(3):
            start = time.time()
            res = await client.get(f"http://localhost:8002/monitors/{monitor_id}/uptime")
            end = time.time()
            print(f"/monitors/{monitor_id}/uptime returned {res.status_code} in {(end - start) * 1000:.2f}ms")

if __name__ == "__main__":
    asyncio.run(benchmark())
