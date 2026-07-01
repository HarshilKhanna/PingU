"""HTTP, TCP, and ICMP probe implementations for the Check Executor."""
import asyncio
import time
from typing import Optional, Tuple

import httpx

ProbeResult = Tuple[str, Optional[float], Optional[str]]   # (status, latency_ms, error)


async def probe_http(target: str) -> ProbeResult:
    """HTTP(s) probe: GET request with 10s timeout. Status < 500 = up."""
    start = time.monotonic()
    try:
        async with httpx.AsyncClient(
            timeout=10.0,
            follow_redirects=True,
            verify=False,   # allow self-signed certs in dev
        ) as client:
            resp = await client.get(target)
            latency_ms = round((time.monotonic() - start) * 1000, 2)
            if resp.status_code < 500:
                return "up", latency_ms, None
            return "down", latency_ms, f"HTTP {resp.status_code}"
    except httpx.TimeoutException:
        return "down", None, "Request timeout"
    except Exception as exc:
        return "down", None, str(exc)


async def probe_tcp(target: str) -> ProbeResult:
    """TCP connect probe. target = 'host:port' or 'https://host' (defaults 443/80)."""
    try:
        # Strip scheme, path; keep host:port
        stripped = target.replace("https://", "").replace("http://", "").split("/")[0]
        if ":" in stripped:
            host, port_str = stripped.rsplit(":", 1)
            port = int(port_str)
        else:
            host = stripped
            port = 443 if target.startswith("https") else 80
    except ValueError:
        return "down", None, "Could not parse target"

    start = time.monotonic()
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=10.0
        )
        latency_ms = round((time.monotonic() - start) * 1000, 2)
        writer.close()
        await writer.wait_closed()
        return "up", latency_ms, None
    except asyncio.TimeoutError:
        return "down", None, "TCP connection timeout"
    except Exception as exc:
        return "down", None, str(exc)


async def probe_icmp(target: str) -> ProbeResult:
    """ICMP ping probe (requires NET_RAW capability in Docker)."""
    host = target.replace("https://", "").replace("http://", "").split("/")[0]
    start = time.monotonic()
    try:
        proc = await asyncio.create_subprocess_exec(
            "ping", "-c", "1", "-W", "5", host,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, _ = await asyncio.wait_for(proc.communicate(), timeout=12.0)
        latency_ms = round((time.monotonic() - start) * 1000, 2)
        if proc.returncode == 0:
            return "up", latency_ms, None
        return "down", None, "Host unreachable"
    except asyncio.TimeoutError:
        return "down", None, "Ping timeout"
    except FileNotFoundError:
        return "down", None, "ping binary not found (NET_RAW required)"
    except Exception as exc:
        return "down", None, str(exc)
