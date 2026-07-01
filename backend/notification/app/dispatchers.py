"""Notification dispatchers for email, Slack, and generic webhooks.

Stub behaviour:
  - Email: prints to console unless SMTP_HOST is set.
  - Slack:  prints to console unless target URL starts with https://hooks.slack.com.
  - Webhook: always POSTs (generic — URL is the integration target).

Retry: up to 3 attempts with exponential backoff (1s, 2s, 4s).
"""
import asyncio
import logging
import os
from email.message import EmailMessage

import aiosmtplib
import httpx

logger = logging.getLogger("notification.dispatchers")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_FROM = os.getenv("SMTP_FROM", "noreply@pingu.app")

MAX_RETRIES = 5


async def _with_retry(coro_fn, label: str) -> None:
    for attempt in range(MAX_RETRIES):
        try:
            await coro_fn()
            return
        except Exception as exc:
            wait = 2 ** attempt
            if attempt < MAX_RETRIES - 1:
                logger.warning("[%s] Attempt %d failed (%s); retrying in %ds", label, attempt + 1, exc, wait)
                await asyncio.sleep(wait)
            else:
                logger.error("[%s] All %d attempts failed: %s", label, MAX_RETRIES, exc)


async def dispatch_email(target: str, payload: dict, _: httpx.AsyncClient) -> None:
    monitor_name = payload.get('monitor_name', f"Monitor {payload['monitor_id'][:8]}")
    is_recovery = payload.get('is_recovery', False)
    
    # Prettier Subject
    if is_recovery:
        subject = f"✅ PingU: {monitor_name} is Back Online"
    elif payload['severity'] == "warning":
        subject = f"⚠️ PingU: Warning for {monitor_name}"
    else:
        subject = f"🚨 PingU: {monitor_name} is Down!"

    # Minimalistic Black and White HTML Template
    color = "#2eb886" if is_recovery else "#d9534f"
    if payload['severity'] == "warning" and not is_recovery:
        color = "#f0ad4e"
        
    status_text = "RESOLVED" if is_recovery else "ALERT"

    html_body = f"""
    <!DOCTYPE html>
    <html>
    <body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f9f9f9; color: #111827;">
        <div style="max-width: 600px; margin: 40px auto; background: #ffffff; border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);">
            <div style="border-top: 4px solid {color}; padding: 32px 32px 16px 32px; text-align: center;">
                <h1 style="margin: 0; font-size: 24px; font-weight: 700; letter-spacing: -0.025em; color: #111827;">
                    PingU
                </h1>
                <div style="margin-top: 16px; display: inline-block; padding: 4px 12px; border-radius: 9999px; font-size: 12px; font-weight: 600; letter-spacing: 0.05em; background-color: {color}20; color: {color};">
                    {status_text}
                </div>
            </div>
            <div style="padding: 16px 32px 32px 32px;">
                <h2 style="margin: 0 0 16px 0; font-size: 18px; font-weight: 600; color: #111827;">
                    {payload['message']}
                </h2>
                
                <div style="margin-top: 24px; border-top: 1px solid #e5e7eb; padding-top: 24px;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <tr>
                            <td style="padding: 8px 0; font-size: 14px; color: #6b7280; width: 120px;">Monitor</td>
                            <td style="padding: 8px 0; font-size: 14px; font-weight: 500; color: #111827;">{monitor_name}</td>
                        </tr>
                        <tr>
                            <td style="padding: 8px 0; font-size: 14px; color: #6b7280;">Severity</td>
                            <td style="padding: 8px 0; font-size: 14px; font-weight: 500; color: #111827; text-transform: capitalize;">{payload['severity']}</td>
                        </tr>
                        <tr>
                            <td style="padding: 8px 0; font-size: 14px; color: #6b7280;">Incident ID</td>
                            <td style="padding: 8px 0; font-size: 14px; font-family: monospace; color: #111827;">{payload['incident_id']}</td>
                        </tr>
                    </table>
                </div>
            </div>
            <div style="background-color: #f3f4f6; padding: 16px 32px; text-align: center; font-size: 12px; color: #6b7280;">
                You are receiving this because you are subscribed to alerts for {monitor_name}.
            </div>
        </div>
    </body>
    </html>
    """

    plain_body = (
        f"PingU {status_text}\n\n"
        f"Message: {payload['message']}\n"
        f"Monitor: {monitor_name}\n"
        f"Severity: {payload['severity']}\n"
        f"Incident: {payload['incident_id']}\n"
    )

    if not SMTP_HOST:
        logger.info("[EMAIL STUB] To=%s | Subject=%s", target, subject)
        return

    async def _send():
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = SMTP_FROM
        msg["To"] = target
        msg.set_content(plain_body)
        msg.add_alternative(html_body, subtype='html')
        await aiosmtplib.send(
            msg,
            hostname=SMTP_HOST,
            port=SMTP_PORT,
            username=SMTP_USER or None,
            password=SMTP_PASS or None,
            start_tls=True,
        )

    await _with_retry(_send, f"email:{target}")


async def dispatch_slack(target: str, payload: dict, client: httpx.AsyncClient) -> None:
    if not target.startswith("https://hooks.slack.com"):
        logger.info("[SLACK STUB] webhook=%s | %s", target[:40], payload["message"])
        return

    icon = ":white_check_mark:" if payload.get("is_recovery") else ":rotating_light:"
    slack_payload = {
        "text": f"{icon} *PingU Alert*\n*{payload['message']}*",
        "attachments": [
            {
                "color": "#2eb886" if payload.get("is_recovery") else "#d9534f",
                "fields": [
                    {"title": "Severity", "value": payload["severity"], "short": True},
                    {"title": "Incident ID", "value": payload["incident_id"][:8], "short": True},
                ],
            }
        ],
    }

    async def _send():
        resp = await client.post(target, json=slack_payload, timeout=10.0)
        resp.raise_for_status()

    await _with_retry(_send, f"slack:{target[:40]}")


async def dispatch_webhook(target: str, payload: dict, client: httpx.AsyncClient) -> None:
    async def _send():
        resp = await client.post(target, json=payload, timeout=10.0)
        resp.raise_for_status()

    await _with_retry(_send, f"webhook:{target[:40]}")


DISPATCHER_MAP = {
    "email":   dispatch_email,
    "slack":   dispatch_slack,
    "webhook": dispatch_webhook,
}
