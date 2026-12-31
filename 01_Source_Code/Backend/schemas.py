from typing import Optional, List, Dict, Any
from pydantic import BaseModel

class CategoryBase(BaseModel):
    category_id: str
    category: str
    subcategory: str
    responsible_department_id: str
    responsible_department: Optional[str] = None
    default_assignee: Optional[str] = None
    sla_days: int = 7
    sensitive: bool = False
    identity_hiding: bool = False
    default_priority: str = "MEDIUM"
    auto_resolution_allowed: bool = True
    policy_note: Optional[str] = None
    required_fields: Optional[str] = None
    evidence_mode: Optional[str] = None
    escalation_hours: Optional[str] = "24|12"
    policy_version: Optional[str] = "V1"

    class Config:
        from_attributes = True

class DepartmentBase(BaseModel):
    department_id: str
    department_name: str
    service_scope: Optional[str] = None
    jurisdiction_type: Optional[str] = None
    jurisdiction_mapping: Optional[str] = None
    contact_email_demo: Optional[str] = None
    contact_channel: Optional[str] = None
    mock_webhook_id: Optional[str] = None
    is_real_contact: bool = False
    notes: Optional[str] = None

    class Config:
        from_attributes = True

class GrievanceCreate(BaseModel):
    complaint_text: str
    citizen_name: Optional[str] = None
    citizen_contact: Optional[str] = None
    category_id: Optional[str] = None
    district: Optional[str] = None
    broad_location_taluka: Optional[str] = None
    broad_location_locality: Optional[str] = None
    district_suggestion: Optional[str] = None
    priority: Optional[str] = None
    sensitive: Optional[bool] = None
    identity_hiding: Optional[bool] = None
    audio_base64: Optional[str] = None
    photo_url: Optional[str] = None
    gps_latitude: Optional[float] = None
    gps_longitude: Optional[float] = None
    gps_address: Optional[str] = None
    sms_whatsapp_opt_in: bool = True
    answers_json: Optional[Any] = None
    different_spot: bool = False
    idempotency_key: Optional[str] = None


class SimilarOpenPrecheckRequest(BaseModel):
    category_id: Optional[str] = None
    category: Optional[str] = None
    broad_location_taluka: Optional[str] = None
    identity_hiding: bool = False
    sensitive: bool = False

class GrievanceOut(BaseModel):
    grievance_id: str
    complaint_text: str
    category_id: Optional[str] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    district: Optional[str] = None
    broad_location_taluka: Optional[str] = None
    broad_location_locality: Optional[str] = None
    district_suggestion: Optional[str] = None
    photo_url: Optional[str] = None
    gps_latitude: Optional[float] = None
    gps_longitude: Optional[float] = None
    gps_address: Optional[str] = None
    sms_whatsapp_opt_in: bool = True
    answers_json: Optional[Any] = None
    submission_date: Optional[str] = None
    resolution_date: Optional[str] = None
    status: str
    resolution_text: Optional[str] = None
    citizen_feedback: Optional[str] = None
    priority: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    resolution_actor: Optional[str] = None
    ai_auto_closed: bool
    data_origin: Optional[str] = None

    # Live portal fields
    citizen_name: Optional[str] = None
    citizen_contact: Optional[str] = None
    ai_summary: Optional[str] = None
    sentiment: Optional[str] = None
    ai_confidence: Optional[float] = None
    policy_gate_status: Optional[str] = None
    policy_gate_reason: Optional[str] = None
    retrieved_case_ids: Optional[str] = None
    incident_group_id: Optional[str] = None
    suggested_incident_id: Optional[str] = None
    sla_due_date: Optional[str] = None
    original_sla_due_date: Optional[str] = None
    sla_breach_risk: bool = False
    sla_risk_score: Optional[float] = None
    sla_alert_tier: Optional[str] = "GREEN"
    sla_last_alerted_tier: Optional[str] = None
    sla_fallback_level: Optional[str] = None
    sla_sample_size: Optional[int] = None
    sla_breach_count: Optional[int] = None
    elapsed_ratio: Optional[float] = None
    sla_premortem_explanation: Optional[str] = None
    sla_premortem_actor: Optional[str] = None
    sla_premortem_risk: Optional[float] = None
    sla_premortem_sample_size: Optional[int] = None
    sla_premortem_breach_count: Optional[int] = None
    sla_premortem_days_elapsed: Optional[float] = None
    is_overdue: bool = False
    dispute_count: int = 0
    dispute_reason: Optional[str] = None
    vote_count: int = 0
    assigned_officer_id: Optional[str] = None
    assigned_officer_name: Optional[str] = None
    assigned_field_worker_id: Optional[str] = None
    assigned_field_worker_name: Optional[str] = None
    pipeline_timings: Optional[Dict[str, Any]] = None
    reassignment_count: int = 0

    # Repeat stars, confirmation loop & original text
    citizen_user_id: Optional[str] = None
    repeat_count: int = 0
    stars: int = 1
    last_reminder_at: Optional[str] = None
    original_language: Optional[str] = None
    original_complaint_text: Optional[str] = None
    original_text: Optional[str] = None
    detected_language: Optional[str] = None
    awaiting_confirmation_since: Optional[str] = None

    # Repeat detection response hints
    repeat_detected: bool = False
    new_ticket_created: bool = True
    reminder_added: bool = False
    message: Optional[str] = None
    open_info_requests_count: int = 0
    other_reporters_count: int = 0
    latest_citizen_update_at: Optional[str] = None
    latest_citizen_update_summary: Optional[str] = None

    # Spam & Abuse Detection (Phase 3)
    spam_flagged: bool = False
    spam_reason: Optional[str] = None
    spam_rules: Optional[str] = None
    abusive_language_flag: bool = False
    sms_whatsapp_opt_in: bool = True
    status_note: Optional[str] = None
    policy_version: Optional[str] = "V1"
    required_fields: Optional[str] = None
    answers_json: Optional[str] = None
    missing_invalid_fields: Optional[str] = None
    evidence_mode: Optional[str] = None
    escalation_hours: Optional[str] = "24|12"
    local_rule_applied: bool = False
    escalation_level: Optional[str] = "OFFICER"
    escalation_owner_role: Optional[str] = None
    escalation_owner_id: Optional[str] = None
    escalation_owner_name: Optional[str] = None
    level_due_at: Optional[str] = None
    human_intervention_flagged: bool = False

    class Config:
        from_attributes = True


