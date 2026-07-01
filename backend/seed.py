#!/usr/bin/env python3
"""
PingU Demo Seed Script
======================
Creates a demo tenant, user, monitors, and notification preferences.

Usage (after `docker compose up`):
    python backend/seed.py

Or from within the gateway container:
    docker compose exec gateway python /app/seed.py
"""
import asyncio
import os
import sys

import httpx

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://localhost:8000")

DEMO_USER = {
    "name": "PingU Demo Corp",
    "email": "admin@pingu.app",
    "password": "demo1234",
}

DEMO_MONITORS = [
    {
        "name": "Homepage",
        "url": "https://example.com",          # use publicly reachable URLs for real checks
        "check_type": "http",
        "interval_seconds": 30,
        "regions": ["us-east", "eu-central"],
    },
    {
        "name": "API Service",
        "url": "https://httpbin.org/get",
        "check_type": "http",
        "interval_seconds": 30,
        "regions": ["us-east", "eu-central", "ap-south"],
    },
    {
        "name": "Auth Service",
        "url": "https://httpbin.org/status/200",
        "check_type": "http",
        "interval_seconds": 30,
        "regions": ["us-east"],
    },
    {
        "name": "Payments API",
        "url": "https://httpbin.org/status/200",
        "check_type": "http",
        "interval_seconds": 30,
        "regions": ["us-east", "ap-south"],
    },
    {
        "name": "Status Page",
        "url": "https://httpbin.org/status/200",
        "check_type": "http",
        "interval_seconds": 60,
        "regions": ["us-east"],
    },
]

DEMO_NOTIFICATION_PREFS = {
    "incident_alerts": True,
    "recovery_alerts": True,
    "security_alerts": True,
    "weekly_summary": True,
}


async def wait_for_gateway(client: httpx.AsyncClient, retries: int = 20) -> None:
    for i in range(retries):
        try:
            resp = await client.get(f"{GATEWAY_URL}/health", timeout=5.0)
            if resp.status_code == 200:
                print(f"  Gateway is up.")
                return
        except Exception:
            pass
        print(f"  Waiting for gateway... ({i+1}/{retries})")
        await asyncio.sleep(3)
    print("  ERROR: Gateway did not become healthy.")
    sys.exit(1)


async def seed() -> None:
    print("\n=== PingU Seed Script ===\n")

    async with httpx.AsyncClient() as client:
        print("Checking gateway health...")
        await wait_for_gateway(client)

        # 1. Sign up (or log in if already exists)
        print(f"\nCreating demo user ({DEMO_USER['email']})...")
        resp = await client.post(f"{GATEWAY_URL}/auth/signup", json=DEMO_USER)
        if resp.status_code == 201:
            tokens = resp.json()
            print("  User created successfully.")
        elif resp.status_code == 400 and "already" in resp.text.lower():
            print("  User already exists — logging in...")
            resp = await client.post(
                f"{GATEWAY_URL}/auth/login",
                json={"email": DEMO_USER["email"], "password": DEMO_USER["password"]},
            )
            if resp.status_code != 200:
                print(f"  ERROR: Login failed: {resp.status_code} {resp.text}")
                sys.exit(1)
            tokens = resp.json()
            print("  Logged in successfully.")
        else:
            print(f"  ERROR: Signup failed: {resp.status_code} {resp.text}")
            sys.exit(1)

        headers = {"Authorization": f"Bearer {tokens['access_token']}"}

        # 2. Create monitors
        print("\nCreating demo monitors...")
        for monitor in DEMO_MONITORS:
            resp = await client.post(
                f"{GATEWAY_URL}/monitors",
                json=monitor,
                headers=headers,
            )
            if resp.status_code == 201:
                data = resp.json()
                print(f"  [OK] {monitor['name']} (id={data['id'][:8]}...)")
            else:
                print(f"  [FAIL] {monitor['name']}: {resp.status_code} {resp.text}")

        # 3. Set notification preferences
        print("\nSetting notification preferences...")
        resp = await client.put(
            f"{GATEWAY_URL}/settings/notifications",
            json=DEMO_NOTIFICATION_PREFS,
            headers=headers,
        )
        if resp.status_code == 200:
            print("  [OK] Notification preferences saved.")
        else:
            print(f"  [FAIL]: {resp.status_code} {resp.text}")

        print("\n" + "=" * 48)
        print("Seed complete!")
        print(f"  Login email:    {DEMO_USER['email']}")
        print(f"  Login password: {DEMO_USER['password']}")
        print(f"  Access token:   {tokens['access_token'][:40]}...")
        print("\nUseful URLs:")
        print(f"  API Gateway:        {GATEWAY_URL}")
        print("  RabbitMQ UI:        http://localhost:15672  (pingu / pingu_secret)")
        print("=" * 48 + "\n")


if __name__ == "__main__":
    asyncio.run(seed())
