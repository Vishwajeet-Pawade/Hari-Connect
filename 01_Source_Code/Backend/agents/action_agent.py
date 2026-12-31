import os
import json
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional

import httpx
from sqlalchemy.orm import Session

from database import Base, engine
from models import Category, Department, LiveGrievance, User
from action_models import ActionWebhookLog, ActionNotificationLog
from .audit_logger import AuditLogger
from .tracer import trace_step
from .gemini_config import get_gemini_model, get_gemini_candidate_models
from llm_gateway import get_llm_gateway


class ActionAgent:
    """
    Feature 06 — Real-world Action (Tool Use) / Autonomous Backend Execution:
    - Updates SQLite state directly (status, department_id, resolution_actor / assignee).
    - Resolves designated default_assignee & mock_webhook_id dynamically from CSV-ingested DB.
    - Dispatches webhooks (live EXTERNAL_WEBHOOK_URL if configured in .env, else internal mock).
    - Delivers real-time simulated Email & WhatsApp status updates (multilingual + PII-masked).
    - Uses Gemini function-calling when GEMINI_API_KEY is available, with deterministic
      safety-enforced fallback.
    """

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.model_name = get_gemini_model()
        self.external_webhook_url = os.getenv("EXTERNAL_WEBHOOK_URL", "").strip()
        self.client = get_llm_gateway().get_client()

    _ensured_db_paths = set()

    @staticmethod
    def ensure_tables():
        import database
        db_key = str(getattr(database, "DB_PATH", ""))
        if db_key in ActionAgent._ensured_db_paths:
            return
        Base.metadata.create_all(bind=database.engine)
        ActionAgent._ensured_db_paths.add(db_key)

    def _safe_recipient_contact(self, ticket: LiveGrievance) -> str:
        if ticket.identity_hiding:
            return "[CONFIDENTIAL_MASKED]"
        return ticket.citizen_contact or "Citizen-Portal-Registered"

    def _safe_citizen_name(self, ticket: LiveGrievance) -> str:
        if ticket.identity_hiding:
            return "Citizen (Identity Protected)"
        return ticket.citizen_name or "Citizen"

    def localize_message(
        self,
        text: Optional[str],
        target_language: Optional[str] = "en",
        allow_llm: bool = True,
    ) -> Optional[str]:
        """
        Translates status or resolution text into the citizen's detected language
        ('mr' or 'hi') via LLM Gateway with deterministic phrase fallback and strict
        English/template fallback when circuit is open or allow_llm=False.
        """
        if not text:
            return text
        lang = (target_language or "en").strip().lower()
        if lang not in ("mr", "hi"):
            return text

        # Deterministic translations for standard workflow templates
        lower_t = text.strip().lower()
        known_phrases = {
            "proposed resolved by department duty officer.": {
                "mr": "विभाग अधिकाऱ्याने तक्रार निराकरण प्रस्तावित केले आहे. कृपया समस्येचे निराकरण झाले आहे का याची पुष्टी करा.",
                "hi": "विभाग अधिकारी द्वारा शिकायत का समाधान प्रस्तावित किया गया है। कृपया पुष्टि करें कि समस्या हल हुई है या नहीं।",
            },
            "confirmed fixed by citizen": {
                "mr": "नागरिकाने समस्येचे निराकरण झाल्याची पुष्टी केली आहे.",
                "hi": "नागरिक ने समस्या के समाधान की पुष्टि की है।",
            },
            "please specify the exact street, landmark, or area for this complaint.": {
                "mr": "कृपया या तक्रारीसाठी नेमका रस्ता, जवळची खूण किंवा परिसर नमूद करा.",
                "hi": "कृपया इस शिकायत के लिए सटीक सड़क, पहचान चिन्ह या क्षेत्र बताएं।",
            },
            "please clarify only the general taluka or broad area (no exact home address needed).": {
                "mr": "कृपया फक्त सर्वसाधारण तालुका किंवा परिसर स्पष्ट करा (नेमका घरचा पत्ता आवश्यक नाही).",
                "hi": "कृपया केवल सामान्य तालुका या बड़ा क्षेत्र स्पष्ट करें (सटीक घर का पता आवश्यक नहीं है)।",
            },
            "please tag the gps location of the issue site if possible.": {
                "mr": "शक्य असल्यास कृपया समस्येच्या ठिकाणाचे GPS स्थान टॅग करा.",
                "hi": "यदि संभव हो तो कृपया समस्या स्थल का GPS स्थान टैग करें।",
            },
            "please attach a photo of the physical issue (max 6 mb) to help field inspection.": {
                "mr": "क्षेत्रीय तपासणीसाठी कृपया समस्येचा फोटो (कमाल 6 MB) जोडा.",
                "hi": "क्षेत्रीय निरीक्षण में सहायता के लिए कृपया समस्या की फोटो (अधिकतम 6 MB) संलग्न करें।",
            },
            "please share a brief additional description to help the department act.": {
                "mr": "विभागाला कारवाई करता यावी यासाठी कृपया थोडी अधिक माहिती द्या.",
                "hi": "विभाग को कार्रवाई करने में मदद के लिए कृपया थोड़ा अतिरिक्त विवरण साझा करें।",
            },
        }
        if lower_t in known_phrases:
            return known_phrases[lower_t][lang]

        if allow_llm and self.client:
            lang_name = "Marathi" if lang == "mr" else "Hindi"
            gw_res = get_llm_gateway().generate_text(
                contents=(
                    f"Translate this official district grievance status/resolution notice accurately into {lang_name}. "
                    f"Preserve any grievance IDs, department codes, numbers, and dates verbatim. Return ONLY the translated text.\n\n"
                    f"{text}"
                ),
                purpose="notification_translate",
                primary_model=self.model_name,
                client_override=self.client,
                audit_action="TRANSLATION_LLM_FALLBACK",
            )
            if gw_res.ok and gw_res.text:
                return gw_res.text.strip()

        return text

    def _format_whatsapp_message(
        self,
        ticket: LiveGrievance,
        event_type: str,
        assignee: str,
        language: str = "en",
        allow_llm: bool = True,
    ) -> str:
        name = self._safe_citizen_name(ticket)
        gid = ticket.grievance_id
        status = ticket.status
        due = ticket.sla_due_date or f"within {ticket.sla_days} days"
        eff_lang = (language or getattr(ticket, "detected_language", None) or getattr(ticket, "original_language", None) or "en").strip().lower()
        res_note = self.localize_message(ticket.resolution_text, eff_lang, allow_llm=allow_llm) if ticket.resolution_text else None

        if eff_lang == "mr":
            msg = (
                f"नमस्कार {name}, तुमची तक्रार ({gid}) नोंदवली/अपडेट झाली आहे.\n"
                f"स्थिती: {status} | विभाग: {ticket.department_id}\n"
                f"जबाबदार अधिकारी: {assignee}\n"
                f"अपेक्षित SLA मुदत: {due}"
            )
            if res_note:
                msg += f"\nनिराकरण संदेश: {res_note}"
            return msg
        if eff_lang == "hi":
            msg = (
                f"नमस्ते {name}, आपकी शिकायत ({gid}) अपडेट की गई है।\n"
                f"स्थिति: {status} | विभाग: {ticket.department_id}\n"
                f"अधिकारी: {assignee}\n"
                f"अपेक्षित SLA समय: {due}"
            )
            if res_note:
                msg += f"\nसमाधान संदेश: {res_note}"
            return msg
        msg = (
            f"Hello {name}, update on your grievance {gid} ({event_type}):\n"
            f"Status: {status} | Dept: {ticket.department_id}\n"
            f"Assigned To: {assignee}\n"
            f"Target SLA: {due}"
        )
        if res_note:
            msg += f"\nResolution Note: {res_note}"
        return msg

    def assign_department_and_assignee(
        self,
        db: Session,
        ticket: LiveGrievance,
        category_obj: Optional[Category],
        dept_obj: Optional[Department],
    ) -> Dict[str, Any]:
        """Tool 1: Updates SQLite state and assigns designated department assignee."""
        policy_status = ticket.policy_gate_status or "HUMAN_REVIEW_REQUIRED"
        if getattr(ticket, "local_rule_applied", False) and ticket.department_id:
            dept_id = ticket.department_id
            assignee = f"{dept_obj.department_name} - Duty Officer (Demo)" if dept_obj else f"{dept_id} - Duty Officer (Demo)"
        else:
            dept_id = (
                (category_obj.responsible_department_id if category_obj else None)
                or ticket.department_id
                or "D001"
            )
            assignee = (
                (category_obj.default_assignee if category_obj and category_obj.default_assignee else None)
                or (f"{dept_obj.department_name} - Duty Officer" if dept_obj else "District Duty Officer")
            )

        # Hard safety rule: never auto-close or auto-route sensitive / human-review cases
        if policy_status == "HUMAN_REVIEW_REQUIRED" or ticket.sensitive:
            ticket.department_id = dept_id
            if ticket.status not in ("Resolved", "Closed", "Reopened - Dispute Under Review"):
                ticket.status = "Pending Review"
            ticket.resolution_actor = f"HUMAN_REVIEW_QUEUE ({assignee})"
            ticket.ai_auto_closed = False
            mode = "HELD_FOR_HUMAN_REVIEW"
        elif policy_status == "AUTO_RESOLVED":
            ticket.department_id = dept_id
            ticket.status = "Resolved"
            ticket.resolution_actor = assignee
            ticket.ai_auto_closed = True
            mode = "AUTO_RESOLVED"
        else:
            ticket.department_id = dept_id
            if ticket.status in ("Open", "Pending Review", "In Progress"):
                ticket.status = "Assigned"
            if not ticket.ai_auto_closed:
                ticket.resolution_actor = assignee
            mode = "AUTO_ASSIGNED"

        db.commit()
        db.refresh(ticket)

        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=ticket.grievance_id,
            tool_action="TOOL_ASSIGN_DEPARTMENT",
            policy_rule="DYNAMIC_ASSIGNEE_EXECUTION",
            reasoning=f"Mode={mode}. Assigned dept={dept_id}, assignee='{assignee}', status='{ticket.status}'.",
            confidence=None,
            model="action-agent-v1",
        )
        return {"mode": mode, "department_id": dept_id, "assignee": assignee, "status": ticket.status}

    def dispatch_department_webhook(
        self,
        db: Session,
        ticket: LiveGrievance,
        dept_obj: Optional[Department],
        action_type: str = "WORK_ORDER_DISPATCH",
        assignee: str = "Duty Officer",
    ) -> ActionWebhookLog:
        """Tool 2: Dispatches real HTTP webhook (if EXTERNAL_WEBHOOK_URL set) or internal mock."""
        from policy_engine import ensure_work_order_recorded
        from policy_models import PolicyWorkOrder

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        dept_id = ticket.department_id or "D001"
        wo_row = None
        if action_type == "WORK_ORDER_DISPATCH":
            existing_wo = (
                db.query(PolicyWorkOrder)
                .filter(
                    PolicyWorkOrder.grievance_id == ticket.grievance_id,
                    PolicyWorkOrder.department_id == dept_id,
                    PolicyWorkOrder.action_type == action_type,
                )
                .first()
            )
            if existing_wo:
                if existing_wo.webhook_log_id:
                    existing_log = (
                        db.query(ActionWebhookLog)
                        .filter(ActionWebhookLog.webhook_log_id == existing_wo.webhook_log_id)
                        .first()
                    )
                    if existing_log:
                        return existing_log
                existing_log = (
                    db.query(ActionWebhookLog)
                    .filter(
                        ActionWebhookLog.grievance_id == ticket.grievance_id,
                        ActionWebhookLog.department_id == dept_id,
                        ActionWebhookLog.action_type == action_type,
                    )
                    .order_by(ActionWebhookLog.webhook_log_id.desc())
                    .first()
                )
                if existing_log:
                    return existing_log

            mock_webhook_id = (dept_obj.mock_webhook_id if dept_obj and dept_obj.mock_webhook_id else f"MOCK-WEBHOOK-{dept_id}")
            wo_row, _wo_created = ensure_work_order_recorded(
                db,
                grievance_id=ticket.grievance_id,
                department_id=dept_id,
                action_type=action_type,
                policy_version=getattr(ticket, "policy_version", None) or "V1",
                assignee=assignee,
                now_str=now_str,
            )
            work_order_id = wo_row.work_order_id
        else:
            mock_webhook_id = (dept_obj.mock_webhook_id if dept_obj and dept_obj.mock_webhook_id else f"MOCK-WEBHOOK-{dept_id}")
            work_order_id = f"WO-{uuid.uuid4().hex[:8].upper()}"

        is_protected = bool(ticket.sensitive or ticket.identity_hiding)
        safe_summary = (
            f"Confidential {ticket.category or 'District'} case held for mandatory officer review (location and identity details redacted)."
            if is_protected
            else (ticket.ai_summary or ticket.complaint_text[:200])
        )

        payload = {
            "work_order_id": work_order_id,
            "mock_webhook_id": mock_webhook_id,
            "action_type": action_type,
            "grievance_id": ticket.grievance_id,
            "department_id": dept_id,
            "department_name": dept_obj.department_name if dept_obj else "District Department",
            "assigned_officer": assignee,
            "category_id": ticket.category_id,
            "priority": ticket.priority,
            "taluka": ticket.broad_location_taluka,
            "locality": "[REDACTED_LOCALITY]" if ticket.identity_hiding else ticket.broad_location_locality,
            "summary": safe_summary,
            "policy_gate_status": ticket.policy_gate_status,
            "sla_due_date": ticket.sla_due_date,
            "sla_breach_risk": bool(ticket.sla_breach_risk),
            "incident_group_id": ticket.incident_group_id,
            "possible_duplicate_of": ticket.incident_group_id or ticket.suggested_incident_id,
            "timestamp": now_str,
        }

        target_url = self.external_webhook_url or f"mock://district-workflows/{mock_webhook_id}"

        log_row = ActionWebhookLog(
            grievance_id=ticket.grievance_id,
            department_id=dept_id,
            mock_webhook_id=mock_webhook_id,
            target_url=target_url,
            action_type=action_type,
            payload_json=json.dumps(payload, ensure_ascii=False),
            http_status=0,
            response_body="Queued for background delivery.",
            execution_mode="QUEUED",
            created_at=now_str,
        )
        db.add(log_row)
        db.flush()
        if wo_row is not None:
            wo_row.webhook_log_id = log_row.webhook_log_id
        db.commit()
        db.refresh(log_row)

        from notifications import enqueue_background_job
        enqueue_background_job(
            db,
            job_type="WEBHOOK",
            grievance_id=ticket.grievance_id,
            ref_id=log_row.webhook_log_id,
            payload={"external_webhook_url": self.external_webhook_url or ""},
            commit=False,
        )

        possible_dup = ticket.incident_group_id or ticket.suggested_incident_id
        dup_text = f" (possible duplicate of {possible_dup})" if possible_dup else ""

        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=ticket.grievance_id,
            tool_action="TOOL_DISPATCH_WEBHOOK",
            policy_rule="EXTERNAL_WORKFLOW_TRIGGER",
            reasoning=f"Queued {action_type} webhook to {mock_webhook_id}. WorkOrder={work_order_id}.{dup_text}",
            confidence=None,
            model="action-agent-v1",
        )
        return log_row

    @staticmethod
    def _queue_notification_log(
        db: Session,
        *,
        grievance_id: str,
        channel: str,
        recipient_role: str,
        recipient_address: Optional[str],
        language: str,
        subject: Optional[str],
        message_body: str,
        now_str: str,
    ) -> ActionNotificationLog:
        ch = (channel or "").strip().upper()
        initial_status = "DELIVERED" if ch == "IN_APP" else "PENDING"
        row = ActionNotificationLog(
            grievance_id=grievance_id,
            channel=ch,
            recipient_role=recipient_role,
            recipient_address=recipient_address,
            language=language,
            subject=subject,
            message_body=message_body,
            delivery_status=initial_status,
            created_at=now_str,
        )
        db.add(row)
        db.flush()
        if ch != "IN_APP":
            from notifications import enqueue_background_job
            enqueue_background_job(
                db,
                job_type="NOTIFICATION",
                grievance_id=grievance_id,
                ref_id=row.notification_id,
                commit=False,
            )
        return row

    def send_status_notifications(
        self,
        db: Session,
        ticket: LiveGrievance,
        dept_obj: Optional[Department],
        assignee: str,
        event_type: str = "STATUS_UPDATE",
        language: Optional[str] = None,
        allow_llm: bool = True,
    ) -> List[ActionNotificationLog]:
        """Tool 3: Delivers simulated WhatsApp (citizen) and Email notifications in citizen's detected language with English fallback."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        created: List[ActionNotificationLog] = []
        eff_lang = (
            language
            or getattr(ticket, "detected_language", None)
            or getattr(ticket, "original_language", None)
            or "en"
        ).strip().lower()

        # 1. WhatsApp to Citizen (respects PII hiding, SMS/WhatsApp opt-in, & citizen's language)
        def _is_duplicate_notification(ch: str, role: str, subj: Optional[str], body: str) -> bool:
            if event_type == "SLA_ESCALATION":
                return False
            latest = (
                db.query(ActionNotificationLog)
                .filter(
                    ActionNotificationLog.grievance_id == ticket.grievance_id,
                    ActionNotificationLog.channel == ch.upper(),
                    ActionNotificationLog.recipient_role == role,
                )
                .order_by(ActionNotificationLog.notification_id.desc())
                .first()
            )
            if not latest:
                return False
            return (
                (latest.subject or "").strip() == (subj or "").strip()
                and (latest.message_body or "").strip() == (body or "").strip()
            )

        if getattr(ticket, "sms_whatsapp_opt_in", True):
            wa_body = self._format_whatsapp_message(ticket, event_type, assignee, language=eff_lang, allow_llm=allow_llm)
            wa_subject = (
                f"तक्रार {ticket.grievance_id} स्थिती अद्यतन" if eff_lang == "mr"
                else f"शिकायत {ticket.grievance_id} स्थिति अपडेट" if eff_lang == "hi"
                else f"Grievance {ticket.grievance_id} Update"
            )
            if not _is_duplicate_notification("WHATSAPP", "CITIZEN", wa_subject, wa_body):
                wa_row = self._queue_notification_log(
                    db,
                    grievance_id=ticket.grievance_id,
                    channel="WHATSAPP",
                    recipient_role="CITIZEN",
                    recipient_address=self._safe_recipient_contact(ticket),
                    language=eff_lang,
                    subject=wa_subject,
                    message_body=wa_body,
                    now_str=now_str,
                )
                created.append(wa_row)

        # 2. Email Notification (localized to citizen's detected language with fallback to English)
        is_protected = bool(ticket.sensitive or ticket.identity_hiding)
        dept_email = (dept_obj.contact_email_demo if dept_obj and dept_obj.contact_email_demo else "demo-dept@example.invalid")
        email_subject_en = (
            f"[{ticket.priority}] Confidential Grievance {ticket.grievance_id} — {ticket.category or 'District Issue'}"
            if is_protected
            else f"[{ticket.priority}] Grievance {ticket.grievance_id} — {ticket.category or 'District Issue'} ({ticket.broad_location_taluka})"
        )
        email_summary = (
            f"Confidential {ticket.category or 'District'} grievance held for mandatory human officer review (location and identity details redacted)."
            if is_protected
            else (ticket.ai_summary or ticket.complaint_text)
        )
        dept_name = dept_obj.department_name if dept_obj else ticket.department_id
        loc_display = "[REDACTED_TALUKA]" if is_protected else ticket.broad_location_taluka
        email_body_en = (
            f"Department: {dept_name}\n"
            f"Designated Assignee: {assignee}\n"
            f"Policy Gate Status: {ticket.policy_gate_status}\n"
            f"Status: {ticket.status}\n"
            f"Taluka: {loc_display}\n"
            f"SLA Due Date: {ticket.sla_due_date}\n"
            f"Identity Protected: {bool(ticket.identity_hiding)}\n\n"
            f"Summary:\n{email_summary}"
        )
        if eff_lang == "mr":
            email_subject = f"[{ticket.priority}] तक्रार {ticket.grievance_id} अद्यतन ({ticket.status})"
            localized_note = self.localize_message(ticket.resolution_text or email_summary, "mr", allow_llm=allow_llm)
            email_body = (
                f"नमस्कार {self._safe_citizen_name(ticket)},\n"
                f"तक्रार क्रमांक: {ticket.grievance_id} | स्थिती: {ticket.status}\n"
                f"विभाग: {dept_name} | अधिकारी: {assignee}\n"
                f"अपेक्षित SLA मुदत: {ticket.sla_due_date}\n\n"
                f"संदेश: {localized_note}"
            )
        elif eff_lang == "hi":
            email_subject = f"[{ticket.priority}] शिकायत {ticket.grievance_id} अपडेट ({ticket.status})"
            localized_note = self.localize_message(ticket.resolution_text or email_summary, "hi", allow_llm=allow_llm)
            email_body = (
                f"नमस्ते {self._safe_citizen_name(ticket)},\n"
                f"शिकायत क्रमांक: {ticket.grievance_id} | स्थिति: {ticket.status}\n"
                f"विभाग: {dept_name} | अधिकारी: {assignee}\n"
                f"अपेक्षित SLA समय: {ticket.sla_due_date}\n\n"
                f"संदेश: {localized_note}"
            )
        else:
            email_subject = email_subject_en
            email_body = email_body_en

        email_role = "SUPERVISOR" if event_type == "SLA_ESCALATION" else "DEPARTMENT_OFFICER"
        if not _is_duplicate_notification("EMAIL", email_role, email_subject, email_body):
            email_row = self._queue_notification_log(
                db,
                grievance_id=ticket.grievance_id,
                channel="EMAIL",
                recipient_role=email_role,
                recipient_address=dept_email,
                language=eff_lang,
                subject=email_subject,
                message_body=email_body,
                now_str=now_str,
            )
            created.append(email_row)

        # 3. Optional Citizen Email + Firebase Push (FCM)
        cit_user = None
        if getattr(ticket, "citizen_user_id", None):
            cit_user = db.query(User).filter(User.user_id == ticket.citizen_user_id).first()
        if cit_user and getattr(cit_user, "email", None) and not _is_duplicate_notification("EMAIL", "CITIZEN", wa_subject, wa_body):
            cit_email_row = self._queue_notification_log(
                db,
                grievance_id=ticket.grievance_id,
                channel="EMAIL",
                recipient_role="CITIZEN",
                recipient_address="[CONFIDENTIAL_PROTECTED]" if is_protected else cit_user.email,
                language=eff_lang,
                subject=wa_subject,
                message_body=wa_body,
                now_str=now_str,
            )
            created.append(cit_email_row)
        try:
            from fcm_service import send_fcm_push
            send_fcm_push(
                db,
                grievance_id=ticket.grievance_id,
                fcm_token=getattr(cit_user, "fcm_token", None) if cit_user else None,
                title=wa_subject,
                body=wa_body[:240],
                language=eff_lang,
                data={"status": str(ticket.status or ""), "event_type": event_type},
            )
        except Exception:
            pass

        if created:
            db.commit()
            for row in created:
                db.refresh(row)

            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=ticket.grievance_id,
                tool_action="TOOL_SEND_NOTIFICATIONS",
                policy_rule="MULTICHANNEL_STATUS_UPDATE",
                reasoning=f"Queued WhatsApp ({eff_lang}) and Email ({eff_lang}) to {dept_email} for {event_type}.",
                confidence=None,
                model="action-agent-v1",
            )
        return created

    def send_info_request_notifications(
        self,
        db: Session,
        ticket: LiveGrievance,
        req_type: str,
        note: str,
        dept_obj: Optional[Department] = None,
        language: Optional[str] = None,
    ) -> List[ActionNotificationLog]:
        """Delivers localized WhatsApp & Email mock notifications for a new information request."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        eff_lang = (
            language
            or getattr(ticket, "detected_language", None)
            or getattr(ticket, "original_language", None)
            or "en"
        ).strip().lower()
        localized_note = self.localize_message(note or "", eff_lang) or (note or "")
        safe_name = self._safe_citizen_name(ticket)
        safe_contact = self._safe_recipient_contact(ticket)

        if eff_lang == "mr":
            wa_subject = f"तक्रार {ticket.grievance_id}: अतिरिक्त माहिती विनंती ({req_type})"
            wa_body = f"नमस्कार {safe_name}, तक्रार {ticket.grievance_id} साठी अधिक माहिती हवी आहे ({req_type}): {localized_note}"
        elif eff_lang == "hi":
            wa_subject = f"शिकायत {ticket.grievance_id}: अतिरिक्त जानकारी अनुरोध ({req_type})"
            wa_body = f"नमस्ते {safe_name}, शिकायत {ticket.grievance_id} के लिए अतिरिक्त जानकारी आवश्यक है ({req_type}): {localized_note}"
        else:
            wa_subject = f"Grievance {ticket.grievance_id}: Information Request ({req_type})"
            wa_body = f"Hello {safe_name}, additional information is requested for {ticket.grievance_id} ({req_type}): {localized_note}"

        out_rows = []
        if getattr(ticket, "sms_whatsapp_opt_in", True):
            wa_row = self._queue_notification_log(
                db,
                grievance_id=ticket.grievance_id,
                channel="WHATSAPP",
                recipient_role="CITIZEN",
                recipient_address=safe_contact,
                language=eff_lang,
                subject=wa_subject,
                message_body=wa_body,
                now_str=now_str,
            )
            out_rows.append(wa_row)
        dept_email = dept_obj.contact_email_demo if dept_obj and dept_obj.contact_email_demo else "demo-dept@example.invalid"
        email_row = self._queue_notification_log(
            db,
            grievance_id=ticket.grievance_id,
            channel="EMAIL",
            recipient_role="CITIZEN",
            recipient_address=dept_email if ticket.identity_hiding else (safe_contact or dept_email),
            language=eff_lang,
            subject=wa_subject,
            message_body=wa_body,
            now_str=now_str,
        )
        out_rows.append(email_row)
        db.commit()
        for row in out_rows:
            db.refresh(row)
        return out_rows

    def _select_tools_with_gemini(self, ticket: LiveGrievance, allow_llm: bool = False) -> Dict[str, Any]:
        """Selects action tools deterministically during intake or via LLM Gateway when explicitly requested."""
        if not allow_llm or not self.client:
            return {"used_llm": False, "selected_tools": ["assign", "webhook", "notify"]}

        def plan_backend_actions(
            assign_department: bool,
            dispatch_webhook: bool,
            send_whatsapp_and_email: bool,
            escalate_sla: bool,
            rationale: str,
        ) -> Dict[str, Any]:
            """Select which autonomous backend tools to execute for a district grievance."""
            return {
                "assign_department": assign_department,
                "dispatch_webhook": dispatch_webhook,
                "send_whatsapp_and_email": send_whatsapp_and_email,
                "escalate_sla": escalate_sla,
                "rationale": rationale,
            }

        prompt = (
            f"You are the Autonomous Action Executor for District Grievance AI.\n"
            f"Ticket {ticket.grievance_id}: policy_gate_status={ticket.policy_gate_status}, "
            f"sensitive={ticket.sensitive}, priority={ticket.priority}, "
            f"sla_breach_risk={ticket.sla_breach_risk}.\n"
            f"Call `plan_backend_actions` to choose which tools to run. "
            f"Always send status notifications; dispatch webhook if AUTO_ROUTED or SLA risk; "
            f"never auto-close sensitive cases."
        )
        gw_res = get_llm_gateway().generate_text(
            contents=prompt,
            purpose="action_tool_plan",
            primary_model=self.model_name,
            client_override=self.client,
            config={"tools": [plan_backend_actions]},
            use_cache=False,
            audit_action="ACTION_TOOL_LLM_FALLBACK",
        )
        if gw_res.ok and gw_res.raw_response and getattr(gw_res.raw_response, "function_calls", None):
            args = dict(gw_res.raw_response.function_calls[0].args)
            return {"used_llm": True, "plan": args}

        return {"used_llm": False, "selected_tools": ["assign", "webhook", "notify"]}

    @trace_step(run_type="tool", name="ActionAgent_Execute")
    def execute_for_grievance(
        self,
        db: Session,
        grievance_id: str,
        language: str = "en",
        force_webhook: bool = False,
        allow_llm: bool = False,
    ) -> Dict[str, Any]:
        """Runs the complete Feature 06 tool execution pipeline for a grievance."""
        self.ensure_tables()
        ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
        if not ticket:
            raise ValueError(f"Live grievance {grievance_id} not found")

        cat_obj = db.query(Category).filter(Category.category_id == ticket.category_id).first()
        if getattr(ticket, "local_rule_applied", False) and ticket.department_id:
            dept_id = ticket.department_id
        else:
            dept_id = (cat_obj.responsible_department_id if cat_obj else None) or ticket.department_id
        dept_obj = db.query(Department).filter(Department.department_id == dept_id).first()

        # Policy-enforced tool selection (non-blocking during intake)
        llm_decision = self._select_tools_with_gemini(ticket, allow_llm=allow_llm)

        # 1. Autonomous DB & Assignee update (always obeys Policy Gate)
        assign_res = self.assign_department_and_assignee(db, ticket, cat_obj, dept_obj)

        # 2. Webhook dispatch (for AUTO_ROUTED, SLA escalation, or explicit force_webhook)
        # Task 5: When a complaint gets an escalation dispatch, it must also get its normal department work order.
        webhook_rows: List[ActionWebhookLog] = []
        if (
            force_webhook
            or ticket.policy_gate_status == "AUTO_ROUTED"
            or ticket.sla_breach_risk
        ):
            webhook_rows.append(
                self.dispatch_department_webhook(
                    db, ticket, dept_obj, action_type="WORK_ORDER_DISPATCH", assignee=assign_res["assignee"]
                )
            )
            if ticket.sla_breach_risk:
                webhook_rows.append(
                    self.dispatch_department_webhook(
                        db, ticket, dept_obj, action_type="SLA_ESCALATION_DISPATCH", assignee=assign_res["assignee"]
                    )
                )
        webhook_row = webhook_rows[-1] if webhook_rows else None

        # 3. Simulated WhatsApp & Email Notifications (uses templates when allow_llm=False or circuit open)
        event_type = "SLA_ESCALATION" if ticket.sla_breach_risk else assign_res["mode"]
        notif_rows = self.send_status_notifications(
            db, ticket, dept_obj, assignee=assign_res["assignee"], event_type=event_type, language=language, allow_llm=allow_llm
        )

        return {
            "grievance_id": ticket.grievance_id,
            "llm_tool_calling_used": llm_decision.get("used_llm", False),
            "assignment": assign_res,
            "webhook_dispatched": bool(webhook_row),
            "webhook_log_id": webhook_row.webhook_log_id if webhook_row else None,
            "notifications_sent": len(notif_rows),
            "notification_ids": [n.notification_id for n in notif_rows],
        }

    @trace_step(run_type="tool", name="ActionAgent_EscalateSLA")
    def escalate_sla_breaches(self, db: Session, department_id: Optional[str] = None) -> Dict[str, Any]:
        """Scans open live tickets with sla_breach_risk == True and triggers escalations."""
        from types import SimpleNamespace

        self.ensure_tables()
        q = db.query(LiveGrievance).filter(
            LiveGrievance.sla_breach_risk == True,
            LiveGrievance.status.notin_(["Resolved", "Closed"]),
        )
        if department_id:
            q = q.filter(LiveGrievance.department_id == department_id)
        at_risk = q.all()

        # Snapshot ticket/dept/category fields before loop commits expire ORM instances,
        # preventing per-ticket N+1 SELECT and lazy-refresh queries.
        dept_ids = {t.department_id for t in at_risk if t.department_id}
        cat_ids = {t.category_id for t in at_risk if t.category_id}

        dept_map: Dict[str, Any] = {}
        if dept_ids:
            for d in db.query(Department).filter(Department.department_id.in_(dept_ids)).all():
                dept_map[d.department_id] = SimpleNamespace(
                    department_id=d.department_id,
                    department_name=d.department_name,
                    mock_webhook_id=d.mock_webhook_id,
                    contact_email_demo=d.contact_email_demo,
                )

        cat_map: Dict[str, Any] = {}
        if cat_ids:
            for c in db.query(Category).filter(Category.category_id.in_(cat_ids)).all():
                cat_map[c.category_id] = SimpleNamespace(
                    category_id=c.category_id,
                    default_assignee=c.default_assignee,
                )

        ticket_snapshots = [
            SimpleNamespace(
                grievance_id=t.grievance_id,
                department_id=t.department_id,
                category_id=t.category_id,
                category=t.category,
                priority=t.priority,
                broad_location_taluka=t.broad_location_taluka,
                broad_location_locality=t.broad_location_locality,
                ai_summary=t.ai_summary,
                complaint_text=t.complaint_text,
                policy_gate_status=t.policy_gate_status,
                sla_days=t.sla_days,
                sla_due_date=t.sla_due_date,
                sla_breach_risk=t.sla_breach_risk,
                incident_group_id=t.incident_group_id,
                suggested_incident_id=t.suggested_incident_id,
                sensitive=t.sensitive,
                identity_hiding=t.identity_hiding,
                citizen_contact=t.citizen_contact,
                citizen_name=t.citizen_name,
                status=t.status,
                resolution_text=t.resolution_text,
                detected_language=getattr(t, "detected_language", None),
                original_language=getattr(t, "original_language", None),
            )
            for t in at_risk
        ]

        escalated_ids: List[str] = []
        for ticket in ticket_snapshots:
            dept_obj = dept_map.get(ticket.department_id)
            cat_obj = cat_map.get(ticket.category_id)
            assignee = (cat_obj.default_assignee if cat_obj and cat_obj.default_assignee else "Department Supervisor")
            self.dispatch_department_webhook(
                db, ticket, dept_obj, action_type="SLA_ESCALATION_DISPATCH", assignee=assignee
            )
            self.send_status_notifications(
                db,
                ticket,
                dept_obj,
                assignee=assignee,
                event_type="SLA_ESCALATION",
                language=getattr(ticket, "detected_language", None) or getattr(ticket, "original_language", None) or "en",
                allow_llm=False,
            )
            escalated_ids.append(ticket.grievance_id)

        return {"escalated_count": len(escalated_ids), "escalated_grievance_ids": escalated_ids}

    _NO_OFFICER_CITIZEN_MESSAGES = {
        "en": (
            "Your complaint is registered. No officer is currently assigned to this department. "
            "It has been forwarded to the supervisor and will be assigned as soon as possible."
        ),
        "mr": (
            "तुमची तक्रार नोंदवली गेली आहे. सध्या या विभागासाठी कोणताही अधिकारी नियुक्त नाही. "
            "ती पर्यवेक्षकाकडे पाठवण्यात आली असून शक्य तितक्या लवकर अधिकारी नियुक्त केला जाईल."
        ),
        "hi": (
            "आपकी शिकायत दर्ज कर ली गई है। वर्तमान में इस विभाग में कोई अधिकारी नियुक्त नहीं है। "
            "इसे पर्यवेक्षक को भेज दिया गया है और जल्द से जल्द अधिकारी नियुक्त किया जाएगा।"
        ),
    }

    @staticmethod
    def _parse_dt_str(dt_str: Optional[str]) -> Optional[datetime]:
        if not dt_str:
            return None
        cleaned = str(dt_str).split(".")[0].strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(cleaned, fmt)
            except ValueError:
                pass
        return None

    def _collect_supervisor_targets(self, db: Session) -> List[Dict[str, str]]:
        """Collect all active supervisor/admin users plus configured supervisor emails."""
        targets: List[Dict[str, str]] = []
        seen_inapp = set()
        seen_email = set()

        sup_users = (
            db.query(User)
            .filter(User.role.in_(["supervisor", "admin"]), User.is_active == True)  # noqa: E712
            .all()
        )
        for u in sup_users:
            inapp_id = (u.username or u.user_id or "").strip()
            email_addr = (
                u.username if "@" in (u.username or "") else f"{inapp_id}@supervisor.local"
            )
            if inapp_id and inapp_id not in seen_inapp:
                seen_inapp.add(inapp_id)
                targets.append({"inapp": inapp_id, "email": email_addr, "label": u.name or inapp_id})
                seen_email.add(email_addr.lower())

        env_emails: List[str] = []
        for env_k in ("SUPERVISOR_EMAIL", "SUPERVISOR_EMAILS", "ADMIN_EMAIL"):
            raw = (os.getenv(env_k) or "").strip()
            if raw and not raw.startswith("your_"):
                env_emails.extend([p.strip() for p in raw.split(",") if p.strip()])

        if not targets:
            admin_uname = (os.getenv("ADMIN_USERNAME") or "admin").strip() or "admin"
            default_email = env_emails[0] if env_emails else f"{admin_uname}@supervisor.local"
            targets.append({"inapp": admin_uname, "email": default_email, "label": "District Supervisor"})
            seen_inapp.add(admin_uname)
            seen_email.add(default_email.lower())
            env_emails = env_emails[1:]

        for extra_em in env_emails:
            if extra_em.lower() not in seen_email:
                seen_email.add(extra_em.lower())
                targets.append({"inapp": "", "email": extra_em, "label": extra_em})

        return targets

    def _emit_supervisor_no_officer_alerts(
        self,
        db: Session,
        ticket: LiveGrievance,
        dept_obj: Optional[Department],
        *,
        is_realert: bool,
        now_str: str,
    ) -> int:
        self.ensure_tables()
        is_protected = bool(ticket.sensitive or ticket.identity_hiding)
        dept_id = ticket.department_id or "D001"
        dept_name = dept_obj.department_name if dept_obj else f"Department {dept_id}"
        loc_display = "[REDACTED_TALUKA]" if is_protected else (ticket.broad_location_taluka or "Unknown")
        prefix = "[REMINDER 6H - NO ACTIVE OFFICER]" if is_realert else "[NO ACTIVE OFFICER]"
        subject = f"{prefix} Dept {dept_id} — Grievance {ticket.grievance_id}"
        body = (
            f"Department {dept_id} ({dept_name}) currently has no active officer assigned.\n"
            f"Ticket: {ticket.grievance_id} | Priority: {ticket.priority} | Taluka: {loc_display}\n"
            f"Status Note: {ticket.status_note or 'Forwarded to supervisor for assignment.'}"
        )

        targets = self._collect_supervisor_targets(db)
        created_count = 0
        for t in targets:
            if t.get("inapp"):
                self._queue_notification_log(
                    db,
                    grievance_id=ticket.grievance_id,
                    channel="IN_APP",
                    recipient_role="SUPERVISOR",
                    recipient_address=t["inapp"],
                    language="en",
                    subject=subject,
                    message_body=body,
                    now_str=now_str,
                )
                created_count += 1
            if t.get("email"):
                self._queue_notification_log(
                    db,
                    grievance_id=ticket.grievance_id,
                    channel="EMAIL",
                    recipient_role="SUPERVISOR",
                    recipient_address=t["email"],
                    language="en",
                    subject=subject,
                    message_body=body,
                    now_str=now_str,
                )
                created_count += 1

        db.commit()
        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=ticket.grievance_id,
            tool_action="NO_OFFICER_SUPERVISOR_REALERT" if is_realert else "NO_OFFICER_SUPERVISOR_ALERT",
            policy_rule="UNSTAFFED_DEPARTMENT_6H_ESCALATION" if is_realert else "UNSTAFFED_DEPARTMENT_ESCALATION",
            reasoning=(
                f"Alerted {len(targets)} supervisor target(s) (in-app + email) because department {dept_id} "
                f"has no active officer. Status note set."
            ),
            confidence=None,
            model="action-agent-v1",
        )
        return created_count

    def handle_no_active_officer_on_creation(
        self,
        db: Session,
        ticket: LiveGrievance,
        dept_obj: Optional[Department],
        language: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Checks whether ticket's department has any active officer. If none exist:
        (a) alerts every active supervisor in-app + email and logs to AuditLog;
        (b) sets a status_note on the ticket;
        (c) sends the citizen an automatic message in their language (mr/hi/en).
        """
        self.ensure_tables()
        dept_id = ticket.department_id or "D001"
        active_cnt = (
            db.query(User)
            .filter(User.role == "officer", User.department_id == dept_id, User.is_active == True)  # noqa: E712
            .count()
        )
        if active_cnt > 0:
            return {"no_officer": False, "active_officers": active_cnt}

        now_dt = now or datetime.now()
        now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

        ticket.status_note = (
            f"No officer is currently assigned to department {dept_id}. "
            f"Forwarded to supervisor and will be assigned as soon as possible."
        )
        ticket.last_no_officer_alert_at = now_str
        db.commit()
        db.refresh(ticket)

        sup_alerts = self._emit_supervisor_no_officer_alerts(
            db, ticket, dept_obj, is_realert=False, now_str=now_str
        )

        eff_lang = (
            language
            or getattr(ticket, "detected_language", None)
            or getattr(ticket, "original_language", None)
            or "en"
        ).strip().lower()
        if eff_lang not in ("en", "mr", "hi"):
            eff_lang = "en"

        citizen_msg = self._NO_OFFICER_CITIZEN_MESSAGES[eff_lang]
        citizen_subject = (
            f"तक्रार {ticket.grievance_id}: पर्यवेक्षकाकडे पाठवली"
            if eff_lang == "mr"
            else f"शिकायत {ticket.grievance_id}: पर्यवेक्षक को भेजी गई"
            if eff_lang == "hi"
            else f"Grievance {ticket.grievance_id}: Forwarded to Supervisor"
        )
        safe_contact = self._safe_recipient_contact(ticket)

        self._queue_notification_log(
            db,
            grievance_id=ticket.grievance_id,
            channel="IN_APP",
            recipient_role="CITIZEN",
            recipient_address=safe_contact,
            language=eff_lang,
            subject=citizen_subject,
            message_body=citizen_msg,
            now_str=now_str,
        )
        if getattr(ticket, "sms_whatsapp_opt_in", True):
            self._queue_notification_log(
                db,
                grievance_id=ticket.grievance_id,
                channel="WHATSAPP",
                recipient_role="CITIZEN",
                recipient_address=safe_contact,
                language=eff_lang,
                subject=citizen_subject,
                message_body=citizen_msg,
                now_str=now_str,
            )
        db.commit()

        return {
            "no_officer": True,
            "department_id": dept_id,
            "supervisor_alerts_created": sup_alerts,
            "citizen_language": eff_lang,
        }

    def realert_unassigned_department_tickets(
        self,
        db: Session,
        now: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Re-alerts supervisors every 6 hours for open tickets whose department still
        has no active officer (and no manually assigned officer).
        """
        self.ensure_tables()
        now_dt = now or datetime.now()
        now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

        active_depts = {
            row[0]
            for row in db.query(User.department_id)
            .filter(User.role == "officer", User.is_active == True, User.department_id.isnot(None))  # noqa: E712
            .all()
        }

        open_tickets = (
            db.query(LiveGrievance)
            .filter(LiveGrievance.status.notin_(["Resolved", "Closed", "AUTO_RESOLVED", "Flagged - Spam Review"]))
            .all()
        )
        depts_by_id = {d.department_id: d for d in db.query(Department).all()}

        realerted_ids: List[str] = []
        cleared_notes = 0
        for ticket in open_tickets:
            has_active_officer = (ticket.department_id in active_depts) or str(
                getattr(ticket, "resolution_actor", "") or ""
            ).startswith("OFFICER_ASSIGNED:")
            if has_active_officer:
                if ticket.status_note and "No officer is currently assigned" in ticket.status_note:
                    ticket.status_note = None
                    cleared_notes += 1
                continue

            if not ticket.last_no_officer_alert_at and not (
                ticket.status_note and "No officer is currently assigned" in ticket.status_note
            ):
                continue

            last_dt = self._parse_dt_str(ticket.last_no_officer_alert_at) or self._parse_dt_str(ticket.submission_date)
            if last_dt is not None and (now_dt - last_dt).total_seconds() < 6 * 3600:
                continue

            if not ticket.status_note:
                ticket.status_note = (
                    f"No officer is currently assigned to department {ticket.department_id}. "
                    f"Forwarded to supervisor and will be assigned as soon as possible."
                )
            ticket.last_no_officer_alert_at = now_str
            db.commit()

            self._emit_supervisor_no_officer_alerts(
                db,
                ticket,
                depts_by_id.get(ticket.department_id),
                is_realert=True,
                now_str=now_str,
            )
            realerted_ids.append(ticket.grievance_id)

        if cleared_notes:
            db.commit()

        return {"realerted_count": len(realerted_ids), "realerted_grievance_ids": realerted_ids}
