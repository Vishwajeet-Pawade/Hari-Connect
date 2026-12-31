from sqlalchemy import Column, String, Integer, Text
from database import Base


class ActionWebhookLog(Base):
    """Stores outbound webhook dispatches (mock or live n8n/Zapier) for Feature 06."""
    __tablename__ = "action_webhook_logs"

    webhook_log_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    department_id = Column(String, nullable=True)
    mock_webhook_id = Column(String, nullable=True)
    target_url = Column(String, nullable=False)
    action_type = Column(String, nullable=False)
    payload_json = Column(Text, nullable=False)
    http_status = Column(Integer, nullable=False, default=200)
    response_body = Column(Text, nullable=True)
    execution_mode = Column(String, nullable=False, default="SIMULATED_MOCK")
    created_at = Column(String, nullable=False)


class ActionNotificationLog(Base):
    """Stores simulated real-time WhatsApp and Email notifications for Feature 06."""
    __tablename__ = "action_notification_logs"

    notification_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    channel = Column(String, nullable=False)  # WHATSAPP | EMAIL
    recipient_role = Column(String, nullable=False)  # CITIZEN | DEPARTMENT_OFFICER | SUPERVISOR
    recipient_address = Column(String, nullable=True)
    language = Column(String, nullable=False, default="en")  # mr | hi | en
    subject = Column(String, nullable=True)
    message_body = Column(Text, nullable=False)
    delivery_status = Column(String, nullable=False, default="SIMULATED_DELIVERED")
    created_at = Column(String, nullable=False)


class BackgroundJob(Base):
    """Persistent retry queue for off-thread webhooks, notifications, and Pre-Mortem generation."""
    __tablename__ = "background_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    job_type = Column(String, nullable=False, index=True)  # PREMORTEM | WEBHOOK | NOTIFICATION
    grievance_id = Column(String, nullable=True, index=True)
    ref_id = Column(Integer, nullable=True)
    payload_json = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="pending", index=True)  # pending | sent | failed
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    next_retry_at = Column(String, nullable=False, index=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)
