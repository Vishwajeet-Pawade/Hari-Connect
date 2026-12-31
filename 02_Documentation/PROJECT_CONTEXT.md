# PROJECT_CONTEXT.md — HackFusion 4.0 Grievance AI

## 1. Goal & Rules
Build a standalone District Grievance Portal (React + FastAPI + SQLite + ChromaDB + Gemini 2.5 Flash + LangSmith/Langfuse).
- **No Hardcoding:** Judges will swap the 3 CSVs in `/data`. Load all categories, departments, talukas, and SLAs dynamically from DB.
- **Hard Safety Rules:**
  1. Never auto-close if `sensitive == True`, `auto_resolution_allowed == False`, or `confidence < 0.85` -> force `HUMAN_REVIEW_REQUIRED`.
  2. Never auto-reject or decide legal liability.
  3. Never delete/silently merge duplicates -> keep every `grievance_id`, suggest `incident_group_id` for human confirmation.
  4. Mask PII/exact address if `identity_hiding == True`.
  5. Trace all agent steps publicly in LangSmith or Langfuse.

## 2. Database Schema (`/data` CSVs -> SQLite)
- `categories` (`grievance_category_master.csv`): `category_id` (PK), `category`, `subcategory`, `responsible_department_id` (FK), `default_assignee`, `sla_days`, `sensitive`, `identity_hiding`, `default_priority`, `auto_resolution_allowed`
- `departments` (`department_directory.csv`): `department_id` (PK), `department_name`, `service_scope`, `jurisdiction_type`, `jurisdiction_mapping`, `contact_email_demo`, `contact_channel`, `mock_webhook_id`
- `grievance_history` (`mock_grievance_history.csv`): `grievance_id` (PK), `complaint_text`, `category_id`, `category`, `subcategory`, `department_id`, `broad_location_taluka`, `broad_location_locality`, `submission_date`, `resolution_date`, `status`, `resolution_text`, `citizen_feedback`, `priority`, `sla_days`, `sensitive`, `identity_hiding`, `resolution_actor`, `ai_auto_closed`
- `live_grievances`: Same as `grievance_history` + `citizen_name`, `citizen_contact`, `ai_summary`, `sentiment`, `ai_confidence`, `policy_gate_status`, `policy_gate_reason`, `retrieved_case_ids`, `incident_group_id`, `suggested_incident_id`, `sla_due_date`, `sla_breach_risk`, `dispute_count`, `dispute_reason`
- `audit_logs`: `log_id` (PK), `grievance_id`, `actor` (`"AI_SYSTEM"` | `"HUMAN_OFFICER"` | `"CITIZEN"`), `model`, `confidence`, `tool_action`, `policy_rule`, `reasoning`, `timestamp`

## 3. Agent Pipeline
1. **Intake (Gemini 2.5 Flash):** Marathi/Hindi/English voice/text -> structured JSON (`description`, `category_id`, `broad_location_taluka`, `broad_location_locality`, `urgency`, `missing_details`) -> Citizen confirms before `POST`.
2. **RAG (ChromaDB):** Retrieve top-3 similar cases from `grievance_history` as evidence only.
3. **Policy Gate:** Check `categories` flags + confidence -> set `AUTO_ROUTED` / `AUTO_RESOLVED` / `HUMAN_REVIEW_REQUIRED`.
4. **Duplicate Check:** Match open tickets in same taluka within 48h (similarity > 0.82) -> set `suggested_incident_id`.
5. **SLA Monitor:** Flag `sla_breach_risk = True` if elapsed time >= 75% of `sla_days`.
6. **Action Tool:** Trigger mock webhook `/api/work-orders` + log `AI_SYSTEM` in `audit_logs`.

## 4. REST API & UI
- **Endpoints:** `GET /api/categories`, `GET /api/departments`, `GET /api/grievances/history`, `GET /api/grievances`, `POST /api/grievances`, `PATCH /api/grievances/{id}/assign`, `PATCH /api/grievances/{id}/status` (reopens on citizen dispute), `POST /api/work-orders`, `GET /api/audit-logs`.
- **UI:** 1) **Citizen Portal** (Multilingual chat/voice, draft confirm card, ticket tracker + Dispute button). 2) **Officer Dashboard** (AI summary, confidence, policy reason, PII masking, duplicate confirm button, SLA alerts, audit logs).
- **Demo Must Show:** 1 routine auto-routed case, 1 sensitive case held for human review, 1 duplicate group + SLA escalation alert.
