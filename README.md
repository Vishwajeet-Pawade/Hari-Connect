# Team Hari-Connect — SamadhanAI (Nanded District AI Civic Grievance Portal)

> **Submitted by Team Hari-Connect** for **HackFusion 4.0** — Complete Source Code, Documentation, All 7 Extensions (**E1–E7**), Test Cases & Sample Data.

## Live Demo Links
* **Web App (AWS Amplify):** `https://hackfusion.amplify.app` *(update here if using a new Amplify URL)*
* **Backend API (CloudFront HTTPS):** `https://d201o0ezhy35c2.cloudfront.net`
* **SMS Gateway Endpoint:** `POST https://d201o0ezhy35c2.cloudfront.net/api/webhooks/inbound-sms`

---

## 1. Project Overview
**SamadhanAI** (by **Team Hari-Connect**) is a multilingual, policy-governed, multi-agent civic grievance redressal platform for **Nanded District** (Maharashtra). It accepts complaints in **Marathi (`mr`), Hindi (`hi`), and English (`en`)** via Web Form, Voice/Chat Assistant, **Live AI Camera/Video Hazard Scanner**, **WhatsApp**, and **Offline Zero-Signal SMS**, routes them across departments with strict RBAC and SLA tracking, and closes the trust loop with citizen confirmation and verified photo proof.

## 2. Technology Stack
* **Backend:** Python 3.12, FastAPI, SQLAlchemy (SQLite local / PostgreSQL prod), Alembic, ChromaDB, `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, Gemini Embeddings, `google-genai` (`gemini-3.5-flash-lite` / `gemini-3.5-flash` via centralized `llm_gateway.py` with RPM limiter, fallback chain, and circuit breaker), ReportLab PDF receipts.
* **Frontend:** React 18, Vite, Tailwind CSS, UX4G Government Design System.
* **Deployment:** AWS Amplify + AWS EC2 (`samadhan-backend`) behind CloudFront HTTPS.

## 3. Six Prime Features
1. **Multilingual Voice & Chat Intake** (`intake_agent.py`, `chatbot_agent.py`, `CitizenChatbot.jsx`) — Marathi, Hindi & English text/voice normalization.
2. **Policy Gate, Sensitivity Guard & PII Masking** (`access.py`, `policy_engine.py`, `storage.py`) — Masks name/contact/GPS/photo on sensitive/bribery/anonymous cases and strips EXIF/GPS metadata.
3. **384-dim Multilingual RAG Duplicate & Cluster Detection** (`rag_duplicate_agent.py`) — Clusters similar complaints across languages with bulk officer updates and individual citizen alerts.
4. **Priority Scoring & SLA Pre-Mortem Risk Engine** (`priority_scorer.py`, `sla_predictor.py`) — Dynamic priority, empirical SLA risk scoring, Pre-Mortem checks, and Admin-approved SLA deadline extensions.
5. **Strict Role-Based Hierarchy** (`OfficerApp2.jsx`, `access.py`) — Citizen → Field Worker → Department Officer → Dept Supervisor → District All-Dept Supervisor → Admin → Developer.
6. **Autonomous Action Agent & External Integrations** (`action_agent.py`, `actions_router.py`, `whatsapp_router.py`, `sms_webhook_routes.py`) — Live **n8n webhooks**, **WhatsApp**, **Email**, **Offline SMS**, and **Firebase Push Notifications**.

## 4. Key Innovations
* **Glass-Box 6-Stage AI Pipeline Visualizer** (`AiPipelineVisualizer.jsx`) with **real `time.perf_counter()` measured backend timings** (`spam_guard_ms`, `injection_guard_ms`, `policy_pii_ms`, `rag_cluster_ms`, `sla_premortem_ms`, `webhook_alerts_ms`, `total_ms`).
* **Live AI Camera & Video Hazard Scanner** (`AiCameraScannerModal.jsx`, `vision_routes.py`) — Pixel-aligned AR bounding boxes, contextual severity (`0–100`), safety alerts, mobile/laptop camera + video/photo upload, and token-exhaustion guards.
* **Offline Zero-Signal SMS Fallback (`SMD1|`)** (`sms_webhook_routes.py`, `offlineQueue.js`) — Works without mobile data via Android MacroDroid gateway (verified end-to-end `200 OK`) with cross-channel `idempotency_key` deduplication.
* **Majority-Vote Unmask Quorum** (`unmask_quorum.py`, `UnmaskQuorumCard.jsx`) — Controlled identity reveal on bribery/harassment cases requiring supervisor+ majority vote and mandatory legal reason.

## 5. All 7 Extensions Implemented (E1–E7)
| Ext | Name | Key Files | Highlights & Verification |
| :--- | :--- | :--- | :--- |
| **E1** | Live Policy Versioning (`V1`→`V2`→`V3`→`V4` + `invalid_V3`) | `policy_engine.py`, `policy_router.py`, `data/policy/` | Runtime activation, all-or-nothing rollback on 4 `invalid_V3` files, open-case re-evaluation, closed-case immutability, `evidence_mode=before_after`, read-only impact preview (`test_e1_policy_versioning.py`). |
| **E2** | Prompt Injection Defense | `injection_guard.py`, `main.py` | Detects & audits prompt injection attempts at intake without blocking genuine citizens. |
| **E3** | Inter-Dept Sequential Chain of Custody | `linked_tasks.py`, `linked_tasks_router.py`, `InterDeptCustodyCard.jsx` | Safety-first ordering (`Power/Safety → Water/Drain → Debris/Health → Roads/Lights`), same `grievance_id` across depts, RBAC read-only tracking, auto-handoff on `PATCH /status`, A→B→A loop guard (`test_e3_linked_tasks.py`). |
| **E4** | Photo Evidence Verification | `photo_evidence.py`, `photo_evidence_router.py`, `storage.py` | Original-first SHA-256 + perceptual `dhash` reused-photo check, EXIF GPS/time extraction before stripping, `MATCHED`/`SUSPICIOUS`/`UNCERTAIN` verdicts (`test_e4_photo_evidence.py`, `test_image_storage_hashing.py`). |
| **E5** | Offline Draft & Idempotency Queue | `offlineQueue.js`, `silence_service.py` | Persistent drafts, offline retry queue, JSON-body `idempotency_key` (Amplify CORS-safe), and Offline SMS `SMD1|` packet fallback. |
| **E6** | Recurring Hotspots | `hotspots_router.py` | Geographic/category clustering of repeat complaints into district hotspots. |
| **E7** | Preserved-Deadline Escalation Ladder | `escalation_engine.py`, `escalation_router.py` | Escalates missed SLAs (Officer → Supervisor → Senior) while preserving original deadlines and strict role visibility (`test_officer_visibility_all_sources.py`). |

## 6. Can Evaluators Run Directly From This Repository?
**Yes.** `01_Source_Code/Backend/` includes its own `data/` (all 24 CSVs including `V2`, `V3`, `V4`, `invalid_V3`) and `alembic/`, and `Backend/main.py` automatically detects both `frontend/dist` and `Frontend/dist` (Windows & Linux safe).

```bash
# Terminal 1 — Backend
cd 01_Source_Code/Backend
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # Optional: add GEMINI_API_KEY
python seed_explore.py            # Optional: seed all demo scenarios (incl. E3 & Offline SMS)
uvicorn main:app --host 0.0.0.0 --port 8001

