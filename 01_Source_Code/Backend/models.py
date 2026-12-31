from sqlalchemy import Column, String, Integer, Float, Boolean, Text
from database import Base

class Category(Base):
    __tablename__ = "categories"

    category_id = Column(String, primary_key=True, index=True)
    category = Column(String, nullable=False, index=True)
    subcategory = Column(String, nullable=False)
    responsible_department_id = Column(String, nullable=False, index=True)
    responsible_department = Column(String, nullable=True)
    default_assignee = Column(String, nullable=True)
    sla_days = Column(Integer, nullable=False, default=7)
    sensitive = Column(Boolean, nullable=False, default=False)
    identity_hiding = Column(Boolean, nullable=False, default=False)
    default_priority = Column(String, nullable=False, default="MEDIUM")
    auto_resolution_allowed = Column(Boolean, nullable=False, default=True)
    policy_note = Column(Text, nullable=True)
    required_fields = Column(Text, nullable=True)
    evidence_mode = Column(String, nullable=True)
    escalation_hours = Column(String, nullable=True, default="24|12")
    policy_version = Column(String, nullable=True, default="V1")

class Department(Base):
    __tablename__ = "departments"

    department_id = Column(String, primary_key=True, index=True)
    department_name = Column(String, nullable=False, index=True)
    service_scope = Column(Text, nullable=True)
    jurisdiction_type = Column(String, nullable=True)
    jurisdiction_mapping = Column(Text, nullable=True)
    contact_email_demo = Column(String, nullable=True)
    contact_channel = Column(String, nullable=True)
    mock_webhook_id = Column(String, nullable=True)
    is_real_contact = Column(Boolean, nullable=False, default=False)
    notes = Column(Text, nullable=True)

class GrievanceHistory(Base):
    __tablename__ = "grievance_history"

    grievance_id = Column(String, primary_key=True, index=True)
    complaint_text = Column(Text, nullable=False)
    category_id = Column(String, nullable=True, index=True)
    category = Column(String, nullable=True)
    subcategory = Column(String, nullable=True)
    department_id = Column(String, nullable=True, index=True)
    broad_location_taluka = Column(String, nullable=True, index=True)
    broad_location_locality = Column(String, nullable=True)
    submission_date = Column(String, nullable=True)
    resolution_date = Column(String, nullable=True)
    status = Column(String, nullable=False, default="In Progress")
    resolution_text = Column(Text, nullable=True)
    citizen_feedback = Column(String, nullable=True)
    priority = Column(String, nullable=False, default="MEDIUM")
    sla_days = Column(Integer, nullable=False, default=7)
    sensitive = Column(Boolean, nullable=False, default=False)
    identity_hiding = Column(Boolean, nullable=False, default=False)
    resolution_actor = Column(String, nullable=True)
    ai_auto_closed = Column(Boolean, nullable=False, default=False)
    data_origin = Column(String, nullable=True, default="SYNTHETIC_DEMO")

