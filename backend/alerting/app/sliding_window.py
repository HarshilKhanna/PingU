"""Statistical sliding-window alerting logic using Redis.

Algorithms (no LLMs — pure rolling statistics):

1. Consecutive-failure detection:
   - Maintain a Redis list `alert:window:{monitor_id}` of the last N statuses.
   - Trigger: 3 consecutive "down" → open incident.
   - Recovery: 2 consecutive "up" while incident is open → resolve.

2. Latency-spike detection:
   - Maintain a Redis sorted set `alert:latency:{monitor_id}` of recent latency values.
   - Spike: current latency > rolling_mean + 2 * std_dev (>= 10 samples required).
   - Silenced when an incident is already active on the monitor.
"""
import math
import logging
from typing import Optional

import redis.asyncio as aioredis

logger = logging.getLogger("alerting.sliding_window")

WINDOW_SIZE = 10          # number of recent results to keep
DOWN_THRESHOLD = 3        # consecutive downs to open incident
RECOVERY_THRESHOLD = 2   # consecutive ups to close incident
LATENCY_MIN_SAMPLES = 10
LATENCY_SPIKE_SIGMA = 2.0
INCIDENT_TTL = 86400      # 24h Redis TTL on active-incident keys


async def record_result(
    redis: aioredis.Redis,
    monitor_id: str,
    status: str,
    latency_ms: Optional[float],
) -> tuple[bool, bool, bool, bool]:
    """
    Returns (should_open_critical, should_open_warning, should_close, is_latency_spike).
    """
    window_key = f"alert:window:{monitor_id}"
    active_key  = f"alert:active:{monitor_id}"

    # --- Status window ---
    effective_status = status
    if status == "up" and latency_ms is not None and latency_ms > 2000:
        effective_status = "slow"

    pipe = redis.pipeline()
    pipe.lpush(window_key, effective_status)
    pipe.ltrim(window_key, 0, WINDOW_SIZE - 1)
    pipe.expire(window_key, INCIDENT_TTL)
    await pipe.execute()

    recent: list[bytes] = await redis.lrange(window_key, 0, WINDOW_SIZE - 1)
    recent_decoded = [r.decode() if isinstance(r, bytes) else r for r in recent]

    active_incident: Optional[bytes] = await redis.get(active_key)
    active_id = active_incident.decode() if active_incident else None

    should_open_critical = False
    should_open_warning = False
    should_close = False

    if active_id is None:
        # Check for consecutive failures
        last_n = recent_decoded[:DOWN_THRESHOLD]
        if len(last_n) == DOWN_THRESHOLD:
            if all(s == "down" for s in last_n):
                should_open_critical = True
            elif all(s in ("down", "slow") for s in last_n):
                should_open_warning = True
    else:
        # Check for recovery
        last_n = recent_decoded[:RECOVERY_THRESHOLD]
        if len(last_n) == RECOVERY_THRESHOLD and all(s == "up" for s in last_n):
            should_close = True

    # --- Latency spike (only when no active incident) ---
    is_spike = False
    if latency_ms is not None and active_id is None:
        is_spike = await _check_latency_spike(redis, monitor_id, latency_ms)

    return should_open_critical, should_open_warning, should_close, is_spike


async def _check_latency_spike(
    redis: aioredis.Redis,
    monitor_id: str,
    latency_ms: float,
) -> bool:
    key = f"alert:latency:{monitor_id}"

    pipe = redis.pipeline()
    pipe.lpush(key, latency_ms)
    pipe.ltrim(key, 0, 49)          # keep last 50 readings
    pipe.expire(key, INCIDENT_TTL)
    pipe.lrange(key, 0, -1)
    results = await pipe.execute()

    raw = results[3]
    values = [float(v) for v in raw]

    if len(values) < LATENCY_MIN_SAMPLES:
        return False

    # Exclude current value when computing baseline
    baseline = values[1:]
    mean = sum(baseline) / len(baseline)
    variance = sum((x - mean) ** 2 for x in baseline) / len(baseline)
    std_dev = math.sqrt(variance)

    threshold = mean + LATENCY_SPIKE_SIGMA * std_dev
    is_spike = latency_ms > threshold and std_dev > 0

    if is_spike:
        logger.info(
            "Latency spike on monitor %s: %.1fms > mean=%.1f + 2σ=%.1f (threshold=%.1f)",
            monitor_id[:8], latency_ms, mean, std_dev, threshold,
        )

    return is_spike


async def set_active_incident(redis: aioredis.Redis, monitor_id: str, incident_id: str) -> None:
    await redis.set(f"alert:active:{monitor_id}", incident_id, ex=INCIDENT_TTL)


async def get_active_incident(redis: aioredis.Redis, monitor_id: str) -> Optional[str]:
    val = await redis.get(f"alert:active:{monitor_id}")
    return val.decode() if val else None


async def clear_active_incident(redis: aioredis.Redis, monitor_id: str) -> None:
    await redis.delete(f"alert:active:{monitor_id}")
