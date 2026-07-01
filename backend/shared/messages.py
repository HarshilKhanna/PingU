"""Shared Pydantic message contracts for inter-service RabbitMQ communication."""
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List


class CheckScheduledMessage(BaseModel):
    """Published by Scheduler, consumed by Executor."""
    monitor_id: str
    tenant_id: str
    check_type: str          # http | tcp | icmp
    target: str              # URL or host:port
    region: str
    scheduled_at: datetime


class CheckResultMessage(BaseModel):
    """Published by Executor, consumed by Metrics and Alerting."""
    monitor_id: str
    tenant_id: str
    region: str
    status: str              # up | down
    latency_ms: Optional[float] = None
    checked_at: datetime
    error_message: Optional[str] = None


class AlertFiredMessage(BaseModel):
    """Published by Alerting, consumed by Notification."""
    tenant_id: str
    monitor_id: str
    incident_id: str
    severity: str            # critical | warning | info
    message: str
    is_recovery: bool = False
    channel_targets: List[str] = []   # e.g. ["email:foo@bar.com", "slack:https://..."]