# Terminal 2 — Frontend (optional if serving prebuilt dist/ on port 8001)
cd 01_Source_Code/Frontend
npm install
npm run build   # Production bundle (served by FastAPI at http://localhost:8001)
# OR: npm run dev
```

## 7. External Credentials / Optional Integrations
Core logic, RAG, policy engine, E1–E7, and deterministic fallbacks run locally **with zero paid credentials**. Optional external integrations require `.env` keys (see `06_Setup_Instructions/Environment_Configuration.md`):
* **`GEMINI_API_KEY`** — Live Gemini LLM intake, chatbot, embeddings & AI Camera Vision.
* **`N8N_WEBHOOK_URL`** — Live n8n external work-order intake webhook.
* **`SMS_GATEWAY_NUMBER` / `SMS_WEBHOOK_SECRET`** — Offline SMS `sms:` prefill & MacroDroid/Twilio webhook protection.
* **WhatsApp / Twilio & Firebase Push** — External outbound messaging credentials.

## 8. Repository Structure
* `01_Source_Code/{Frontend, Backend, Database, Other_Files}`
* `02_Documentation/{README.md, Project_Overview.pdf, ...}`
* `03_Demo/{DEMO_SCENARIOS.md, Screenshots/}`
* `04_Test_Cases/{Test_Cases.md, pytest_suite/, Sample_Test_Data/}`
* `05_Presentation/`
* `06_Setup_Instructions/{Installation_Guide.md, Requirements.txt, Environment_Configuration.md, env.example}`
