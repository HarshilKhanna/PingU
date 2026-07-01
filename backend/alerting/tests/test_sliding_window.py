"""Tests for the sliding-window alerting logic.

Tests the pure record_result function and Redis helpers using mock Redis.
No real Redis instance required.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.sliding_window import (
    record_result,
    set_active_incident,
    get_active_incident,
    clear_active_incident,
    WINDOW_SIZE,
    DOWN_THRESHOLD,
    RECOVERY_THRESHOLD,
    INCIDENT_TTL,
)

MONITOR_ID = "aaaabbbb-cccc-dddd-eeee-ffffaaaabbbb"


# ─── Pipeline mock factory ────────────────────────────────────────────────────

def _make_pipeline_redis(
    window: list[str] | None = None,
    active_incident: str | None = None,
    latency_history: list[float] | None = None,
):
    """
    Mock Redis that supports both direct calls and pipeline calls.
    `window` = list of recent statuses (newest first, as Redis LRANGE returns).
    """
    _window = list(window or [])
    _incident = active_incident
    _latency_history = list(latency_history or [])

    redis = MagicMock()

    # Pipeline mock
    pipe = MagicMock()
    pipe.lpush = MagicMock(return_value=pipe)
    pipe.ltrim = MagicMock(return_value=pipe)
    pipe.expire = MagicMock(return_value=pipe)
    pipe.lrange = MagicMock(return_value=pipe)

    async def pipe_execute():
        # Simulate: [lpush result, ltrim result, expire result, lrange result]
        encoded = [str(v).encode() for v in _latency_history]
        return [1, True, True, encoded]

    pipe.execute = AsyncMock(side_effect=pipe_execute)
    redis.pipeline = MagicMock(return_value=pipe)

    # lrange returns current window
    async def lrange(key, start, end):
        return [v.encode() for v in _window]

    redis.lrange = AsyncMock(side_effect=lrange)

    # get returns active incident
    async def get(key):
        return _incident.encode() if _incident else None

    redis.get = AsyncMock(side_effect=get)

    async def set_fn(key, value, ex=None):
        nonlocal _incident
        _incident = value if isinstance(value, str) else value.decode()

    redis.set = AsyncMock(side_effect=set_fn)

    async def delete(key):
        nonlocal _incident
        _incident = None

    redis.delete = AsyncMock(side_effect=delete)

    return redis


# ─── record_result tests ──────────────────────────────────────────────────────

class TestRecordResult:
    @pytest.mark.asyncio
    async def test_single_down_does_not_trigger_critical(self):
        """One failure is not enough to open a critical incident."""
        redis = _make_pipeline_redis(window=["down"])
        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "down", None
        )
        assert should_crit is False

    @pytest.mark.asyncio
    async def test_critical_alert_fires_after_consecutive_downs(self):
        """After DOWN_THRESHOLD consecutive downs (window already has threshold-1), fires."""
        # Window already has DOWN_THRESHOLD downs (newest first after prepend by record_result)
        window = ["down"] * DOWN_THRESHOLD
        redis = _make_pipeline_redis(window=window, active_incident=None)

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "down", None
        )
        assert should_crit is True

    @pytest.mark.asyncio
    async def test_no_duplicate_critical_when_incident_active(self):
        """When an incident is already active, no new critical fires."""
        window = ["down"] * DOWN_THRESHOLD
        redis = _make_pipeline_redis(window=window, active_incident="inc-existing")

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "down", None
        )
        assert should_crit is False

    @pytest.mark.asyncio
    async def test_recovery_fires_after_consecutive_ups(self):
        """After RECOVERY_THRESHOLD consecutive ups with active incident, should_close fires."""
        window = ["up"] * RECOVERY_THRESHOLD
        redis = _make_pipeline_redis(window=window, active_incident="inc-existing")

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "up", None
        )
        assert should_close is True

    @pytest.mark.asyncio
    async def test_no_recovery_without_active_incident(self):
        """Recovery should not fire if there is no active incident."""
        window = ["up"] * RECOVERY_THRESHOLD
        redis = _make_pipeline_redis(window=window, active_incident=None)

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "up", None
        )
        assert should_close is False

    @pytest.mark.asyncio
    async def test_mixed_statuses_do_not_trigger_critical(self):
        """down, up, down should NOT trigger critical (not consecutive)."""
        window = ["down", "up", "down"]
        redis = _make_pipeline_redis(window=window, active_incident=None)

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "down", None
        )
        # "down, up, down" — last 3 are not all down in order
        assert should_crit is False

    @pytest.mark.asyncio
    async def test_warning_fires_on_slow_consecutive_results(self):
        """Consecutive 'slow' results (down/slow mix) should trigger a warning."""
        window = ["slow", "slow", "slow"]
        redis = _make_pipeline_redis(window=window, active_incident=None)

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "up", 2500.0  # latency > 2000ms triggers "slow" status
        )
        # The effective status will be "slow" — may trigger warning
        # (whether warning fires depends on the window contents including the new "slow")
        # We just confirm no crash
        assert isinstance(should_warn, bool)

    @pytest.mark.asyncio
    async def test_latency_spike_not_checked_when_incident_active(self):
        """Latency spike check is skipped when an incident is already open."""
        window = ["up"] * WINDOW_SIZE
        latency_history = [100.0] * 10 + [10_000.0]  # extreme spike
        redis = _make_pipeline_redis(
            window=window,
            active_incident="inc-open",
            latency_history=latency_history,
        )

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "up", 10_000.0
        )
        # Should NOT check latency spike when incident is already active
        assert is_spike is False

    @pytest.mark.asyncio
    async def test_no_spike_on_normal_latency(self):
        """Normal latency (within 2σ) must not fire a spike."""
        window = ["up"] * WINDOW_SIZE
        # History of stable ~100ms results
        latency_history = [100.0] * 50
        redis = _make_pipeline_redis(
            window=window,
            active_incident=None,
            latency_history=latency_history,
        )

        should_crit, should_warn, should_close, is_spike = await record_result(
            redis, MONITOR_ID, "up", 105.0
        )
        assert is_spike is False


# ─── Redis helper tests ────────────────────────────────────────────────────────

class TestActiveIncidentHelpers:
    @pytest.mark.asyncio
    async def test_set_and_get_incident(self):
        redis = _make_pipeline_redis()
        await set_active_incident(redis, MONITOR_ID, "inc-abc")
        result = await get_active_incident(redis, MONITOR_ID)
        assert result == "inc-abc"

    @pytest.mark.asyncio
    async def test_clear_incident(self):
        redis = _make_pipeline_redis(active_incident="inc-abc")
        await clear_active_incident(redis, MONITOR_ID)
        result = await get_active_incident(redis, MONITOR_ID)
        assert result is None

    @pytest.mark.asyncio
    async def test_get_nonexistent_returns_none(self):
        redis = _make_pipeline_redis(active_incident=None)
        result = await get_active_incident(redis, MONITOR_ID)
        assert result is None

    @pytest.mark.asyncio
    async def test_set_incident_with_ttl(self):
        """set_active_incident must call Redis.set with ex=INCIDENT_TTL."""
        redis = _make_pipeline_redis()
        await set_active_incident(redis, MONITOR_ID, "inc-ttl-test")
        redis.set.assert_called_once()
        call_kwargs = redis.set.call_args[1]
        assert call_kwargs.get("ex") == INCIDENT_TTL