class LiveGrievance(Base):
    __tablename__ = "live_grievances"

    grievance_id = Column(String, primary_key=True, index=True)
    complaint_text = Column(Text, nullable=False)
    category_id = Column(String, nullable=True, index=True)
    category = Column(String, nullable=True)
    subcategory = Column(String, nullable=True)
    department_id = Column(String, nullable=True, index=True)
    broad_location_taluka = Column(String, nullable=True, index=True)
    broad_location_locality = Column(String, nullable=True)
    submission_date = Column(String, nullable=True)
    resolution_date = Column(String, nullable=True)
    status = Column(String, nullable=False, default="In Progress")
    resolution_text = Column(Text, nullable=True)
    citizen_feedback = Column(String, nullable=True)
    priority = Column(String, nullable=False, default="MEDIUM")
    sla_days = Column(Integer, nullable=False, default=7)
    sensitive = Column(Boolean, nullable=False, default=False)
    identity_hiding = Column(Boolean, nullable=False, default=False)
    resolution_actor = Column(String, nullable=True)
    ai_auto_closed = Column(Boolean, nullable=False, default=False)
    data_origin = Column(String, nullable=True, default="LIVE_PORTAL")

    # Live portal fields
    citizen_name = Column(String, nullable=True)
    citizen_contact = Column(String, nullable=True)
    ai_summary = Column(Text, nullable=True)
    sentiment = Column(String, nullable=True)
    ai_confidence = Column(Float, nullable=True)
    policy_gate_status = Column(String, nullable=True) # AUTO_ROUTED, AUTO_RESOLVED, HUMAN_REVIEW_REQUIRED
    policy_gate_reason = Column(Text, nullable=True)
    retrieved_case_ids = Column(Text, nullable=True) # JSON array string
    incident_group_id = Column(String, nullable=True, index=True)
    suggested_incident_id = Column(String, nullable=True)
    sla_due_date = Column(String, nullable=True)
    original_sla_due_date = Column(String, nullable=True)
    sla_breach_risk = Column(Boolean, nullable=False, default=False)
    sla_risk_score = Column(Float, nullable=True)
    sla_alert_tier = Column(String, nullable=True, default="GREEN")
    sla_last_alerted_tier = Column(String, nullable=True)
    sla_fallback_level = Column(String, nullable=True)
    sla_sample_size = Column(Integer, nullable=True)
    sla_breach_count = Column(Integer, nullable=True)
    elapsed_ratio = Column(Float, nullable=True)
    sla_premortem_explanation = Column(Text, nullable=True)
    sla_premortem_actor = Column(String, nullable=True)
    sla_premortem_risk = Column(Float, nullable=True)
    sla_premortem_sample_size = Column(Integer, nullable=True)
    sla_premortem_breach_count = Column(Integer, nullable=True)
    sla_premortem_days_elapsed = Column(Float, nullable=True)
    is_overdue = Column(Boolean, nullable=False, default=False)
    dispute_count = Column(Integer, nullable=False, default=0)
    dispute_reason = Column(Text, nullable=True)

    # Repeat-complaint stars, confirmation loop & original text preservation
    citizen_user_id = Column(String, nullable=True, index=True)
    citizen_contact_hash = Column(String, nullable=True, index=True)
    repeat_count = Column(Integer, nullable=False, default=0)
    stars = Column(Integer, nullable=False, default=1)
    last_reminder_at = Column(String, nullable=True)
    original_language = Column(String, nullable=True)
    original_complaint_text = Column(Text, nullable=True)
    original_text = Column(Text, nullable=True)
    detected_language = Column(String, nullable=True)
    awaiting_confirmation_since = Column(String, nullable=True)

    # Location, GPS and Image Evidence
    district = Column(String, nullable=True, default="Nanded")
    photo_url = Column(Text, nullable=True)
    gps_latitude = Column(Float, nullable=True)
    gps_longitude = Column(Float, nullable=True)
    gps_address = Column(String, nullable=True)
    vote_count = Column(Integer, nullable=False, default=0)

    # Spam & Abuse Detection (Phase 3)
    spam_flagged = Column(Boolean, nullable=False, default=False)
    spam_reason = Column(Text, nullable=True)
    spam_rules = Column(Text, nullable=True)
    abusive_language_flag = Column(Boolean, nullable=False, default=False)
    sms_whatsapp_opt_in = Column(Boolean, nullable=False, default=True)
    status_note = Column(Text, nullable=True)
    last_no_officer_alert_at = Column(String, nullable=True)
    assigned_officer_id = Column(String, nullable=True, index=True)
    assigned_officer_name = Column(String, nullable=True)
    assigned_field_worker_id = Column(String, nullable=True, index=True)
    assigned_field_worker_name = Column(String, nullable=True)
    reassignment_count = Column(Integer, nullable=False, default=0)

    # E1 Live Policy Versioning & Dynamic Fields
    policy_version = Column(String, nullable=True, default="V1")
    required_fields = Column(Text, nullable=True)
    answers_json = Column(Text, nullable=True)
    missing_invalid_fields = Column(Text, nullable=True)
    evidence_mode = Column(String, nullable=True)
    escalation_hours = Column(String, nullable=True, default="24|12")
    local_rule_applied = Column(Boolean, nullable=False, default=False)

    # E7 Escalation Ladder State (never overwrites submission_date or sla_due_date)
    escalation_level = Column(String, nullable=True, default="OFFICER")
    escalation_owner_role = Column(String, nullable=True)
    escalation_owner_id = Column(String, nullable=True)
    escalation_owner_name = Column(String, nullable=True)
    level_due_at = Column(String, nullable=True)
    human_intervention_flagged = Column(Boolean, nullable=False, default=False)

class Reminder(Base):
    __tablename__ = "reminders"

    reminder_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    citizen_contact_hash = Column(String, nullable=True, index=True)
    complaint_text = Column(Text, nullable=True)
    detected_language = Column(String, nullable=True)
    stars_after = Column(Integer, nullable=False, default=1)
    created_at = Column(String, nullable=False)


