"""Tests for Item 2: Background job retry queue (Pre-Mortem/webhooks/notifications), SMTP, pluggable SMS/WhatsApp."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock
import uuid

from fastapi.testclient import TestClient

import main
import notifications
from action_models import ActionNotificationLog, ActionWebhookLog, BackgroundJob
from models import LiveGrievance


def _signup_citizen(client: TestClient, idx: int = 1):
    phone = f"92{idx % 10}5{int(uuid.uuid4().hex[:6], 16) % 900000 + 100000:06d}"
    res = client.post(
        "/api/auth/signup",
        json={"name": f"Queue Citizen {idx}", "phone": phone, "password": "StrongPass#1"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"], phone


def test_grievance_creation_queues_jobs_and_unconfigured_worker_marks_simulated(db_session, monkeypatch):
    monkeypatch.setattr(main.intake_agent, "client", None)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMS_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("SMS_WHATSAPP_PROVIDER", raising=False)
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    notifications.register_sms_whatsapp_sender(None)

    client = TestClient(main.app)
    cit_hdr, _, phone = _signup_citizen(client, 1)

    res = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "complaint_text": "Massive potholes near Station Road bus stop in Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "citizen_contact": phone,
        },
    )
    assert res.status_code == 201, res.text
    gid = res.json()["grievance_id"]

    # Request thread enqueued PREMORTEM, WEBHOOK, NOTIFICATION in pending state (no blocking delivery)
    jobs = db_session.query(BackgroundJob).filter(BackgroundJob.grievance_id == gid).all()
    job_types = {j.job_type for j in jobs}
    assert "WEBHOOK" in job_types
    assert "NOTIFICATION" in job_types
    assert "PREMORTEM" in job_types
    assert all(j.status == "pending" and j.attempts == 0 for j in jobs)

    wh_before = db_session.query(ActionWebhookLog).filter(ActionWebhookLog.grievance_id == gid).first()
    assert wh_before is not None and wh_before.execution_mode == "QUEUED"

    # Worker drains queue with unconfigured SMTP/SMS -> SIMULATED & job status='sent'
    import worker
    worker.run_worker_once()

    db_session.expire_all()
    jobs_after = db_session.query(BackgroundJob).filter(BackgroundJob.grievance_id == gid).all()
    assert all(j.status == "sent" and j.attempts == 1 for j in jobs_after)

    wh_after = db_session.query(ActionWebhookLog).filter(ActionWebhookLog.grievance_id == gid).first()
    assert wh_after.execution_mode == "SIMULATED_MOCK"
    assert wh_after.http_status == 200

    notif_email = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == gid,
        ActionNotificationLog.channel == "EMAIL",
    ).first()
    assert notif_email is not None and notif_email.delivery_status == "SIMULATED_DELIVERED"


def test_real_smtp_and_pluggable_sms_sender_with_sensitive_pii_scrub(db_session, monkeypatch):
    sent_emails = []
    sent_sms = []

    class _FakeSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, u, p):
            pass

        def send_message(self, msg):
            sent_emails.append({"to": msg["To"], "subject": msg["Subject"], "body": msg.get_content()})

    class _CustomSmsSender:
        def is_configured(self) -> bool:
            return True

        def send(self, *, channel: str, to_address: str, subject: str, body: str) -> str:
            sent_sms.append({"channel": channel, "to": to_address, "body": body})
            return "SENT"

    monkeypatch.setenv("SMTP_HOST", "smtp.example.org")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_FROM", "alerts@nanded.gov.in")
    monkeypatch.setattr(notifications.smtplib, "SMTP", _FakeSMTP)
    notifications.register_sms_whatsapp_sender(_CustomSmsSender())

    try:
        gid = f"GRV-Q-{uuid.uuid4().hex[:6].upper()}"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db_session.add(
            LiveGrievance(
                grievance_id=gid,
                complaint_text="Confidential bribe case",
                original_text="Bribe demanded by Rajesh Kumar 9876543210 in Secret Lane",
                category_id="C026",
                category="Public Safety",
                department_id="D016",
                broad_location_taluka="Mukhed",
                broad_location_locality="Secret Lane",
                citizen_name="Rajesh Kumar",
                citizen_contact="9876543210",
                status="Pending Review",
                priority="CRITICAL",
                sensitive=True,
                identity_hiding=True,
                submission_date=now_str,
            )
        )
        # Normal email & SMS notification rows (with leaked raw PII in body to prove defense-in-depth scrubbing)
        n_email = ActionNotificationLog(
            grievance_id=gid,
            channel="EMAIL",
            recipient_role="SUPERVISOR",
            recipient_address="supervisor@nanded.gov.in",
            language="en",
            subject="Urgent ticket for Rajesh Kumar 9876543210",
            message_body="Details from Secret Lane by Rajesh Kumar (9876543210)",
            delivery_status="PENDING",
            created_at=now_str,
        )
        n_wa = ActionNotificationLog(
            grievance_id=gid,
            channel="WHATSAPP",
            recipient_role="CITIZEN",
            recipient_address="9876543210",
            language="en",
            subject="Update",
            message_body="Your sensitive ticket at Secret Lane is registered.",
            delivery_status="PENDING",
            created_at=now_str,
        )
        db_session.add_all([n_email, n_wa])
        db_session.flush()
        notifications.enqueue_background_job(db_session, job_type="NOTIFICATION", grievance_id=gid, ref_id=n_email.notification_id, commit=False)
        notifications.enqueue_background_job(db_session, job_type="NOTIFICATION", grievance_id=gid, ref_id=n_wa.notification_id, commit=False)
        db_session.commit()

        res = notifications.process_background_queue(db_session, grievance_id=gid)
        assert res["sent"] == 2
        assert len(sent_emails) == 1
        assert "Rajesh Kumar" not in sent_emails[0]["body"]
        assert "9876543210" not in sent_emails[0]["body"]
        assert "Secret Lane" not in sent_emails[0]["body"]
        assert "[REDACTED_PHONE]" in sent_emails[0]["body"]

        # Sensitive citizen WA address was masked to [CONFIDENTIAL_MASKED], so external SMS sender is NOT given real phone
        assert len(sent_sms) == 0
        db_session.refresh(n_email)
        db_session.refresh(n_wa)
        assert n_email.delivery_status == "SENT"
        assert n_wa.delivery_status == "SIMULATED_DELIVERED"

        # Non-sensitive SMS/WhatsApp dispatches via pluggable sender
        gid_pub = f"GRV-QPUB-{uuid.uuid4().hex[:5].upper()}"
        db_session.add(
            LiveGrievance(
                grievance_id=gid_pub,
                complaint_text="Broken streetlight",
                category_id="C009",
                department_id="D005",
                status="Assigned",
                priority="MEDIUM",
                sensitive=False,
                identity_hiding=False,
                submission_date=now_str,
            )
        )
        n_pub = ActionNotificationLog(
            grievance_id=gid_pub,
            channel="WHATSAPP",
            recipient_role="CITIZEN",
            recipient_address="9823001122",
            language="en",
            subject="Update",
            message_body="Streetlight work order assigned.",
            delivery_status="PENDING",
            created_at=now_str,
        )
        db_session.add(n_pub)
        db_session.flush()
        notifications.enqueue_background_job(db_session, job_type="NOTIFICATION", grievance_id=gid_pub, ref_id=n_pub.notification_id, commit=True)
        notifications.process_background_queue(db_session, grievance_id=gid_pub)
        db_session.refresh(n_pub)
        assert n_pub.delivery_status == "SENT"
        assert len(sent_sms) == 1 and sent_sms[0]["to"] == "9823001122"
    finally:
        notifications.register_sms_whatsapp_sender(None)


def test_background_queue_retry_backoff_and_terminal_failed_state(db_session, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.org")
    monkeypatch.setattr(
        notifications,
        "send_smtp_email",
        lambda **kw: (_ for _ in ()).throw(RuntimeError("SMTP 503 temporary failure")),
    )

    gid = f"GRV-RETRY-{uuid.uuid4().hex[:5].upper()}"
    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    n_row = ActionNotificationLog(
        grievance_id=gid,
        channel="EMAIL",
        recipient_role="DEPARTMENT_OFFICER",
        recipient_address="dept@nanded.gov.in",
        language="en",
        subject="Retry test",
        message_body="Please review ticket.",
        delivery_status="PENDING",
        created_at=now_str,
    )
    db_session.add(n_row)
    db_session.flush()
    job = notifications.enqueue_background_job(
        db_session,
        job_type="NOTIFICATION",
        grievance_id=gid,
        ref_id=n_row.notification_id,
        max_attempts=3,
        commit=True,
    )

    # Attempt 1 fails -> status remains pending, next_retry_at pushed +60s
    r1 = notifications.process_background_queue(db_session, now=now, grievance_id=gid)
    assert r1["retried"] == 1
    db_session.refresh(job)
    assert job.status == "pending"
    assert job.attempts == 1
    assert "SMTP 503" in job.last_error

    # Running again before next_retry_at does NOT burn attempt 2
    r_early = notifications.process_background_queue(db_session, now=now + timedelta(seconds=20), grievance_id=gid)
    assert r_early["processed"] == 0

    # Attempt 2 fails after +65s -> still pending, next_retry_at +120s
    r2 = notifications.process_background_queue(db_session, now=now + timedelta(seconds=65), grievance_id=gid)
    assert r2["retried"] == 1
    db_session.refresh(job)
    assert job.status == "pending"
    assert job.attempts == 2

    # Attempt 3 fails after +200s -> terminal 'failed'
    r3 = notifications.process_background_queue(db_session, now=now + timedelta(seconds=200), grievance_id=gid)
    assert r3["failed"] == 1
    db_session.refresh(job)
    db_session.refresh(n_row)
    assert job.status == "failed"
    assert job.attempts == 3
    assert n_row.delivery_status == "FAILED"