class InfoRequestCreate(BaseModel):
    type: str
    note: Optional[str] = None


class InfoRequestRespond(BaseModel):
    action: str = "ANSWER"  # ANSWER | DECLINE
    location_text: Optional[str] = None
    details_text: Optional[str] = None
    gps_latitude: Optional[float] = None
    gps_longitude: Optional[float] = None
    gps_address: Optional[str] = None
    sms_whatsapp_opt_in: bool = True
    answers_json: Optional[Any] = None
    photo_url: Optional[str] = None


class InfoRequestOut(BaseModel):
    id: int
    grievance_id: str
    requested_by: str
    type: str
    note: Optional[str] = None
    status: str
    created_at: str
    answered_at: Optional[str] = None

    class Config:
        from_attributes = True

class SLARiskOut(BaseModel):
    grievance_id: str
    category_id: Optional[str] = None
    taluka: Optional[str] = None
    department_id: Optional[str] = None
    sla_days: int
    sla_due_date: str
    elapsed_ratio: float
    hours_remaining: float
    base_risk: float
    raw_risk: float
    risk: float
    alert_tier: str
    status_label: str
    is_already_breached: bool
    days_overdue: int
    sample_size: int
    breach_count: int
    fallback_level_used: str
    neutral_prior: float
    suggested_action: str
    similar_case_ids: List[str] = []
    premortem_explanation: Optional[str] = None
    premortem_actor: Optional[str] = None
    label: str = "ESTIMATE"

    class Config:
        from_attributes = True

class PreMortemResponse(BaseModel):
    grievance_id: str
    tier: str
    premortem_explanation: Optional[str] = None
    premortem_actor: Optional[str] = None
    premortem_generated: bool = False
    label: str = "ESTIMATE"
    computed_facts: Optional[dict] = None

    class Config:
        from_attributes = True

class AssignRequest(BaseModel):
    department_id: Optional[str] = None
    assignee: Optional[str] = None
    officer_notes: Optional[str] = None

class StatusUpdateRequest(BaseModel):
    status: str
    actor: str = "HUMAN_OFFICER" # HUMAN_OFFICER or CITIZEN
    resolution_text: Optional[str] = None
    dispute_reason: Optional[str] = None
    citizen_feedback: Optional[str] = None
    supporting_photo_url: Optional[str] = None
    after_fix_photo_url: Optional[str] = None


class SchedulerRunRequest(BaseModel):
    as_of: Optional[str] = None

class ConfirmGroupRequest(BaseModel):
    incident_group_id: Optional[str] = None

class SpamResubmitRequest(BaseModel):
    complaint_text: str
    broad_location_taluka: Optional[str] = None
    broad_location_locality: Optional[str] = None
    category_id: Optional[str] = None

class CitizenEditReportRequest(BaseModel):
    complaint_text: Optional[str] = None
    broad_location_taluka: Optional[str] = None
    broad_location_locality: Optional[str] = None
    photo_url: Optional[str] = None
    gps_latitude: Optional[float] = None
    gps_longitude: Optional[float] = None
    gps_address: Optional[str] = None
    sms_whatsapp_opt_in: bool = True
    answers_json: Optional[Any] = None
    different_spot: bool = False
    idempotency_key: Optional[str] = None


