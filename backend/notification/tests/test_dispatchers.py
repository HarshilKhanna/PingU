"""Tests for Notification dispatchers: email, Slack, webhook, retry logic."""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, call


PAYLOAD = {
    "tenant_id": "tenant-abc",
    "monitor_id": "monitor-xyz",
    "incident_id": "incident-123",
    "severity": "critical",
    "message": "Monitor monitor-xyz is down",
    "is_recovery": False,
    "channel_targets": [],
}

RECOVERY_PAYLOAD = {**PAYLOAD, "is_recovery": True, "severity": "info"}


# ─── Email dispatcher ─────────────────────────────────────────────────────────

class TestEmailDispatcher:
    @pytest.mark.asyncio
    async def test_email_stub_when_smtp_not_configured(self, caplog):
        """When SMTP_HOST is empty, just log — do not crash."""
        from app.dispatchers import dispatch_email
        import logging
        with patch("app.dispatchers.SMTP_HOST", ""):
            client = MagicMock()
            await dispatch_email("user@example.com", PAYLOAD, client)
        # No exception — just a stub log
        assert True  # reached here without error

    @pytest.mark.asyncio
    async def test_email_sends_when_smtp_configured(self):
        from app.dispatchers import dispatch_email
        with patch("app.dispatchers.SMTP_HOST", "smtp.example.com"):
            with patch("aiosmtplib.send", new_callable=AsyncMock) as mock_send:
                mock_send.return_value = None
                client = MagicMock()
                await dispatch_email("user@example.com", PAYLOAD, client)
                assert mock_send.called
                args = mock_send.call_args
                # Verify the To header and subject contain the right info
                msg = args[0][0]
                assert "user@example.com" in str(msg["To"])
                assert "ALERT" in msg["Subject"]

    @pytest.mark.asyncio
    async def test_recovery_email_subject_contains_recovery(self):
        from app.dispatchers import dispatch_email
        with patch("app.dispatchers.SMTP_HOST", "smtp.example.com"):
            with patch("aiosmtplib.send", new_callable=AsyncMock) as mock_send:
                mock_send.return_value = None
                await dispatch_email("user@example.com", RECOVERY_PAYLOAD, MagicMock())
                msg = mock_send.call_args[0][0]
                assert "RECOVERY" in msg["Subject"]

    @pytest.mark.asyncio
    async def test_email_retry_on_failure_then_success(self):
        """Email should retry up to MAX_RETRIES=3 times."""
        from app.dispatchers import dispatch_email
        with patch("app.dispatchers.SMTP_HOST", "smtp.example.com"):
            call_count = 0
            async def flaky_send(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                if call_count < 3:
                    raise ConnectionError("SMTP error")

            with patch("aiosmtplib.send", side_effect=flaky_send):
                with patch("asyncio.sleep", new_callable=AsyncMock):
                    await dispatch_email("user@example.com", PAYLOAD, MagicMock())
            assert call_count == 3


# ─── Slack dispatcher ─────────────────────────────────────────────────────────

class TestSlackDispatcher:
    @pytest.mark.asyncio
    async def test_slack_stub_for_non_hook_url(self, caplog):
        """URLs that don't start with hooks.slack.com are stubbed."""
        from app.dispatchers import dispatch_slack
        client = MagicMock()
        await dispatch_slack("https://mywebhook.example.com/hook", PAYLOAD, client)
        # No HTTP call made
        client.post.assert_not_called()

    @pytest.mark.asyncio
    async def test_slack_posts_to_real_hook(self):
        from app.dispatchers import dispatch_slack
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        client = MagicMock()
        client.post = AsyncMock(return_value=mock_resp)

        await dispatch_slack("https://hooks.slack.com/services/T00/B00/xxx", PAYLOAD, client)
        assert client.post.called
        call_kwargs = client.post.call_args
        posted_payload = call_kwargs[1]["json"]
        assert "text" in posted_payload
        assert ":rotating_light:" in posted_payload["text"]  # alert icon

    @pytest.mark.asyncio
    async def test_slack_recovery_uses_checkmark_icon(self):
        from app.dispatchers import dispatch_slack
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        client = MagicMock()
        client.post = AsyncMock(return_value=mock_resp)

        await dispatch_slack("https://hooks.slack.com/services/T00/B00/xxx",
                             RECOVERY_PAYLOAD, client)
        posted_payload = client.post.call_args[1]["json"]
        assert ":white_check_mark:" in posted_payload["text"]


# ─── Webhook dispatcher ───────────────────────────────────────────────────────

class TestWebhookDispatcher:
    @pytest.mark.asyncio
    async def test_webhook_posts_full_payload(self):
        from app.dispatchers import dispatch_webhook
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        client = MagicMock()
        client.post = AsyncMock(return_value=mock_resp)

        await dispatch_webhook("https://hooks.example.com/pingu", PAYLOAD, client)
        assert client.post.called
        posted = client.post.call_args[1]["json"]
        assert posted["incident_id"] == "incident-123"

    @pytest.mark.asyncio
    async def test_webhook_raises_on_http_error(self):
        from app.dispatchers import dispatch_webhook
        import httpx
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock(
            side_effect=httpx.HTTPStatusError("500", request=MagicMock(), response=MagicMock())
        )
        client = MagicMock()
        client.post = AsyncMock(return_value=mock_resp)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            # After MAX_RETRIES all fail — should not raise outside, just log
            await dispatch_webhook("https://hooks.example.com/pingu", PAYLOAD, client)
        # All 3 retries were attempted
        assert client.post.call_count == 3


# ─── dispatch_payload (integration) ──────────────────────────────────────────

class TestDispatchPayload:
    @pytest.mark.asyncio
    async def test_no_channel_targets_logs_only(self, caplog):
        """Zero channel targets should just log, not crash."""
        from app.main import dispatch_payload
        payload = {**PAYLOAD, "channel_targets": []}
        redis = MagicMock()
        client = MagicMock()
        await dispatch_payload(payload, redis, client)
        # No crash

    @pytest.mark.asyncio
    async def test_unknown_channel_type_logged_and_skipped(self, caplog):
        from app.main import dispatch_payload
        payload = {**PAYLOAD, "channel_targets": ["sms:+1234567890"]}
        redis = MagicMock()
        client = MagicMock()
        await dispatch_payload(payload, redis, client)
        # Unknown type skipped without crash

    @pytest.mark.asyncio
    async def test_malformed_channel_target_skipped(self, caplog):
        from app.main import dispatch_payload
        payload = {**PAYLOAD, "channel_targets": ["nodashes"]}
        redis = MagicMock()
        client = MagicMock()
        await dispatch_payload(payload, redis, client)
        # Malformed target skipped without crash
