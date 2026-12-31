"""
Persistent Background Job Queue + Real SMTP Email & Pluggable SMS/WhatsApp Senders.

Jobs run off the request thread inside worker.py (or scheduler loops) with exponential
retry backoff tracked in `background_jobs` (`pending` -> `sent` | `failed`).
When SMTP or SMS/WhatsApp env vars are not configured, deliveries are recorded as
SIMULATED_DELIVERED while strictly keeping sensitive ticket details masked.
"""

from __future__ import annotations

import json
import logging
import os
import re
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Any, Dict, Optional, Protocol

import httpx
from sqlalchemy.orm import Session

from action_models import ActionNotificationLog, ActionWebhookLog, BackgroundJob
from agents.tracer import _scrub_text_pii
from models import LiveGrievance

logger = logging.getLogger("samadhanai.notifications")


class SmsWhatsAppSender(Protocol):
    """Pluggable interface for outbound SMS / WhatsApp providers."""

    def is_configured(self) -> bool:
        ...

    def send(self, *, channel: str, to_address: str, subject: str, body: str) -> str:
        """Deliver message and return provider status token (e.g. 'SENT')."""
        ...


class HttpWebhookSmsWhatsAppSender:
    """Sends SMS/WhatsApp payloads to a configurable HTTP gateway URL (SMS_WEBHOOK_URL)."""

    def __init__(self, webhook_url: Optional[str] = None, bearer_token: Optional[str] = None):
        self.webhook_url = (
            webhook_url if webhook_url is not None else os.getenv("SMS_WEBHOOK_URL", "")
        ).strip()
        self.bearer_token = (
            bearer_token if bearer_token is not None else os.getenv("SMS_WEBHOOK_TOKEN", "")
        ).strip()

    def is_configured(self) -> bool:
        return bool(self.webhook_url and not self.webhook_url.startswith("your_"))

    def send(self, *, channel: str, to_address: str, subject: str, body: str) -> str:
        headers = {"Content-Type": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        resp = httpx.post(
            self.webhook_url,
            json={
                "channel": channel,
                "to": to_address,
                "subject": subject,
                "body": body,
            },
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"SMS/WhatsApp webhook failed: HTTP {resp.status_code}")
        return "SENT"


class TwilioSmsWhatsAppSender:
    """Sends SMS/WhatsApp via Twilio REST API when TWILIO_* env vars are configured."""

    def __init__(self):
        self.account_sid = (os.getenv("TWILIO_ACCOUNT_SID") or "").strip()
        self.auth_token = (os.getenv("TWILIO_AUTH_TOKEN") or "").strip()
        self.from_number = (os.getenv("TWILIO_FROM") or "").strip()

    def is_configured(self) -> bool:
        return bool(
            self.account_sid
            and self.auth_token
            and self.from_number
            and not self.account_sid.startswith("your_")
            and not self.auth_token.startswith("your_")
        )

    def send(self, *, channel: str, to_address: str, subject: str, body: str) -> str:
        digits = re.sub(r"\D", "", to_address or "")
        if len(digits) == 10:
            e164 = f"+91{digits}"
        elif digits:
            e164 = f"+{digits}"
        else:
            raise ValueError("Invalid recipient phone number for Twilio")

        prefix = "whatsapp:" if channel.upper() == "WHATSAPP" else ""
        from_val = self.from_number if self.from_number.startswith("whatsapp:") else f"{prefix}{self.from_number}"
        to_val = f"{prefix}{e164}"

        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        resp = httpx.post(
            url,
            data={"From": from_val, "To": to_val, "Body": body},
            auth=(self.account_sid, self.auth_token),
            timeout=10.0,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Twilio API error: HTTP {resp.status_code}")
        return "SENT"


_CUSTOM_SMS_SENDER: Optional[SmsWhatsAppSender] = None


def register_sms_whatsapp_sender(sender: Optional[SmsWhatsAppSender]) -> None:
    """Registers (or resets when None) a custom pluggable SMS/WhatsApp sender."""
    global _CUSTOM_SMS_SENDER
    _CUSTOM_SMS_SENDER = sender


def get_sms_whatsapp_sender() -> Optional[SmsWhatsAppSender]:
    """Resolves active pluggable SMS/WhatsApp sender from registration or env vars."""
    if _CUSTOM_SMS_SENDER is not None:
        return _CUSTOM_SMS_SENDER

    provider = (os.getenv("SMS_WHATSAPP_PROVIDER") or "").strip().lower()
    if provider == "twilio":
        tw = TwilioSmsWhatsAppSender()
        return tw if tw.is_configured() else None
    if provider in ("webhook", "http"):
        wh = HttpWebhookSmsWhatsAppSender()
        return wh if wh.is_configured() else None

    # Auto-detect when provider not explicitly set
    wh = HttpWebhookSmsWhatsAppSender()
    if wh.is_configured():
        return wh
    tw = TwilioSmsWhatsAppSender()
    if tw.is_configured():
        return tw
    return None


def is_smtp_configured() -> bool:
    host = (os.getenv("SMTP_HOST") or "").strip()
    return bool(host and not host.startswith("your_"))


def send_smtp_email(*, to_address: str, subject: str, body: str) -> None:
    """Sends a real email over SMTP using SMTP_* env configuration."""
    host = (os.getenv("SMTP_HOST") or "").strip()
    port = int((os.getenv("SMTP_PORT") or "587").strip() or 587)
    user = (os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").strip()
    from_addr = (os.getenv("SMTP_FROM") or user or "noreply@samadhan.local").strip()
    use_tls = (os.getenv("SMTP_USE_TLS") or "true").strip().lower() in ("1", "true", "yes", "on")

    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to_address
    msg["Subject"] = subject or "SamadhanAI Grievance Notification"
    msg.set_content(body or "")

    with smtplib.SMTP(host, port, timeout=10.0) as server:
        if use_tls:
            server.starttls()
        if user and password and not password.startswith("your_"):
            server.login(user, password)
        server.send_message(msg)


def _is_deliverable_email(addr: Optional[str]) -> bool:
    cleaned = (addr or "").strip()
    if not cleaned or "@" not in cleaned:
        return False
    lowered = cleaned.lower()
    if lowered.endswith((".invalid", ".local")) or "[confidential" in lowered:
        return False
    return True


def _is_deliverable_phone(addr: Optional[str]) -> bool:
    cleaned = (addr or "").strip()
    if not cleaned or "[confidential" in cleaned.lower():
        return False
    digits = re.sub(r"\D", "", cleaned)
    return len(digits) >= 8


def _sanitize_sensitive_notification(notif: ActionNotificationLog, ticket: Optional[LiveGrievance]) -> None:
    """Defense-in-depth: ensures sensitive tickets never leak PII or raw complaint details."""
    if ticket is None or not (ticket.sensitive or ticket.identity_hiding):
        return
    name_hint = None if (ticket.citizen_name or "").startswith("[") else ticket.citizen_name
    loc_hint = None if (ticket.broad_location_locality or "").startswith("[") else ticket.broad_location_locality
    if notif.subject:
        notif.subject = _scrub_text_pii(notif.subject, name_hint=name_hint, locality_hint=loc_hint)
    if notif.message_body:
        notif.message_body = _scrub_text_pii(notif.message_body, name_hint=name_hint, locality_hint=loc_hint)
    if notif.recipient_role == "CITIZEN":
        notif.recipient_address = "[CONFIDENTIAL_MASKED]"


def enqueue_background_job(
    db: Session,
    *,
    job_type: str,
    grievance_id: Optional[str],
    ref_id: Optional[int] = None,
    payload: Optional[Dict[str, Any]] = None,
    max_attempts: int = 3,
    commit: bool = True,
) -> BackgroundJob:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    job = BackgroundJob(
        job_type=job_type,
        grievance_id=grievance_id,
        ref_id=ref_id,
        payload_json=json.dumps(payload or {}, ensure_ascii=False),
        status="pending",
        attempts=0,
        max_attempts=max(1, int(max_attempts)),
        next_retry_at=now_str,
        last_error=None,
        created_at=now_str,
        updated_at=now_str,
    )
    db.add(job)
    if commit:
        db.commit()
        db.refresh(job)
    return job


def _parse_dt(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str:
        return None
    cleaned = str(dt_str).split(".")[0].strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            pass
    return None


def _process_webhook_job(db: Session, job: BackgroundJob) -> None:
    wh = db.query(ActionWebhookLog).filter(ActionWebhookLog.webhook_log_id == job.ref_id).first()
    if not wh:
        return

    meta = json.loads(job.payload_json or "{}")
    ext_url = (meta.get("external_webhook_url") or os.getenv("EXTERNAL_WEBHOOK_URL") or "").strip()
    if not ext_url or ext_url.startswith("your_") or ext_url.startswith("mock://"):
        wh.execution_mode = "SIMULATED_MOCK"
        wh.http_status = 200
        return

    payload = json.loads(wh.payload_json or "{}")
    resp = httpx.post(ext_url, json=payload, timeout=5.0)
    wh.http_status = resp.status_code
    wh.response_body = resp.text[:500]
    if resp.status_code >= 400:
        wh.execution_mode = "FAILED"
        raise RuntimeError(f"Webhook returned HTTP {resp.status_code}")
    wh.execution_mode = "LIVE_HTTP"


def _process_notification_job(db: Session, job: BackgroundJob) -> None:
    notif = db.query(ActionNotificationLog).filter(ActionNotificationLog.notification_id == job.ref_id).first()
    if not notif:
        return

    ticket = (
        db.query(LiveGrievance).filter(LiveGrievance.grievance_id == notif.grievance_id).first()
        if notif.grievance_id
        else None
    )
    _sanitize_sensitive_notification(notif, ticket)

    channel = (notif.channel or "").strip().upper()
    if channel == "IN_APP":
        notif.delivery_status = "DELIVERED"
        return

    if channel == "EMAIL":
        if is_smtp_configured() and _is_deliverable_email(notif.recipient_address):
            send_smtp_email(
                to_address=notif.recipient_address,
                subject=notif.subject or "SamadhanAI Grievance Update",
                body=notif.message_body,
            )
            notif.delivery_status = "SENT"
        else:
            notif.delivery_status = "SIMULATED_DELIVERED"
        return

    if channel in ("WHATSAPP", "SMS"):
        sender = get_sms_whatsapp_sender()
        if sender is not None and sender.is_configured() and _is_deliverable_phone(notif.recipient_address):
            status_val = sender.send(
                channel=channel,
                to_address=notif.recipient_address,
                subject=notif.subject or "",
                body=notif.message_body,
            )
            notif.delivery_status = status_val or "SENT"
        else:
            notif.delivery_status = "SIMULATED_DELIVERED"
        return

    notif.delivery_status = "SIMULATED_DELIVERED"


def _process_premortem_job(db: Session, job: BackgroundJob) -> None:
    if not job.grievance_id:
        return
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == job.grievance_id).first()
    if not ticket:
        return

    import main
    sla_calc = main.sla_predictor.calculate_sla(
        submission_date_str=ticket.submission_date,
        sla_days=ticket.sla_days,
        category_id=ticket.category_id,
        taluka=ticket.broad_location_taluka,
        department_id=ticket.department_id,
        sensitive=bool(ticket.sensitive or ticket.identity_hiding),
    )
    target_tier = "OVERDUE" if sla_calc["is_already_breached"] else sla_calc["alert_tier"]
    if target_tier not in ("ORANGE", "RED", "OVERDUE"):
        return

    is_protected = bool(ticket.sensitive or ticket.identity_hiding)
    pm_res = main.sla_predictor.generate_premortem_explanation(
        risk=sla_calc["risk"],
        sample_size=sla_calc["sample_size"],
        breach_count=sla_calc["breach_count"],
        fallback_level=sla_calc["fallback_level_used"],
        days_elapsed=sla_calc.get("days_elapsed", 0.0),
        sla_days=sla_calc["sla_days"],
        tier=target_tier,
        category=None if is_protected else ticket.category,
        category_id=None if is_protected else ticket.category_id,
        taluka=None if is_protected else ticket.broad_location_taluka,
        department_id=ticket.department_id,
        grievance_id=ticket.grievance_id,
        db=db,
        sensitive=is_protected,
        allow_llm=True,
    )
    if pm_res.get("premortem_generated"):
        ticket.sla_premortem_explanation = pm_res.get("premortem_explanation")
        ticket.sla_premortem_actor = pm_res.get("premortem_actor")
        ticket.sla_premortem_risk = round(sla_calc["risk"], 4)
        ticket.sla_premortem_sample_size = sla_calc["sample_size"]
        ticket.sla_premortem_breach_count = sla_calc["breach_count"]
        ticket.sla_premortem_days_elapsed = round(sla_calc.get("days_elapsed", 0.0), 2)


def process_background_queue(
    db: Session,
    *,
    now: Optional[datetime] = None,
    limit: int = 200,
    grievance_id: Optional[str] = None,
) -> Dict[str, int]:
    """Processes due `pending` background jobs with exponential retry and terminal `failed` state."""
    now_dt = now or datetime.now()
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    q = db.query(BackgroundJob).filter(BackgroundJob.status == "pending", BackgroundJob.next_retry_at <= now_str)
    if grievance_id:
        q = q.filter(BackgroundJob.grievance_id == grievance_id)
    jobs = q.order_by(BackgroundJob.id.asc()).limit(limit).all()

    sent_count = 0
    retried_count = 0
    failed_count = 0

    for job in jobs:
        due_dt = _parse_dt(job.next_retry_at)
        if due_dt and due_dt > now_dt:
            continue

        job.attempts = (job.attempts or 0) + 1
        job.updated_at = now_str
        try:
            if job.job_type == "WEBHOOK":
                _process_webhook_job(db, job)
            elif job.job_type == "NOTIFICATION":
                _process_notification_job(db, job)
            elif job.job_type == "PREMORTEM":
                _process_premortem_job(db, job)
            else:
                raise ValueError(f"Unknown background job type: {job.job_type}")

            job.status = "sent"
            job.last_error = None
            db.commit()
            sent_count += 1
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {str(exc)[:300]}"
            logger.warning("[BackgroundQueue] Job #%s (%s) attempt %s failed: %s", job.id, job.job_type, job.attempts, err_msg)
            job.last_error = err_msg
            if job.attempts >= (job.max_attempts or 3):
                job.status = "failed"
                if job.job_type == "NOTIFICATION" and job.ref_id:
                    notif = db.query(ActionNotificationLog).filter(ActionNotificationLog.notification_id == job.ref_id).first()
                    if notif:
                        notif.delivery_status = "FAILED"
                elif job.job_type == "WEBHOOK" and job.ref_id:
                    wh = db.query(ActionWebhookLog).filter(ActionWebhookLog.webhook_log_id == job.ref_id).first()
                    if wh:
                        wh.execution_mode = "FAILED"
                failed_count += 1
            else:
                backoff_secs = 60 * (2 ** (job.attempts - 1))
                job.status = "pending"
                job.next_retry_at = (now_dt + timedelta(seconds=backoff_secs)).strftime("%Y-%m-%d %H:%M:%S")
                retried_count += 1
            db.commit()

    return {"processed": len(jobs), "sent": sent_count, "retried": retried_count, "failed": failed_count}