class SimilarOpenPrecheckRequest(BaseModel):
    category_id: Optional[str] = None
    category: Optional[str] = None
    broad_location_taluka: Optional[str] = None
    identity_hiding: bool = False
    sensitive: bool = False

class WorkOrderRequest(BaseModel):
    grievance_id: str
    department_id: str
    category_id: Optional[str] = None
    action_type: str = "DISPATCH_FIELD_INSPECTION"
    taluka: Optional[str] = None
    locality: Optional[str] = None
    priority: str = "MEDIUM"
    payload: Optional[dict] = None

class AuditLogOut(BaseModel):
    log_id: int
    grievance_id: Optional[str] = None
    actor: str
    model: Optional[str] = None
    confidence: Optional[float] = None
    risk_score: Optional[float] = None
    sample_size: Optional[int] = None
    tool_action: Optional[str] = None
    policy_rule: Optional[str] = None
    reasoning: Optional[str] = None
    timestamp: str

    class Config:
        from_attributes = True

class IntakeRequest(BaseModel):
    text: Optional[str] = None
    language: Optional[str] = "en" # en, hi, mr, auto
    audio_base64: Optional[str] = None
    filename: Optional[str] = None
    photo_url: Optional[str] = None
    sensitive: Optional[bool] = None
    identity_hiding: Optional[bool] = None

class IntakeResponse(BaseModel):
    description: str
    original_text: Optional[str] = None
    translation_note: Optional[str] = None
    category_id_suggestion: Optional[str] = None
    category_name_suggestion: Optional[str] = None
    photo_category_hint_id: Optional[str] = None
    photo_category_hint_name: Optional[str] = None
    photo_category_hint_reason: Optional[str] = None
    broad_location_taluka: Optional[str] = None
    broad_location_locality: Optional[str] = None
    district_suggestion: Optional[str] = None
    urgency: str = "MEDIUM"
    missing_details: List[str] = []
    detected_language: str = "en"
    ai_confidence: float = 0.90
    sensitive_flag: bool = False
    identity_hiding_flag: bool = False


# ── Auth & Role Management Schemas ────────────────────────────────────────────

class CitizenSignupRequest(BaseModel):
    name: str
    phone: str
    password: str
    email: Optional[str] = None


class LoginRequest(BaseModel):
    identifier: str
    password: str
    login_type: Optional[str] = None  # UI hint only ('citizen' | 'officer'); backend routes by true role


class CitizenOTPRequest(BaseModel):
    phone: str
    name: Optional[str] = None


class CitizenOTPVerifyRequest(BaseModel):
    phone: str
    otp: str
    name: Optional[str] = None


class AuthUserOut(BaseModel):
    user_id: str
    role: str
    name: str
    username: str
    phone: Optional[str] = None
    email: Optional[str] = None
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    must_change_password: bool = False


class AuthSessionOut(BaseModel):
    token: str
    user: AuthUserOut


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UpdateProfileRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None


class OfficerCreateRequest(BaseModel):
    name: str
    department_id: str
    temporary_password: str
    role: str = "officer"
    department_name: Optional[str] = None
    username: Optional[str] = None
    phone: Optional[str] = None
    force_password_change: bool = False
    role: Optional[str] = "officer"


class DispatchWorkerRequest(BaseModel):
    field_worker_id: Optional[str] = None
    note: Optional[str] = None


class ClusterBulkUpdateRequest(BaseModel):
    status: str = "In Progress"
    resolution_text: Optional[str] = None
    after_fix_photo_url: Optional[str] = None


class SlaExtensionCreateRequest(BaseModel):
    proposed_due_date: str
    reason: str


class SlaExtensionDecisionRequest(BaseModel):
    decision: str  # APPROVED | REJECTED
    note: Optional[str] = None


class PushTokenRequest(BaseModel):
    fcm_token: str


class OfficerUpdateRequest(BaseModel):
    name: Optional[str] = None
    department_id: Optional[str] = None
    phone: Optional[str] = None
    username: Optional[str] = None


class OfficerResetPasswordRequest(BaseModel):
    new_password: str
    force_change: bool = True


class OfficerStatusToggleRequest(BaseModel):
    is_active: bool


class OfficerAccountOut(BaseModel):
    user_id: str
    role: str
    name: str
    username: str
    phone: Optional[str] = None
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    is_active: bool
    must_change_password: bool = False
    created_by: Optional[str] = None
    created_at: str

    class Config:
        from_attributes = True


class VoiceCleanupRequest(BaseModel):
    transcript: str
    language: Optional[str] = "mr"


class VoiceCleanupResponse(BaseModel):
    cleaned_text: str
    raw_transcript: str
    language: str
    used_ai: bool = False