class InfoRequest(Base):
    __tablename__ = "info_requests"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    requested_by = Column(String, nullable=False)
    type = Column(String, nullable=False)
    note = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="OPEN")
    created_at = Column(String, nullable=False)
    answered_at = Column(String, nullable=True)


class User(Base):
    __tablename__ = "users"

    user_id = Column(String, primary_key=True, index=True)
    role = Column(String, nullable=False, index=True)  # citizen | officer
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True, unique=True, index=True)
    email = Column(String, nullable=True, index=True)
    fcm_token = Column(String, nullable=True)
    username = Column(String, nullable=False, unique=True, index=True)
    department_id = Column(String, nullable=True)
    password_hash = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=False)
    last_assigned_at = Column(String, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(String, nullable=False)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    session_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    token_hash = Column(String, nullable=False, unique=True, index=True)
    user_id = Column(String, nullable=False, index=True)
    role = Column(String, nullable=False, index=True)
    username = Column(String, nullable=False)
    display_name = Column(String, nullable=False)
    department_id = Column(String, nullable=True)
    expires_at = Column(String, nullable=False)
    revoked = Column(Boolean, nullable=False, default=False)
    created_at = Column(String, nullable=False)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    attempt_key = Column(String, primary_key=True, index=True)
    fail_count = Column(Integer, nullable=False, default=0)
    locked_until = Column(String, nullable=True)
    last_attempt_at = Column(String, nullable=False)

class AuditLog(Base):
    __tablename__ = "audit_logs"

    log_id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=True, index=True)
    actor = Column(String, nullable=False) # AI_SYSTEM | HUMAN_OFFICER | CITIZEN
    model = Column(String, nullable=True)
    confidence = Column(Float, nullable=True)
    risk_score = Column(Float, nullable=True) # Distinct empirical delay risk
    sample_size = Column(Integer, nullable=True) # Historical cases sample size
    tool_action = Column(String, nullable=True)
    policy_rule = Column(String, nullable=True)
    reasoning = Column(Text, nullable=True)
    timestamp = Column(String, nullable=False)

class ComplaintStatusHistory(Base):
    """Stores full chronological lifecycle transitions for grievances."""
    __tablename__ = "complaint_status_history"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    previous_status = Column(String, nullable=True)
    new_status = Column(String, nullable=False)
    stage_name = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    remarks = Column(Text, nullable=True)
    updated_by = Column(String, nullable=False)
    updated_by_role = Column(String, nullable=False, default="DEPARTMENT_OFFICER") # CITIZEN | DEPARTMENT_OFFICER | AI_SYSTEM | MAGISTRATE
    department_id = Column(String, nullable=True)
    timestamp = Column(String, nullable=False)
    is_public = Column(Boolean, nullable=False, default=True)
    supporting_photo_url = Column(Text, nullable=True)

class ChatSession(Base):
    """Stores persistent citizen chatbot conversations and accumulated complaint drafts."""
    __tablename__ = "chat_sessions"

    session_id = Column(String, primary_key=True, index=True)
    citizen_user_id = Column(String, nullable=True, index=True)
    language = Column(String, nullable=False, default="mr") # mr | hi | en
    collected_data_json = Column(Text, nullable=False, default="{}")
    messages_json = Column(Text, nullable=False, default="[]")
    is_submitted = Column(Boolean, nullable=False, default=False)
    grievance_id = Column(String, nullable=True, index=True)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class IdCounter(Base):
    """Atomic sequence counter table for concurrency-safe ID allocation."""
    __tablename__ = "id_counters"

    counter_name = Column(String, primary_key=True)
    next_val = Column(Integer, nullable=False, default=1)


class SchedulerLock(Base):
    """Database lease lock ensuring only one SLA scheduler sweep runs at a time."""
    __tablename__ = "scheduler_locks"

    lock_name = Column(String, primary_key=True)
    owner_id = Column(String, nullable=False)
    acquired_at = Column(Float, nullable=False)
    expires_at = Column(Float, nullable=False)


class CitizenOTP(Base):
    """Stores short-lived hashed OTP challenges for Citizen Phone + OTP sign-in."""
    __tablename__ = "otp_challenges"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    phone = Column(String, nullable=False, index=True)
    otp_hash = Column(String, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(String, nullable=False)
    consumed = Column(Boolean, nullable=False, default=False)
    created_at = Column(String, nullable=False)
