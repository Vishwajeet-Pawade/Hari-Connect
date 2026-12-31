# SamadhanAI — Complete Beginner-Friendly Project Guide

Welcome! This guide explains everything inside **SamadhanAI**, step by step, in plain everyday English. Whenever a technical word appears for the first time, it is explained right away. Every explanation points to the exact file and function in our code so you can defend every single detail in front of judges.

---

# PART 1: BIG PICTURE AND TECH STACK

## 1. What the App Does (in 5 Simple Lines) & Who Uses It

**What SamadhanAI does:**
1. Citizens speak or type their civic or campus complaint in **Marathi, Hindi, or English**, and our AI drafts a clean form for them to review and confirm before sending.
2. Behind the scenes, safety rules check whether the complaint is **sensitive** (like harassment, threats, or bribery); sensitive cases are never closed by AI and personal details are hidden.
3. The system searches **800 past complaints** for helpful precedents and checks if other citizens already reported the **same problem nearby within 72 hours**, grouping duplicates without deleting anyone's ticket.
4. A risk engine warns officers **before deadlines (SLAs) are missed**, explains why delays happen, and lets officers trigger department work orders and status updates.
5. After an officer marks an issue fixed, the citizen can **confirm** it or click **Dispute ("Not fixed")** to automatically reopen the case, while every AI and human step is written to a permanent **audit log**.

**Who uses it (4 user roles verified in `backend/auth.py` and `frontend/src/App.jsx`):**

- **Citizen** (`frontend/src/components/CitizenPortal.jsx`, `CitizenChatbot.jsx`): Any student or resident who creates an account (`POST /api/auth/signup`), files a grievance by chat, voice, or form, checks live status and QR/PDF receipts, upvotes local community issues (`CommunityFeed.jsx`), and confirms or disputes resolved fixes.
- **Officer** (`frontend/src/components/OfficerDashboard.jsx`): A department duty officer (for example, `D001` Roads or `D002` Water Supply). Officers can only see tickets belonging to their own department (`main.py::get_live_grievances`), inspect AI evidence (`EvidenceCard.jsx`), confirm duplicate groups, reassign departments, trigger mock webhooks/notifications (`ActionCenter.jsx`), or mark tickets as `Proposed Resolved`.
- **Admin** (`frontend/src/components/AdminDashboard.jsx`): A district or campus supervisor who sees all departments' live and historical tickets, creates/edits/disables officer accounts, resets officer passwords (`main.py` `/api/admin/officers/*`), and reviews department leaderboards and weekly PDF reports.
- **Developer** (`frontend/src/components/DeveloperConsole.jsx`): A technical operator who checks database counts, ChromaDB vector counts, and system health (`GET /api/dev/system`), views audit logs with **protected citizen details automatically masked** (`auth.py::mask_ticket_for_developer`), and uses demo testing buttons like expiring an SLA or resetting live demo tables (`POST /api/dev/reset-db`).

---

## 2. Complete Technology Stack Table

Below is every package and external/configured tool listed in `backend/requirements.txt`, `frontend/package.json`, `mcp-server/package.json`, and `backend/.env` / `backend/.env.example`.

> **Quick word guide for the "Type" column:**  
> - **Library:** Pre-written helper code we import into our program (like buying a toolbox instead of forging your own hammer).  
> - **Framework:** A bigger skeleton that controls how our app is structured (like the frame of a house).  
> - **Software installed on computer:** A runtime or compiler installed on Windows/Linux to run code.  
> - **Database:** Organized storage on disk where records stay saved even if you restart the laptop.  
> - **AI model:** A trained brain that reads text/audio and predicts meaning or numbers.  
> - **Online service:** A website/server on the internet we talk to using an API key.

### A. Backend Python Packages (`backend/requirements.txt`) & Backend `.env` Tools

| Name | Type | How Installed / Set Up | Which File(s) Use It | What It Does in Our App | What Breaks Without It |
|---|---|---|---|---|---|
| **Python 3** | Software installed on computer | Installed on machine (`python` 3.13 observed) | Entire `backend/` folder | Runs all server code, AI agents, database logic, and tests. | Nothing in the backend can run. |
| **fastapi** | Framework (Python) | `pip install -r requirements.txt` | `main.py`, `auth.py`, `actions_router.py`, `chatbot_routes.py`, `mcp_routes.py`, `performance_router.py`, `timeline_routes.py` | Creates all web URLs (called **API endpoints** — doors that let the frontend talk to the backend) and validates requests. | The backend server cannot start or answer browser requests. |
| **uvicorn[standard]** | Software / Web Server library | `pip install -r requirements.txt` | `backend/main.py` (`uvicorn.run`), `start.bat` | Acts as the "waiter" that listens on port `8000` and passes incoming web requests to FastAPI. | You cannot launch or visit the backend over HTTP (`http://localhost:8000`). |
| **sqlalchemy** | Library (ORM — translates Python objects into database tables) | `pip install -r requirements.txt` | `database.py`, `models.py`, `action_models.py`, `main.py`, `auth.py`, `ingestion.py`, all routers & agents | Lets Python read and write SQLite tables (`LiveGrievance`, `User`, `AuditLog`, etc.) safely using Python classes instead of raw SQL text everywhere. | Backend cannot talk to SQLite tables cleanly; startup & all ticket routes fail. |
| **SQLite (`sqlite3`)** | Database (single file on disk) | Built into Python standard library; path set via `DB_PATH` in `.env` | `database.py` (`sqlalchemy`), `main.py` (`ensure_schema_migrations`), creates `backend/grievance.db` | Stores all users, login sessions, categories, departments, 800 history rows, live tickets, timelines, and audit logs inside one file. | No complaints, users, sessions, or logs can be saved or read. |
| **pydantic** | Library (data shape checker) | `pip install -r requirements.txt` | `schemas.py`, `auth.py`, `actions_router.py`, `chatbot_routes.py`, `mcp_routes.py`, `timeline_routes.py`, `agents/chatbot_agent.py`, `agents/incident_extractor.py` | Double-checks that incoming JSON from the browser or Gemini AI has the right fields and types (for example, text is string, confidence is number). | API input validation and structured JSON schemas fail to load. |
| **python-multipart** | Library (form/file upload parser) | `pip install -r requirements.txt` | Listed in `backend/requirements.txt`; currently **no route** uses `UploadFile`/`Form` (audio/photos are sent inside JSON instead) | Supports standard HTML file upload forms in FastAPI if added later. | Nothing breaks today because current uploads use JSON text (`base64`), though FastAPI expects it if form endpoints are added later. |
| **python-dotenv** | Library | `pip install -r requirements.txt` | `database.py`, `seed_demo.py`, `agents/tracer.py`, `agents/sla_predictor.py` (`load_dotenv`) | Reads secret keys and settings (like `GEMINI_API_KEY`, `DB_PATH`, passwords) out of `backend/.env` so secrets are not typed into source code. | `backend/.env` settings would be ignored unless manually set in Windows terminal; Gemini key and admin login hashes would be missing. |
| **httpx** | Library (HTTP web client) | `pip install -r requirements.txt` | `backend/agents/action_agent.py` (`httpx.post`) | Sends outgoing web requests from Python when `EXTERNAL_WEBHOOK_URL` is configured to notify an external department server. | Real external HTTP webhooks fail to send (`simulated mock` fallback still works). |
| **google-genai** | Library + Online AI Service client | `pip install` + `GEMINI_API_KEY` in `backend/.env` | `agents/intake_agent.py`, `agents/chatbot_agent.py`, `agents/action_agent.py`, `agents/sla_predictor.py`, `agents/multilingual_embedder.py` | Talks over the internet to Google's Gemini AI (`GEMINI_MODEL`) to understand messy Marathi/Hindi/English audio/text, run chatbot replies, explain SLA alerts, translate updates, and call tool plans. | App switches automatically to built-in offline keyword rules and template replies (slightly simpler answers, zero external AI smarts). |
| **chromadb** | Vector Database (local folder on disk) | `pip install -r requirements.txt`; folder set by `CHROMA_PATH` in `.env` | `backend/agents/rag_duplicate_agent.py` (`PersistentClient`) | Stores mathematical meaning-fingerprints (**vectors**) of all 800 past grievances in `backend/chroma_db` and finds the 3 closest matches in milliseconds. | Fast semantic precedent search falls back to empty results unless SQLite history/text checks are used directly (`RAGDuplicateAgent` checks `self.collection`). |
| **fastembed** | Library + Local AI Embedding Model | `pip install`; downloads `paraphrase-multilingual-MiniLM-L12-v2` (~220 MB) to `backend/models_cache` once | `backend/agents/rag_duplicate_agent.py` (`RealEmbeddingFunction`) | Runs a local neural network on your CPU (no internet needed once cached) that turns Marathi, Hindi, and English text into 384-number meaning lists. | `RAGDuplicateAgent` automatically falls back to `FastOfflineEmbeddingFunction` (128-dim character-hashing), which triggers `"WEAK"` search confidence (`FALLBACK` mode). |
| **numpy** | Library (fast math & arrays) | `pip install -r requirements.txt` | `agents/rag_duplicate_agent.py`, `agents/multilingual_embedder.py`, `agents/sla_predictor.py` | Calculates math metrics quickly: vector cosine similarity, L2 length normalization, medians, and percentiles (`p50`, `p75`, `p90`) for SLA tiers. | Vector similarity math, evidence scoring, and SLA percentile/backtest calculations crash on import. |
| **reportlab** | Library (PDF & barcode drawer) | `pip install -r requirements.txt` | `backend/receipt_generator.py`, `backend/report_generator.py` | Draws citizen **QR-code receipt PDFs** (`/receipt/pdf`), QR SVGs, and **weekly officer summary PDFs** (`/api/reports/weekly`). | Downloading PDF receipts, QR codes, and weekly PDF reports breaks (`500` error). |
| **langsmith** | Library + Online Tracing Service | `pip install` + `LANGCHAIN_API_KEY` & `LANGCHAIN_TRACING_V2=true` in `.env` | `backend/agents/tracer.py` (`LangSmithTracer`) | Sends step-by-step execution traces (how long each agent step took, redacted of citizen PII) to LangSmith's online dashboard for debugging. | Disabled cleanly when `LANGCHAIN_TRACING_V2=false` or key is absent; app continues normally without cloud trace viewing. |
| **Langfuse env keys** (`LANGFUSE_*`) | Unused online service keys in `.env` | Listed in `backend/.env` (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`) | **Not imported or called anywhere** in `backend/` Python files (`UNVERIFIED` / unused leftover config) | Currently does nothing in code (README mentions LangSmith/Langfuse conceptually, but only LangSmith is implemented in `tracer.py`). | Removing these 3 keys from `.env` breaks nothing. |
| **pytest** | Library (automated test runner) | `pip install -r requirements.txt` | `backend/pytest.ini`, `backend/tests/conftest.py`, and all 8 `test_*.py` files | Runs automated tests against an isolated temporary database to verify safety gates, SLA math, RBAC, and API routes. | Automated test verification (`python -m pytest`) cannot run (does not affect running the app for users). |

### B. Frontend Packages (`frontend/package.json`) & Browser APIs

| Name | Type | How Installed / Set Up | Which File(s) Use It | What It Does in Our App | What Breaks Without It |
|---|---|---|---|---|---|
| **Node.js / npm** | Software installed on computer | Installed on machine | Runs `frontend/` and `mcp-server/` build/dev scripts | Executes JavaScript build tools locally to compile React and TypeScript into browser/server code. | You cannot rebuild the frontend UI or compile/run the MCP server. |
| **react** & **react-dom** | Library / UI Framework | `npm install` in `frontend/` | `frontend/src/main.jsx`, `App.jsx`, and all 19 `.jsx` files in `frontend/src/components/` | Builds the interactive web pages (tabs, buttons, forms, chatbot, dashboards) without reloading the whole browser page. | No user interface renders at all (blank screen). |
| **vite** & **@vitejs/plugin-react** | Build tool / Dev server | `npm install` (devDependency) | `frontend/vite.config.js`, `frontend/package.json` (`dev`, `build`) | Runs the fast local development server on port `5173` (forwarding `/api` calls to `127.0.0.1:8000`) and packs React files into `frontend/dist/`. | You cannot start `npm run dev` or update `frontend/dist/` served by FastAPI. |
| **tailwindcss**, **postcss**, **autoprefixer** | CSS styling framework & processors | `npm install` (devDependency) | `frontend/tailwind.config.js`, `postcss.config.js`, `src/index.css`, all `.jsx` components | Lets components use utility style classes like `bg-slate-900`, `rounded-xl`, `text-xs` for clean layouts, cards, and colors. | The website works functionally but loses all colors, spacing, cards, and layout styling (looks like plain 1990s text). |
| **leaflet** | Mapping library | `npm install` in `frontend/` | `frontend/src/components/HotspotMap.jsx`, `LocationDetailsModal.jsx` | Renders interactive district maps with red/yellow/green complaint pins, clustering popups, and area hotspots (skipping sensitive cases). | Interactive GIS hotspot map and modal location maps fail to render. |
| **lucide-react** | Icon library | `npm install` in `frontend/` | Used across all UI components (`Navbar.jsx`, `CitizenPortal.jsx`, `OfficerDashboard.jsx`, etc.) | Provides crisp vector icons (shield, mic, alert triangle, trophy, map pin, webhook zap). | Components using Lucide icon tags fail to build/render. |
| **Browser Web Speech API** (`SpeechRecognition` / `webkitSpeechRecognition`) & `speechSynthesis` | Built-in Browser API (requires Chrome/Edge + Google speech servers) | Nothing to install; built into Chromium browsers | `frontend/src/components/CitizenChatbot.jsx` (`:84`), `CitizenPortal.jsx` (`:82, :157`) | Turns live microphone speech into typed text (`mr-IN`, `hi-IN`, `en-IN`) and can read replies aloud. | The mic button shows *"Speech recognition is not supported in this browser"* on Firefox/Safari; typing and uploading audio via backend API still work. |

### C. TypeScript MCP Server (`mcp-server/package.json`)

| Name | Type | How Installed / Set Up | Which File(s) Use It | What It Does in Our App | What Breaks Without It |
|---|---|---|---|---|---|
| **@modelcontextprotocol/sdk** | Library (Protocol SDK) | `npm install` in `mcp-server/` | `mcp-server/src/index.ts` | Implements a standard **Model Context Protocol (MCP)** tool server over terminal input/output (`StdioServerTransport`) exposing **8 tools** (`search_similar_cases`, `check_duplicate_cluster`, `get_cluster_report`, `get_cluster_members`, `get_complaint_timeline`, `get_complaint_tracking_details`, `validate_complaint_details`, `register_confirmed_complaint`). | External AI assistants (like Claude Desktop or MCP hosts) cannot connect to SamadhanAI as a standard tool plugin. (The main web app still works without it!) |
| **axios** | Library (HTTP client for Node.js) | `npm install` in `mcp-server/` | `mcp-server/src/index.ts` | Sends HTTP GET/POST calls from the MCP server to FastAPI (`http://localhost:8000/api/mcp/...`) with the optional `MCP_SERVICE_TOKEN` header. | MCP tools cannot fetch or submit data to the FastAPI backend. |
| **typescript**, **ts-node**, **@types/node** | Compiler & type checker | `npm install` in `mcp-server/` | `mcp-server/tsconfig.json`, `mcp-server/src/index.ts` | Checks TypeScript code types for bugs and compiles `src/index.ts` into JavaScript (`dist/index.js`). | You cannot compile or run `mcp-server` via `npm run build` / `npm run dev`. |

---

## 3. Concepts & Techniques (Not Installable Tools)

These are **ideas and engineering patterns** — you cannot `pip install RAG` or `npm install RBAC`. Here is what each means in everyday words and where our code builds it:

1. **LLM (Large Language Model):**  
   - *Everyday meaning:* A super-well-read AI assistant trained on huge amounts of text that can understand messy regional sentences, summarize them, or answer questions in structured JSON.  
   - *In our code:* Implemented via Google's Gemini API (`google-genai` client) inside `backend/agents/intake_agent.py`, `chatbot_agent.py`, `sla_predictor.py` (`generate_premortem_explanation`), and `action_agent.py` (`_select_tools_with_gemini`, `localize_message`).

2. **Embeddings:**  
   - *Everyday meaning:* Turning a sentence into a secret GPS coordinate made of **384 numbers** (or 128/512 numbers in offline fallback) where sentences with similar meanings live close together — even across Marathi, Hindi, and English!  
   - *In our code:* `RealEmbeddingFunction` (`fastembed` ONNX `paraphrase-multilingual-MiniLM-L12-v2`, `384` numbers) and `FastOfflineEmbeddingFunction` (`128` numbers) in `backend/agents/rag_duplicate_agent.py`, plus `MultilingualEmbedder._fallback_embed` (`512` numbers) and `embed()` (`models/gemini-embedding-001`) in `backend/agents/multilingual_embedder.py`.

3. **Vector Search:**  
   - *Everyday meaning:* Instead of matching exact spelling ("खड्डा" vs "pothole"), vector search compares those coordinate numbers to find complaints that *mean* the same thing in milliseconds.  
   - *In our code:* `RAGDuplicateAgent._init_chroma` and `retrieve_similar_cases` using **ChromaDB** (`backend/agents/rag_duplicate_agent.py`), and `MultilingualEmbedder.compute_similarity` using dot-product cosine math (`backend/agents/multilingual_embedder.py`).

4. **RAG (Retrieval-Augmented Generation / Precedent Memory):**  
   - *Everyday meaning:* Like an open-book exam instead of guessing from memory! Before judging a new complaint, the system first pulls the **top 3 similar solved complaints** from history to show past resolution times, success/failure feedback, and whether categories match. In our app, RAG **supports** decisions and blocks false confidence — it never auto-closes cases alone.  
   - *In our code:* `RAGDuplicateAgent.retrieve_similar_cases` and `compute_evidence` (`backend/agents/rag_duplicate_agent.py`), called from `main.py::create_grievance_internal` and `get_grievance_evidence`.

5. **SLA (Service Level Agreement):**  
   - *Everyday meaning:* A promise of how many days a department gets to solve a complaint (e.g., `1` day for exposed electrical wire hazard, `5` days for potholes). Missing it is an **SLA breach**.  
   - *In our code:* Configured per category in `data/grievance_category_master.csv` (`sla_days`), calculated and risk-scored (`GREEN` / `YELLOW` / `ORANGE` / `RED` / `OVERDUE`) in `backend/agents/sla_predictor.py` (`calculate_sla`, `evaluate_and_escalate_live_tickets`).

6. **Webhook:**  
   - *Everyday meaning:* An automatic phone call/message from one computer to another saying *"Hey, a new road repair order just arrived — here is the JSON data!"*  
   - *In our code:* `ActionAgent.dispatch_department_webhook` (`backend/agents/action_agent.py`) posts JSON to `EXTERNAL_WEBHOOK_URL` if set (real HTTP) or saves a `SIMULATED_MOCK` entry in `ActionWebhookLog`; and `main.py::dispatch_work_order` (`/api/work-orders`) logs mock work orders into `audit_logs`.

7. **MCP (Model Context Protocol):**  
   - *Everyday meaning:* A universal USB-like plug standard created so AI assistants (like Claude or Gemini hosts) can safely use external app tools (`search`, `validate`, `register`) without getting raw access to your whole database.  
   - *In our code:* `mcp-server/src/index.ts` defines 8 standard MCP tools that call `backend/mcp_routes.py` (`/api/mcp/*`).

8. **RBAC (Role-Based Access Control):**  
   - *Everyday meaning:* Security badges in an office building: a Citizen badge only opens *their own* complaints, an Officer badge only opens *their department's* complaints, and an Admin badge manages officer accounts.  
   - *In our code:* `AuthPrincipal`, `get_current_user`, `require_roles`, and `require_roles_or_mcp_service` in `backend/auth.py`, enforced across routes in `main.py`, `actions_router.py`, `timeline_routes.py`, and parts of `mcp_routes.py`.

9. **Tracing:**  
   - *Everyday meaning:* A flight black-box recorder showing every stop a request made (`intake -> RAG -> sensitivity guard -> policy gate -> SLA`), how long each took, and what went in/out.  
   - *In our code:* `LangSmithTracer` and `@trace_step` in `backend/agents/tracer.py` (wraps `langsmith.trace` when enabled and redacts PII first).

10. **PII Masking (Personally Identifiable Information Masking):**  
    - *Everyday meaning:* Blacking out sensitive personal facts (like phone numbers `9811223344`, emails, Aadhaar numbers, names, and exact home streets) with labels like `[ANONYMOUS_CITIZEN]` and `[REDACTED_PHONE]` before third parties, logs, or maps see them.  
    - *In our code:* `PolicyGateAgent.mask_pii` (`backend/agents/policy_gate_agent.py`), `tracer.py::_redact_value`, `auth.py::mask_ticket_for_developer`, `ActionAgent._safe_recipient_contact` / `_safe_citizen_name`, and `main.py:1153-1157` (wiping GPS & photo to `None` on protected cases).

---

## 4. Deep Dive: LangSmith, ChromaDB, FastEmbed, Gemini & MCP

### 1. Google Gemini API (`google-genai`)
- **What it is:** Cloud AI models built by Google that read Marathi, Hindi, English, and even audio clips (`intake_agent.py`), return structured JSON drafts, write human-friendly SLA pre-mortem warnings, and translate notifications.
- **Where it runs:** **On the internet** (Google's cloud servers).
- **Cost:** Has a **Free Tier** (strict rate limits — e.g., we observed `15` requests/minute limit triggering `429 RESOURCE_EXHAUSTED` during rapid bursts on `gemini-3.5-flash-lite`) and paid pay-as-you-go tiers for higher pilot traffic.
- **When offline / quota-exhausted:** Every caller has a Python fallback! `IntakeAgent` falls back to `_heuristic_intake` (keyword + `extract_structured_incident`), `ChatbotAgent` uses deterministic keyword category matching and template replies (`_default_reply`), `ActionAgent` uses hardcoded MR/HI phrase dictionaries or English text and skips LLM tool picking (`["assign", "webhook", "notify"]`), `SLAPredictor` uses a strict 2-sentence `Template Fallback` pre-mortem, and `MultilingualEmbedder` falls back to 512-dim offline TF-IDF.

### 2. FastEmbed (`paraphrase-multilingual-MiniLM-L12-v2`)
- **What it is:** A lightweight AI embedding runner (built on ONNX Runtime) that converts sentences across 50+ languages (including Marathi, Hindi, English) into 384-number vectors.
- **Where it runs:** **100% locally on your machine's CPU**! It only needs internet once to download (~220 MB) into `backend/models_cache`, after which it runs offline forever.
- **Cost:** **Free & open-source** (Apache-2.0 / Open Weights).
- **When offline / missing:** If cached in `backend/models_cache`, it still runs 100% normally (`REAL` mode)! Only if loading `TextEmbedding` fails completely (e.g., not downloaded & offline), `RAGDuplicateAgent` drops to `FastOfflineEmbeddingFunction` (`128`-dim word/character hashing) and marks evidence confidence as at most `"WEAK"`.

### 3. ChromaDB (`chromadb`)
- **What it is:** A local vector search database saved directly inside `backend/chroma_db` that indexes our 800 historical complaints (`mock_grievance_history.csv`) so searching similar cases takes milliseconds (`~28 ms` measured locally).
- **Where it runs:** **100% locally on your machine** (`chromadb.PersistentClient` in `backend/agents/rag_duplicate_agent.py`).
- **Cost:** **Free & open-source** (Apache-2.0).
- **When offline:** Keeps working **100% offline** since both `chroma_db` and `models_cache` sit on your laptop's disk! (Only if `chromadb` Python package isn't installed does `retrieve_similar_cases` return `[]`, leading to `"NO_PRECEDENT"` -> `HUMAN_REVIEW_REQUIRED` safety hold.)

### 4. LangSmith (`langsmith`)
- **What it is:** A debugging and monitoring dashboard (built by LangChain) where AI engineers view nested timelines ("traces") of every agent decision.
- **Where it runs:** **On the internet** (`https://api.smith.langchain.com`), ONLY when `LANGCHAIN_TRACING_V2=true` and a valid `LANGCHAIN_API_KEY` are set in `backend/.env` (`tracer.py::is_tracing_enabled`).
- **Cost:** Has a **Free developer tier** (limited monthly traces) and paid team tiers.
- **When offline / disabled:** `backend/agents/tracer.py` catches connection errors and treats tracing as a harmless no-op (we saw `LangSmithConnectionError` printed cleanly in logs with zero impact on citizen submissions or API responses). And if a ticket is sensitive, PII fields (`_SENSITIVE_STRIP_KEYS`) are stripped/redacted *before* anything leaves the machine.

### 5. MCP (`@modelcontextprotocol/sdk` + `mcp-server/src/index.ts` + `backend/mcp_routes.py`)
- **What it is:** A separate TypeScript bridge program (`mcp-server`) exposing **8 structured tools** over standard input/output so external AI agents (such as an IDE assistant or AI host) can query similar cases, check duplicates, inspect clusters, validate drafts, track timelines, and submit confirmed complaints by calling FastAPI (`/api/mcp/*`).
- **Where it runs:** **Locally on your machine** (Node.js process talking via HTTP to local FastAPI on port `8000`).
- **Cost:** **Free & open-source**.
- **When offline / if backend is down:** Tool calls return a clean error message from `axios` to the AI client; meanwhile, if you never start `mcp-server` at all, the main web portal (React + FastAPI) still works 100% on its own!

---

*(End of Part 1 — Say **"continue"** when you are ready for Part 2: Code Structure.)*


---

# PART 2: CODE STRUCTURE

## 5. Folder Tree & One-Line Guide to Every Folder and Key File

```text
hackfusion/
├── README.md                              # Setup steps, safety rules, demo accounts, and verification instructions
├── PROJECT_CONTEXT.md                     # Early project design notes and architecture overview
├── PROJECT_GUIDE.md                       # This beginner-friendly guide
├── start.bat                              # Windows one-click launch script for the backend + frontend server
├── SamadhanAI_HackFusion4_Redesigned.pptx # Official HackFusion 4 presentation deck (plus PDF previews)
├── data/                                  # Dynamic CSV spreadsheets loaded on startup (no hardcoding!)
│   ├── grievance_category_master.csv      # 30 categories with SLAs, dept mapping, sensitive & privacy flags
│   ├── department_directory.csv           # 20 district departments, scopes, mock emails & mock webhook IDs
│   └── mock_grievance_history.csv         # 800 synthetic historical grievances used for RAG & SLA baselines
├── backend/                               # Python FastAPI server, AI agents, database & test suite
│   ├── .env                               # Private laptop secrets & runtime settings (NEVER commit to GitHub)
│   ├── .env.example                       # Safe template showing all configurable environment variables
│   ├── requirements.txt                   # List of Python libraries installed via pip
│   ├── pytest.ini                         # Pytest test discovery settings
│   ├── grievance.db                       # SQLite database file storing all users, tickets, logs & sessions
│   ├── chroma_db/                         # Local ChromaDB vector storage folder indexing the 800 history rows
│   ├── models_cache/                      # Local cache folder for the ~220 MB MiniLM-L12 FastEmbed model
│   ├── main.py                            # Main FastAPI app: startup lifespan, scheduler & core REST API routes
│   ├── database.py                        # Creates SQLAlchemy SQLite connection engine and SessionLocal
│   ├── models.py                          # Defines 11 core SQLite tables (tickets, users, audit logs, chats...)
│   ├── action_models.py                   # Defines 2 Feature-06 SQLite tables (webhook logs & notifications)
│   ├── schemas.py                         # Pydantic request/response data shapes for core API endpoints
│   ├── auth.py                            # Passwords (PBKDF2), SHA-256 tokens, lockouts, RBAC & masking helpers
│   ├── ingestion.py                       # Reads the 3 CSV files from data/ into SQLite tables on startup
│   ├── seed_demo.py                       # Creates repeatable demo citizen and officer accounts safely
│   ├── actions_router.py                  # REST endpoints (/api/actions/*) for Feature 06 execution & logs
│   ├── chatbot_routes.py                  # REST endpoints (/api/chatbot/*) for citizen chat & confirm submit
│   ├── mcp_routes.py                      # REST bridge endpoints (/api/mcp/*) called by the MCP server
│   ├── performance_router.py              # REST endpoints (/api/performance/*) for department metrics/ranks
│   ├── timeline_routes.py                 # REST endpoints (/api/complaints|grievances/*/timeline & receipt)
│   ├── receipt_generator.py               # Builds QR code SVGs and downloadable A4 PDF citizen receipts
│   ├── report_generator.py                # Builds downloadable weekly summary PDF reports for officers
│   ├── backtest_results.json              # Saved output JSON from SLAPredictor 496-case time-split backtest
│   ├── verify_backend.py                  # Standalone script running 68 backend checks on an isolated temp DB
│   ├── verify_all_features.py             # Standalone verification script for extra feature checks
│   ├── verify_feature6.py                 # Standalone verification script for ActionAgent Feature 06
│   ├── verify_10_premortems.py            # Utility script checking sample Pre-Mortem explanations
│   ├── agents/                            # Individual Python AI & rule-engine modules
│   │   ├── __init__.py                    # Exports main agent classes cleanly
│   │   ├── gemini_config.py               # Reads GEMINI_MODEL / GEMINI_FALLBACK_MODEL candidates
│   │   ├── intake_agent.py                # Understands MR/HI/EN voice/text and cleans speech transcripts
│   │   ├── chatbot_agent.py               # Multi-turn citizen chat assistant checking missing fields
│   │   ├── policy_gate_agent.py           # Enforces category flags, >=0.85 threshold & PII masking
│   │   ├── rag_duplicate_agent.py         # ChromaDB top-3 RAG evidence retrieval + duplicate helper
│   │   ├── incident_matcher.py            # 9-stage cross-lingual duplicate clustering pipeline
│   │   ├── incident_extractor.py          # Helper parsing category/taluka/landmark/attributes offline
│   │   ├── multilingual_embedder.py       # Semantic similarity via Gemini or 512d offline TF-IDF
│   │   ├── sensitivity_guard.py           # 4-signal safety net catching harassment, threats & bribery
│   │   ├── priority_scorer.py             # Explainable 0..100 score (severity + urgency + impact)
│   │   ├── sla_predictor.py               # Empirical SLA delay predictor, scheduler, Pre-Mortem & backtest
│   │   ├── action_agent.py                # Dept assignment, webhooks & simulated WhatsApp/Email alerts
│   │   ├── audit_logger.py                # Writes every action into SQLite audit_logs table
│   │   └── tracer.py                      # Optional LangSmith tracing with strict PII scrubbing
│   └── tests/                             # Automated pytest test suite (60 tests across 8 files)
│       ├── conftest.py                    # Redirects DB_PATH to a temp DB so real grievance.db is untouched
│       ├── test_api_flows_and_auth.py     # End-to-end API, login lockout, dispute & masking tests (12)
│       ├── test_database_isolation.py     # Proves tests never modify production backend/grievance.db (3)
│       ├── test_incident_matching_evaluation.py # 44-pair duplicate matching precision/recall test (1)
│       ├── test_multilingual_trace_guard.py # Original text preservation, PII trace scrub & guard tests (9)
│       ├── test_phase1_sla.py             # Resolved-only stats & hierarchical fallback SLA tests (4)
│       ├── test_phase2_scheduler.py       # Scheduler tier dedupe & webhook retry tests (5)
│       ├── test_phase3_backtest.py        # 75/25 chronological SLA backtest & baseline comparison tests (6)
│       └── test_phase4_premortem.py       # Pre-Mortem explanation wording, numbers & privacy tests (20)
├── frontend/                              # React + Tailwind + Vite web user interface
│   ├── package.json                       # JavaScript library dependencies and build scripts
│   ├── vite.config.js                     # Configures port 5173 & /api proxy to backend port 8000
│   ├── tailwind.config.js                 # Custom Tailwind CSS configuration
│   ├── postcss.config.js                  # CSS build pipeline setup for Tailwind
│   ├── index.html                         # Root HTML page housing <div id="root">
│   ├── dist/                              # Built production HTML/CSS/JS bundle served directly by FastAPI
│   └── src/
│       ├── main.jsx                       # Mounts React App into index.html
│       ├── App.jsx                        # Handles auth session loading, error boundary & role routing
│       ├── api.js                         # Central fetch wrapper talking to all FastAPI endpoints
│       ├── index.css                      # Imports Tailwind styles
│       ├── utils/
│       │   ├── locationResolver.js        # Nanded taluka landmarks & GPS-to-landmark helper
│       │   └── voiceInsert.js             # Inserts browser voice text safely at cursor position
│       └── components/                    # 19 UI screens, dashboards, maps & modals (detailed in Part 4)
└── mcp-server/                            # Standalone TypeScript MCP server wrapping 8 RAG/ticket tools
    ├── package.json                       # Node/TypeScript dependencies (@modelcontextprotocol/sdk, axios)
    ├── tsconfig.json                      # TypeScript compiler configuration
    └── src/index.ts                       # Defines the 8 MCP tools and forwards calls to backend /api/mcp/*
```

---

## 6. Every Agent Explained (Purpose, Inputs, Outputs, Callers & Offline Behavior)

> **What is an "Agent" in SamadhanAI?** Think of each agent as a specialist worker in an office. One greets the citizen, one checks the rulebook, one searches old files, and one warns about deadlines.

1. **`IntakeAgent` (`backend/agents/intake_agent.py`)**
   - **Purpose:** Turns messy citizen speech transcripts, typed messages, or uploaded audio (in Marathi, Hindi, or English) into a clean, structured complaint draft without inventing facts. Also cleans browser speech-to-text errors via `cleanup_voice_transcript`.
   - **Input:** `text`, `audio_base64`, `language_hint` (`mr`/`hi`/`en`/`auto`), and SQLAlchemy `db` session.
   - **Output:** Dictionary with `detected_language`, `original_text`, `description` (English translation for officers), `category_id_suggestion`, `broad_location_taluka`, `broad_location_locality`, `urgency`, `sensitive_flag`, `identity_hiding_flag`, `ai_confidence`, and `missing_details`.
   - **Called from:** `backend/main.py::analyze_intake` (`POST /api/intake`), `main.py::cleanup_voice_transcript` (`POST /api/voice/cleanup`), and `main.py::create_grievance_internal` (`POST /api/grievances`).
   - **When Gemini is offline:** `process_intake` calls `_heuristic_intake(text, categories)` which detects Devanagari MR vs HI vs EN markers, calls `IncidentExtractor`, scores keyword overlap against DB categories, and assigns `ai_confidence` (`0.94` routine keyword match or `0.55` vague fallback); audio without text raises a clean `ValueError` ("no canned text"); `cleanup_voice_transcript` returns the raw transcript (`used_llm=False`).

2. **`ChatbotAgent` (`backend/agents/chatbot_agent.py`)**
   - **Purpose:** Guides citizens through a multi-turn conversation in their chosen language, asks **only** for missing fields (like landmark/location), checks early for duplicates (unless sensitive), and prepares the structured `review_card` for citizen confirmation.
   - **Input:** `session_id`, `user_message`, `language`, `db`, `citizen_profile`.
   - **Output:** Dictionary with `reply_text`, `extracted_state`, `missing_fields`, `ready_for_confirmation`, `review_card`, `potential_duplicate`, and `quick_replies`.
   - **Called from:** `backend/chatbot_routes.py::chat_message` (`POST /api/chatbot/message`).
   - **When Gemini is offline:** Uses `_heuristic_fallback` (matches talukas/localities via regex, calls `extract_structured_incident`, checks bribery keywords, builds a localized `_default_reply`, and produces quick-reply buttons). *(Note: if the `categories` DB table is completely empty, line 210 raises `IndexError`.)*

3. **`PolicyGateAgent` (`backend/agents/policy_gate_agent.py`)**
   - **Purpose:** Enforces the district safety rulebook using dynamic database categories (`Category` table) — never hardcodes category rules — and performs regex PII redaction (`mask_pii`).
   - **Input:** `category_id`, `ai_confidence`, `complaint_text`, `citizen_name`, `citizen_contact`, `db`, `evidence`, `guard_triggered`, `guard_signals`, `force_identity_hiding`, `locality`.
   - **Output:** Dictionary containing `policy_gate_status` (`"HUMAN_REVIEW_REQUIRED"` or `"AUTO_ROUTED"`), `policy_gate_reason`, `sensitive`, `identity_hiding`, `auto_resolution_allowed`, `sla_days`, `department_id`, and masked `masked_text` / `masked_name` / `masked_contact`.
   - **Called from:** `backend/main.py::create_grievance_internal` and `get_audit_logs` (for developer log redaction).
   - **When Gemini is offline:** 100% pure Python & SQLite! Zero dependency on Gemini — behaves identically offline.

4. **`RAGDuplicateAgent` (`backend/agents/rag_duplicate_agent.py`)**
   - **Purpose:** Indexes the 800 historical complaints into local ChromaDB on startup, retrieves the top-3 similar past cases as evidence (`retrieve_similar_cases`), computes a composite `STRONG` / `WEAK` / `NO_PRECEDENT` verdict (`compute_evidence`), and runs live duplicate detection (`match_grievance`) + cluster scans (`scan_all_duplicates`).
   - **Input:** Complaint `text`, `n_results`, `taluka`, `db`.
   - **Output:** Ranked list of precedent dicts (`grievance_id`, `similarity`, `days_to_resolve`, `citizen_feedback`, `failed`, `sensitive`), an `evidence` score dict (`0..1`), or duplicate match result.
   - **Called from:** `main.py` (`lifespan`, `create_grievance_internal`, `get_grievance_evidence`), `chatbot_agent.py`, and `mcp_routes.py`.
   - **When Gemini is offline:** Zero dependency on Gemini! Uses local ChromaDB + local FastEmbed (`paraphrase-multilingual-MiniLM-L12-v2`, 384d). If FastEmbed also cannot load offline, falls back to `FastOfflineEmbeddingFunction` (128d hashing) and caps evidence verdict at `"WEAK"`.

5. **`IncidentMatchingPipeline` & `IncidentExtractor` (`backend/agents/incident_matcher.py`, `incident_extractor.py`)**
   - **Purpose:** Prevents false merges! `IncidentExtractor` extracts structured fields (`category_id`, `problem_subtype`, `taluka`, `locality`, `landmark`, `road`, `incident_attributes`); `IncidentMatchingPipeline` runs 9 validation checks against open non-sensitive grievances and decides whether to group under an `INC-*` ID without deleting any ticket.
   - **Input:** `new_complaint`, `taluka`, `db`, optional `category_id`, `normalized_text`.
   - **Output:** Dictionary with `decision` (`"MATCH"` / `"REVIEW"` / `"NEW"`), `decision_type`, `incident_group_id` or `suggested_incident_id`, `confidence`, `matched_grievance_id`, and `evidence` breakdown.
   - **Called from:** `RAGDuplicateAgent.match_grievance` (`backend/agents/rag_duplicate_agent.py`) and `ChatbotAgent.process_turn` / `IntakeAgent`.
   - **When Gemini is offline:** `IncidentExtractor` & `IncidentMatchingPipeline` are 100% Python rules + `MultilingualEmbedder`. In default `INCIDENT_EMBEDDER=hybrid` mode, `MultilingualEmbedder.compute_similarity` uses deterministic 512d TF-IDF + char trigrams (no API calls); in `neural` mode it uses local FastEmbed ONNX. *(Note: `MultilingualEmbedder.embed()` does attempt `models/gemini-embedding-001` first if a key is set, falling back to `_fallback_embed`.)*

6. **`SensitivityGuard` (`backend/agents/sensitivity_guard.py`)**
   - **Purpose:** Acts as an independent "safety net" catching high-harm complaints (child abuse, harassment, domestic violence, threats, self-harm, bribery) across English, Marathi, Hindi, and Romanized spellings (`rishwat`, `laach`, `dhamki`). Can only **add** caution — never clears sensitivity.
   - **Input:** `text`, `category_sensitive`, `intake_sensitive`, `intake_identity_hiding`, and `similar_cases` (top 3 RAG hits).
   - **Output:** Dictionary with `triggered` (bool), `signals` (subset of `category_flag`, `intake_flag`, `precedent_vote`, `keyword_lexicon`), `by_precedent`, `by_keywords`, and `matched_terms`. Plus `has_bribery_signal` & `resolve_corruption_category` for routing bribery away from `D020`.
   - **Called from:** `main.py::create_grievance_internal`, `chatbot_agent.py::process_turn`, `intake_agent.py::process_intake`.
   - **When Gemini is offline:** 100% pure Python regex lexicon + numeric precedent voting — zero Gemini dependency.

7. **`PriorityScorer` (`backend/agents/priority_scorer.py`)**
   - **Purpose:** Computes an explainable priority score (`0–100`) and label (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`) from 3 weighted pieces: category severity (`40%`), urgency + danger words (`35%`), and people affected + duplicates (`25%`).
   - **Input:** `category_default_priority`, `urgency`, `sensitive`, `complaint_text`, `duplicate_count`.
   - **Output:** Dictionary with `score` (`0..100`), `label`, `parts` (`severity`, `urgency`, `affected`), and human-readable `reasons`.
   - **Called from:** `main.py::create_grievance_internal` and `get_grievance_evidence`.
   - **When Gemini is offline:** 100% pure Python math & regex patterns — zero Gemini dependency.

8. **`SLAPredictor` (`backend/agents/sla_predictor.py`)**
   - **Purpose:** Calculates empirical historical breach rates from **resolved** records only (`mock_grievance_history.csv`), scores open tickets into traffic-light risk tiers (`GREEN`, `YELLOW`, `ORANGE`, `RED`, `OVERDUE`), drives the 15-minute scheduler (`evaluate_and_escalate_live_tickets`), generates grounded 2-sentence Pre-Mortem advisories (`generate_premortem_explanation`), and runs the leak-free chronological backtest (`run_backtest`).
   - **Input:** `submission_date_str`, `sla_days`, `category_id`, `taluka`, `department_id`, `sensitive`, `predicted_risk`.
   - **Output:** SLA risk dictionary (`risk`, `alert_tier`, `sla_due_date`, `elapsed_ratio`, `fallback_level_used`, `sample_size`, `breach_count`, `case_ids`), escalation lists, Pre-Mortem explanation (`premortem_explanation`, `premortem_actor`), or full backtest metrics.
   - **Called from:** `main.py` (`create_grievance_internal`, `assign_grievance`, `get_live_grievances`, `get_sla_risk_by_id`, `generate_sla_premortem`, `periodic_sla_scheduler`, `run_sla_scheduler`, `get_sla_backtest`).
   - **When Gemini is offline:** All math, tiers, escalation, and backtesting are 100% local Python (`numpy`). For Pre-Mortem text, `generate_premortem_explanation` falls back cleanly to a strict 2-sentence `"Template Fallback"` using the exact computed numbers (`risk`, `sample_size`, `days_elapsed`, `sla_days`).

9. **`ActionAgent` (`backend/agents/action_agent.py`)**
   - **Purpose:** Executes backend "post-triage" actions (Feature 06): assigns department & duty officer (`assign_department_and_assignee`), dispatches outbound work-order webhooks (`dispatch_department_webhook`), sends localized WhatsApp/Email status notifications (`send_status_notifications`), and runs SLA breach escalation sweeps (`escalate_sla_breaches`).
   - **Input:** `db`, `grievance_id`, `language`, optional `force_webhook` / `event_type`.
   - **Output:** Summary dict containing `assignment`, `webhook`, `notifications` rows, and `tool_planner`.
   - **Called from:** `main.py` (`create_grievance_internal`, `update_status`, `_notify_supervisor_five_stars`) and `actions_router.py` (`/api/actions/execute/{id}`, `/api/actions/escalate-sla`).
   - **When Gemini is offline:** Tool planning falls back deterministically to `["assign", "webhook", "notify"]`, and `localize_message` falls back to built-in MR/HI dictionaries for standard resolution templates or clean English text. Webhooks run in `"SIMULATED_MOCK"` mode unless `EXTERNAL_WEBHOOK_URL` is configured, and WhatsApp/Email write `"SIMULATED_DELIVERED"` rows into SQLite.

10. **`AuditLogger` (`backend/agents/audit_logger.py`) & `LangSmithTracer` (`backend/agents/tracer.py`)**
    - **Purpose:** `AuditLogger.log` writes permanent accountability records into SQLite `audit_logs`. `LangSmithTracer` exports PII-scrubbed execution trees to LangSmith when tracing is turned on.
    - **Input:** `db`, `actor` (`AI_SYSTEM`, `HUMAN_OFFICER`, `CITIZEN`), `grievance_id`, `tool_action`, `policy_rule`, `reasoning`, optional `confidence`, `risk_score`, `sample_size`, `model`.
    - **Output:** Saved `AuditLog` database row (plus optional LangSmith cloud trace).
    - **Called from:** `main.py`, `action_agent.py`, `sla_predictor.py`, `incident_matcher.py`.
    - **When Gemini is offline:** Both work identically (`AuditLogger` writes locally to SQLite; `LangSmithTracer` silently becomes a no-op if internet/LangSmith is unreachable).

---

## 7. Database Structure (`backend/grievance.db` — All 13 SQLite Tables)

All tables are defined via SQLAlchemy classes in `backend/models.py` (11 tables) and `backend/action_models.py` (2 tables), created at startup in `main.py::lifespan` and updated by `main.py::ensure_schema_migrations`.

| Table Name (Model Class) | Important Columns | Code That Writes to It | Code That Reads from It |
|---|---|---|---|
| `categories` (`Category`) | `category_id` (PK), `category`, `subcategory`, `responsible_department_id`, `sla_days`, `sensitive`, `identity_hiding`, `default_priority`, `auto_resolution_allowed`, `policy_note` | `ingestion.py::ingest_csv_data` | `main.py`, `intake_agent.py`, `chatbot_agent.py`, `policy_gate_agent.py`, `action_agent.py`, `receipt_generator.py`, `report_generator.py` |
| `departments` (`Department`) | `department_id` (PK), `department_name`, `service_scope`, `contact_email_demo`, `mock_webhook_id`, `is_real_contact` | `ingestion.py::ingest_csv_data` | `main.py`, `action_agent.py`, `performance_router.py`, `receipt_generator.py`, `report_generator.py` |
| `grievance_history` (`GrievanceHistory`) | `grievance_id` (PK), `complaint_text`, `category_id`, `department_id`, `broad_location_taluka`, `submission_date`, `resolution_date`, `status`, `citizen_feedback`, `priority`, `sla_days`, `sensitive`, `identity_hiding` | `ingestion.py::ingest_csv_data` | `rag_duplicate_agent.py`, `main.py` (`/api/grievances/history`, `/evidence`), `performance_router.py`, `report_generator.py` |
| `live_grievances` (`LiveGrievance`) | `grievance_id` (PK), `complaint_text`, `original_text`, `detected_language`, `category_id`, `department_id`, `broad_location_taluka`, `broad_location_locality`, `status`, `priority`, `sla_days`, `sensitive`, `identity_hiding`, `ai_confidence`, `policy_gate_status`, `retrieved_case_ids`, `incident_group_id`, `suggested_incident_id`, `sla_due_date`, `sla_breach_risk`, `sla_risk_score`, `sla_alert_tier`, `sla_premortem_explanation`, `stars`, `repeat_count`, `dispute_count`, `vote_count`, `citizen_user_id`, `citizen_contact_hash`, `gps_latitude`, `photo_url` | `main.py` (create, assign, status, vote, auto-close, expire-sla), `action_agent.py`, `incident_matcher.py`, `sla_predictor.py`, `seed_demo.py` | `main.py`, `chatbot_agent.py`, `rag_duplicate_agent.py`, `mcp_routes.py`, `performance_router.py`, `receipt_generator.py`, `report_generator.py`, `timeline_routes.py`, `actions_router.py` |
| `reminders` (`Reminder`) | `reminder_id` (PK), `grievance_id`, `citizen_contact_hash`, `complaint_text`, `detected_language`, `stars_after`, `created_at` | `main.py::create_grievance_internal` (when repeat ticket matches) | `main.py::get_dev_system` (count) |
| `users` (`User`) | `user_id` (PK), `role` (`citizen`\|`officer`), `name`, `phone`, `username`, `department_id`, `password_hash`, `is_active`, `created_by` | `main.py` (`/api/auth/signup`, `/api/admin/officers/*`), `seed_demo.py` | `auth.py`, `main.py` (`/api/auth/login`, `/api/admin/officers`) |
| `auth_sessions` (`AuthSession`) | `session_id` (PK), `token_hash` (unique SHA-256), `user_id`, `role`, `username`, `department_id`, `expires_at`, `revoked` | `auth.py::create_auth_session`, `revoke_token`, `revoke_user_sessions` | `auth.py::get_current_user`, `main.py::get_dev_system` |
| `login_attempts` (`LoginAttempt`) | `attempt_key` (PK: `acct:` / `ip:`), `fail_count`, `locked_until`, `last_attempt_at` | `auth.py::record_login_failure`, `clear_login_failures` | `auth.py::check_login_lockout` |
| `audit_logs` (`AuditLog`) | `log_id` (PK), `grievance_id`, `actor` (`AI_SYSTEM` \| `HUMAN_OFFICER` \| `CITIZEN`), `model`, `confidence`, `risk_score`, `sample_size`, `tool_action`, `policy_rule`, `reasoning`, `timestamp` | `audit_logger.py::AuditLogger.log` (called across `main.py`, `action_agent.py`, `sla_predictor.py`, `incident_matcher.py`) | `main.py::get_audit_logs` (`GET /api/audit-logs`), `timeline_routes.py` |
| `complaint_status_history` (`ComplaintStatusHistory`) | `id` (PK), `grievance_id`, `previous_status`, `new_status`, `stage_name`, `description`, `remarks`, `updated_by`, `updated_by_role`, `is_public`, `supporting_photo_url`, `timestamp` | `main.py` (creation, assign, status, confirm-group), `timeline_routes.py::add_complaint_timeline_note` | `timeline_routes.py::get_complaint_timeline`, `mcp_routes.py` |
| `chat_sessions` (`ChatSession`) | `session_id` (PK), `citizen_user_id`, `language`, `collected_data_json`, `messages_json`, `is_submitted`, `grievance_id`, `updated_at` | `chatbot_agent.py::get_or_create_session` / `process_turn`, `chatbot_routes.py` | `chatbot_routes.py::get_chat_session` / `confirm_complaint`, `chatbot_agent.py` |
| `action_webhook_logs` (`ActionWebhookLog`) | `webhook_log_id` (PK), `grievance_id`, `department_id`, `mock_webhook_id`, `target_url`, `action_type`, `payload_json`, `http_status`, `response_body`, `execution_mode`, `created_at` | `action_agent.py::dispatch_department_webhook` | `actions_router.py::list_webhooks` (`GET /api/actions/webhooks`) |
| `action_notification_logs` (`ActionNotificationLog`) | `notification_id` (PK), `grievance_id`, `channel` (`WHATSAPP`\|`EMAIL`), `recipient_role`, `recipient_address`, `language`, `subject`, `message_body`, `delivery_status`, `created_at` | `action_agent.py::send_status_notifications` | `actions_router.py::list_notifications` (`GET /api/actions/notifications`) |

---

## 8. The 3 CSV Files in `data/`

SamadhanAI avoids hardcoding rules in code by loading CSV spreadsheets dynamically on startup (`main.py::lifespan` calls `ingestion.py::ingest_csv_data(db, force_reload=False)` and `SLAPredictor.load_and_precompute` reads history at initialization):

1. **`data/grievance_category_master.csv` (`30` rows, `12` columns)**
   - **Columns:** `category_id`, `category`, `subcategory`, `responsible_department_id`, `responsible_department`, `default_assignee`, `sla_days`, `sensitive`, `identity_hiding`, `default_priority`, `auto_resolution_allowed`, `policy_note`.
   - **What it contains:** All 30 grievance categories (`C001`–`C030`), mapping each to a department (`D001`–`D020`), SLA days (`1`–`15`), whether it is sensitive (`C010` exposed electrical wire, `C017` women harassment, `C018` child safety, `C026` public safety/threat, `C030` confidential health), and whether AI auto-resolution is allowed.
   - **Loaded when:** On backend startup if `categories` table is empty (or `force_reload=True`). Also re-read cleanly in isolated tests.

2. **`data/department_directory.csv` (`20` rows, `10` columns)**
   - **Columns:** `department_id`, `department_name`, `service_scope`, `jurisdiction_type`, `jurisdiction_mapping`, `contact_email_demo`, `contact_channel`, `mock_webhook_id`, `is_real_contact`, `notes`.
   - **What it contains:** The 20 departments (`D001` Public Works through `D020` District Coordination), mock demo email addresses (`contact_email_demo`), mock webhook IDs (`mock_webhook_id`), and `is_real_contact=False` showing demo contact separation.
   - **Loaded when:** On backend startup via `ingest_csv_data` if `departments` table is empty.

3. **`data/mock_grievance_history.csv` (`800` rows, `20` columns)**
   - **Columns:** `grievance_id`, `complaint_text`, `category_id`, `category`, `subcategory`, `department_id`, `broad_location_taluka`, `broad_location_locality`, `submission_date`, `resolution_date`, `status`, `resolution_text`, `citizen_feedback`, `priority`, `sla_days`, `sensitive`, `identity_hiding`, `resolution_actor`, `ai_auto_closed`, `data_origin` (`SYNTHETIC_DEMO`).
   - **What it contains:** 800 synthetic historical cases (`496` resolved cases used by `SLAPredictor`, plus open/historical cases) used as precedent memory and historical delay data.
   - **Loaded when:** On backend startup into SQLite (`ingest_csv_data`), indexed into local ChromaDB (`rag_agent.index_history_if_needed(db, max_records=800)`), and parsed directly by `SLAPredictor.load_and_precompute()` for empirical lookup tables & the 496-case time-split backtest.

---

## 9. All `.env` Variables Explained

`backend/.env` holds your active local settings (loaded by `database.py`, `tracer.py`, `sla_predictor.py`, `seed_demo.py`), while `backend/.env.example` documents every supported option:

| Variable | Where Found | Required? | What It Does |
|---|---|---|---|
| `GEMINI_API_KEY` | `.env`, `.env.example` | Optional (strongly recommended for LLM intake) | Google Gemini API key. If empty or invalid, all agents gracefully run offline fallbacks. |
| `GEMINI_MODEL` | `.env`, `.env.example` | Optional (default `gemini-3.5-flash-lite`) | Primary Gemini model name used by `gemini_config.py::get_gemini_model()`. |
| `GEMINI_FALLBACK_MODEL` | `.env.example` | Optional | Secondary Gemini model tried automatically if `GEMINI_MODEL` fails or hits quota `429`. |
| `LANGCHAIN_TRACING_V2` | `.env`, `.env.example` | Optional (default `false`) | Must be `"true"` (alongside `LANGCHAIN_API_KEY`) to send PII-redacted traces to LangSmith. |
| `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT`, `LANGCHAIN_ENDPOINT` | `.env`, `.env.example` | Optional | LangSmith credentials, project workspace name, and endpoint URL (`https://api.smith.langchain.com`). |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | `.env` only | **Unused** | Present in local `.env` from earlier config, but **not read anywhere in Python code**. |
| `HOST`, `PORT` | `.env`, `.env.example` | Optional (`0.0.0.0`, `8000`) | Server listen host and port reference. |
| `DATA_DIR` | `.env`, `.env.example` | Optional (`../data`) | Path to folder containing the 3 CSV files. |
| `DB_PATH` | `.env`, `.env.example` | Optional (`./grievance.db`) | File path for SQLite database (overridden in `tests/conftest.py` to protect production DB). |
| `CHROMA_PATH` | `.env`, `.env.example` | Optional (`./chroma_db`) | Folder path for ChromaDB vector index on disk. |
| `EXTERNAL_WEBHOOK_URL` | `.env.example` | Optional | Real HTTP endpoint for `ActionAgent` webhooks; if empty, uses internal `mock://...` logs. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH` | `.env`, `.env.example` | **Required for Admin login** | Admin username and PBKDF2-SHA256 password hash checked by `auth.py::authenticate_env_role`. |
| `DEV_USERNAME`, `DEV_PASSWORD_HASH` | `.env`, `.env.example` | **Required for Developer login** | Developer username and PBKDF2-SHA256 password hash checked by `auth.py`. |
| `DEMO_CITIZEN_PASSWORD`, `DEMO_OFFICER_PASSWORD` | `.env`, `.env.example` | **Required only for `seed_demo.py`** | Passwords assigned when creating demo citizen/officer accounts (`auth.py` runtime uses SQLite `users` hashes). |
| `AUTH_TOKEN_TTL_HOURS`, `AUTH_LOCKOUT_SECONDS` | `.env`, `.env.example` | Optional (`24`, `900`) | Token lifetime (hours) and brute-force lockout wait duration (seconds) after 5 failed logins. |
| `DEMO_ALLOW_PAST_SLA` | `.env`, `.env.example` | Optional (`false`) | Demo toggle allowing `expire-sla` / `repeat` tests to simulate elapsed SLA easily. |
| `INCIDENT_EMBEDDER` | `.env.example` | Optional (`hybrid` default) | Switches `MultilingualEmbedder` similarity between `"hybrid"` (512d TF-IDF) and `"neural"` (MiniLM-L12). |
| `MCP_SERVICE_TOKEN` | `.env.example` | Optional | Shared secret Bearer token authenticating calls from `mcp-server/src/index.ts` to protected `/api/mcp/*` routes. |
| `EVIDENCE_*`, `SENSITIVITY_MIN_SIMILARITY`, `SENSITIVITY_GUARD_ENABLED`, `SENSITIVITY_PRECEDENT_VOTES`, `DUPLICATE_*`, `SLA_*`, `PRIORITY_*` | `.env.example` & agent defaults | Optional | Tuning thresholds for RAG evidence weights, sensitivity vote cutoffs, duplicate window/thresholds, SLA sample floors (`SLA_MIN_CASES`), and priority bonuses. |

---

*(End of Part 2 — Say **"continue"** when you are ready for Part 3: How It Works Step by Step.)*


---

# PART 3: HOW IT WORKS STEP BY STEP

## 10. Trace of One Normal Text Complaint (Button Click to Final Audit Log)

Suppose citizen **Asha** types *"Broken water pipe leaking near Gandhi Chowk, Mukhed for 3 days"* in `CitizenPortal.jsx` and clicks submit. Here is the exact journey inside the code:

1. **Step 1 — Frontend Draft Preview (`CitizenPortal.jsx::handleAnalyzeText` -> `api.js::analyzeIntake`):**  
   - *In:* Raw complaint text + selected language (`en`/`mr`/`hi`).  
   - *Call:* `POST /api/intake` (`main.py::analyze_intake` -> `IntakeAgent.process_intake`).  
   - *Out:* A JSON draft showing `category_id_suggestion` (`C003`), English description, taluka (`Mukhed`), locality (`Gandhi Chowk`), `ai_confidence`, and `missing_details`. **Nothing is saved to the database yet** — the citizen reviews the card first.

2. **Step 2 — Citizen Confirmation Gate (`CitizenPortal.jsx::handleConfirmAndSubmit` -> `submitGrievance`):**  
   - *In:* Citizen clicks **Confirm & Submit**, sending `POST /api/grievances` (`main.py::create_grievance`) with the `Authorization: Bearer <token>` header.  
   - *Auth Check:* `require_roles("citizen")` (`auth.py`) confirms the token is valid and active, then passes the payload into `main.py::create_grievance_internal`.

3. **Step 3 — Input Checks, Unique ID & Tracing Start (`main.py::create_grievance_internal`):**  
   - Validates `photo_url` is at most 6 MB decoded (`base64.b64decode`), checks `complaint_text` is non-empty, computes SHA-256 `contact_hash`, generates `GRV-LIVE-XXXX` (max existing sequence + 1), and opens a LangSmith trace context (`tracer.pipeline("grievance_pipeline")`).

4. **Step 4 — Multilingual Intake & Dynamic Category Lookup (`main.py:718-780`):**  
   - *Call:* `intake_agent.process_intake(...)` extracts/normalizes English text (`english_text`), language (`detected_lang`), and confidence (`confidence`).  
   - *DB Check:* Looks up `Category` row in SQLite (`data/grievance_category_master.csv` data). Also runs `has_bribery_signal(...)` so corruption complaints never land in `D020`.

5. **Step 5 — RAG Evidence Retrieval (`main.py:783-787` -> `RAGDuplicateAgent`):**  
   - *Call:* `rag_agent.retrieve_similar_cases(english_text, n_results=3, db=db)` queries local **ChromaDB** (`384`-dim MiniLM vectors) and joins SQLite `GrievanceHistory` rows.  
   - *Compute Verdict:* `rag_agent.compute_evidence(similar_cases, category_id)` returns `score` (`0..1`) and `verdict` (`STRONG`, `WEAK`, or `NO_PRECEDENT`).

6. **Step 6 — 4-Signal Safety Net & Explainable Priority (`main.py:790-821`):**  
   - *Call 1:* `assess_sensitivity(...)` (`sensitivity_guard.py`) checks category flags, intake flags, precedent votes, and multilingual keywords.  
   - *Call 2:* `priority_scorer.score(...)` (`priority_scorer.py`) calculates `0..100` score + `LOW`/`MEDIUM`/`HIGH`/`CRITICAL` label (capping starting severity at `MEDIUM` if evidence is `WEAK` or `NO_PRECEDENT`).

7. **Step 7 — 9-Stage Duplicate Grouping & Repeat Check (`main.py:823-1006`):**  
   - *Call:* Since the complaint is non-sensitive, `rag_agent.match_grievance(...)` delegates to `IncidentMatchingPipeline.match_grievance` (`incident_matcher.py`) to check open non-sensitive tickets from the last 72 hours.  
   - If the *same citizen* already has an open matching ticket, execution branches early (HTTP `200` repeat/reminder). Otherwise a new ticket proceeds.

8. **Step 8 — Policy Gate, SLA Calculation & Pre-Mortem (`main.py:1009-1151`):**  
   - *Policy Gate:* `policy_agent.evaluate(...)` decides `"AUTO_ROUTED"` vs `"HUMAN_REVIEW_REQUIRED"`.  
   - *SLA Predictor:* `sla_predictor.calculate_sla(...)` sets `sla_due_date`, `alert_tier` (`GREEN`..`RED`), historical `risk`, and `sla_breach_risk`. If `ORANGE`/`RED`/`OVERDUE`, `generate_premortem_explanation(...)` writes a 2-sentence grounded warning.  
   - *Initial Status:* Eligible non-sensitive routine cases with `STRONG` evidence and `ai_confidence >= 0.85` get `"Resolved - awaiting citizen confirmation"`; other `AUTO_ROUTED` tickets get `"In Progress"`; gated tickets get `"Pending Review"`.

9. **Step 9 — Save Ticket & Audit Trail (`main.py:1165-1317`):**  
   - Saves the `LiveGrievance` row to SQLite.  
   - Calls `AuditLogger.log` (`audit_logger.py`) with `actor="AI_SYSTEM"` for: `INTAKE_CLASSIFICATION`, `RAG_EVIDENCE_RETRIEVAL`, `POLICY_GATE_CHECK`, `SLA_PREDICTION`, `PRIORITY_SCORE`, and (if matched) `INCIDENT_CLUSTER_EVALUATION`.

10. **Step 10 — Autonomous Actions & Public Timeline (`main.py:1320-1399` -> `ActionAgent`):**  
    - Calls `ActionAgent.execute_for_grievance(db, new_id, language=detected_lang)` which: assigns duty officer (`TOOL_ASSIGN_DEPARTMENT`), dispatches mock/HTTP webhook (`TOOL_DISPATCH_WEBHOOK` -> `action_webhook_logs`), and creates localized WhatsApp & Email notification logs (`TOOL_SEND_NOTIFICATIONS` -> `action_notification_logs`).  
    - Adds the initial `"Complaint Registered"` event to `complaint_status_history` and returns HTTP `201` with the full `GrievanceOut` object.

*(Same internal pipeline runs when submitting via the Chatbot! `POST /api/chatbot/confirm` in `chatbot_routes.py` validates location fields and calls `main.py::create_grievance_internal` directly.)*

---

## 11. Five Special Paths & Where They Differ

### (a) Voice Complaint Path
- **Live Browser Dictation (Chrome/Edge):** In `CitizenChatbot.jsx::toggleVoiceRecording` and `CitizenPortal.jsx::startVoiceRecognition`, Chrome's `SpeechRecognition` streams speech directly into typed text using `mr-IN`, `hi-IN`, or `en-IN`. When recording ends, it calls `POST /api/voice/cleanup` (`main.py::cleanup_voice_transcript` -> `IntakeAgent.cleanup_voice_transcript`) to fix obvious speech-to-text typos without inventing facts, then inserts the cleaned words at the cursor (`utils/voiceInsert.js::spliceVoiceSegment`). **No audio file is stored.**
- **Uploaded / Base64 Audio Path (Backend API):** If `audio_base64` is sent to `POST /api/intake` or `POST /api/grievances`, `IntakeAgent.process_intake` (`:93-145`) decodes base64 bytes and passes `types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)` directly to Gemini to transcribe + translate + classify in one shot. If Gemini fails and there is no typed text, it explicitly raises `ValueError` ("no canned text"). *(Note: current frontend components do not expose a raw `MediaRecorder` upload UI yet.)*

### (b) Sensitive Complaint Path (Harassment, Ragging, Threats, Bribery, Exposed Live Wire)
1. **Detection (`main.py:746-806`):** Triggered by CSV flags (`C010`, `C017`, `C018`, `C026`, `C030`), `has_bribery_signal` (overrides accidental routing to `C026`/`D016`), Gemini intake flags, top-3 precedent voting (`>= 2` sensitive neighbors with similarity `>= 0.60`), or `SENSITIVITY_LEXICON` whole-word match.
2. **Trace & Clustering Isolation (`main.py:801, 826, 1049`):** Calls `pipeline_trace.mark_sensitive()` so LangSmith strips text/names/localities, and **skips duplicate clustering completely** (`incident_group_id = None`, `suggested_incident_id = None`).
3. **PII Redaction (`main.py:1037-1044, 1153-1162`, `PolicyGateAgent.mask_pii`):** Masks 10-digit phones (`[REDACTED_PHONE]`), emails (`[REDACTED_EMAIL]`), Aadhaar (`[REDACTED_AADHAAR]`), citizen name (`[ANONYMOUS_CITIZEN]` / `[REDACTED_NAME]`), contact (`[CONFIDENTIAL_PROTECTED]`), and street/locality (`[REDACTED_LOCALITY]`) on both English and `original_text`, and forces `photo_url`, `gps_latitude`, `gps_longitude`, `gps_address` to `None`.
4. **Safety Hold & SLA Offset:** `PolicyGateAgent` forces `HUMAN_REVIEW_REQUIRED` (`Pending Review`), `ai_auto_closed = False` forever (`main.py:1116`), shifts SLA cutoffs `0.10` earlier (`sla_predictor.py:50`), uses generic masked text on Pre-Mortems/webhooks/notifications, and hides the ticket from Community Feed, Hotspot Map, Developer raw view, and MCP tracking/cluster APIs (`403` / filtered out).

### (c) Duplicate Complaint Path (Different Citizens vs. Same Citizen)
- **Different Citizens (`incident_matcher.py` + `main.py:836-850`):** Non-sensitive ticket runs through the 9-stage matcher against open tickets in the same taluka from the past 72 hours.  
  - Score `>= 0.78` (`MATCH`): Assigns shared `incident_group_id` (`INC-GRV-LIVE-XXXX`) on **both** tickets and keeps **every ticket's unique `grievance_id`** (never deletes or merges rows).  
  - Score `0.55–0.78` (`REVIEW`): Sets `suggested_incident_id` so the Officer can confirm grouping via `POST /api/grievances/{id}/confirm-group`.
- **Same Citizen Submitting Again (`main.py:853-1006`):** Checked by matching `citizen_user_id` or `citizen_contact_hash` against unresolved tickets with category/location compatibility + similarity `>= 0.55`.  
  - Returns **HTTP `200`** (`new_ticket_created=False`, `repeat_detected=True`) instead of creating a duplicate row.  
  - Before SLA deadline (`_is_sla_passed == False`): returns existing status message.  
  - After SLA deadline passes (`max 1 reminder per 24h`): adds a row to `reminders`, increments `repeat_count` and `stars` (`1..5`), logs `CITIZEN` `REPEAT_REMINDER`, bumps `priority` at `3` stars, and sets `sla_breach_risk=True` + notifies supervisor (`_notify_supervisor_five_stars`) at `5` stars.

### (d) Low-Confidence Complaint Path
- Triggered when `IntakeAgent` returns `ai_confidence < 0.85` (for instance `0.55` on vague input), OR `compute_evidence` returns `NO_PRECEDENT` (`best_similarity < 0.45`) or `WEAK` (`score < 0.50`, or `FALLBACK` embedder mode, or majority `'Not satisfied'` precedents).
- **Divergence (`main.py:810-813`, `policy_gate_agent.py:144-157`):** Priority starting severity is capped at `"MEDIUM"` (never promoted by default HIGH category), `PolicyGateAgent` appends the exact confidence/evidence reason and forces `HUMAN_REVIEW_REQUIRED` (`Pending Review`), disabling AI auto-resolution (`main.py:1118-1129`).

### (e) Citizen Dispute After Resolution Path
1. Officer resolves a ticket -> `main.py::update_status` (`:1610-1672`) sets status `"Proposed Resolved"` (not `"Resolved"`) and records `awaiting_confirmation_since = now`. (If citizen does nothing for `72` hours, `_auto_close_expired_confirmations` marks it `"Resolved"`.)
2. Citizen clicks **"Not Fixed / Dispute"** -> `PATCH /api/grievances/{id}/status` (`main.py:1525-1585`) checks ownership, flips status to **`"Reopened - Dispute Under Review"`**, clears `resolution_date`, increments `dispute_count`, forces `HUMAN_REVIEW_REQUIRED`, increments `repeat_count` & `stars` (up to `5`), **recomputes a fresh `sla_due_date`**, bumps priority at 3 stars (and supervisor escalation at 5 stars), adds a `complaint_status_history` entry, and logs `CITIZEN_DISPUTE_REOPEN`.

---

## 12. Exact Language Detection Rules (All 4 Layers)

| Context | File & Function | Exact Logic Used |
|---|---|---|
| **1. Typed Text (with Gemini active)** | `backend/agents/intake_agent.py::process_intake` (`:155, :222`) & `chatbot_agent.py::_generate_ai_turn` | Gemini reads the raw text and outputs `"detected_language": "mr" \| "hi" \| "en"`. |
| **2. Typed Text (Offline / Rule Helper)** | `incident_extractor.py::detect_language` (`:313-333`), `mcp_routes.py::_detect_language`, `OfficerDashboard.jsx::detectLang` | First checks for any Unicode Devanagari character (`\u0900`–`\u097F`). If **none**, returns **`"en"`** (which is why Romanized Hindi/Marathi defaults to `"en"` offline). If Devanagari IS present, counts **Marathi markers** (`आहे`, `आहेत`, `पडला`, `झाला`, `करा`, `नाही`, `रस्त्यावर`, `खड्डा`, `रुग्णालय`, `दवाखाना`, `ळ`, `पाणी`, `तुटले`...) vs **Hindi markers** (`है`, `हैं`, `में`, `का`, `की`, `के`, `पर`, `से`, `नहीं`, `गया`, `बड़ा`, `गड्ढा`, `सड़क`, `कृपया`, `अस्पताल`, `पानी`...). Returns `"hi"` only if `hi_score > mr_score`, otherwise **`"mr"`**. *(Note: `ChatbotAgent` also includes a small Romanized helper scan in `_heuristic_fallback`.)* |
| **3. Browser Live Voice** | `CitizenChatbot.jsx::toggleVoiceRecording` (`:105`) & `CitizenPortal.jsx` (`:168`) | The user selects the UI language (`mr` / `hi` / `en`), and the frontend explicitly configures Chrome `SpeechRecognition.lang` to `'mr-IN'`, `'hi-IN'`, or `'en-IN'`. |
| **4. Audio Sent to Gemini (`audio_base64`)** | `intake_agent.py::process_intake` (`:107-143`) | Audio bytes are sent to Gemini multimodal prompt instructing it to transcribe verbatim in Devanagari/English AND return `"detected_language": "mr" \| "hi" \| "en"`. Without Gemini, audio without text raises an error (`:238-239`). |

---

## 13. Policy Gate Rules in Exact Order (`policy_gate_agent.py` & `main.py`)

`PolicyGateAgent.evaluate` (`backend/agents/policy_gate_agent.py:63-176`) checks these rules in order:

1. **Unrecognized Category Guard (`:84-108`):** If `category_id` is not found in SQLite `Category` table (e.g. `"C999"`), immediately forces `HUMAN_REVIEW_REQUIRED`, `auto_resolution_allowed = False`, defaults to `sla_days = 7`, `department_id = "D001"`, and runs `mask_pii` if `SensitivityGuard` triggered.
2. **Dynamic Category & Sensitivity Flags (`:110-120`):** Reads `sensitive`, `identity_hiding`, `auto_resolution_allowed`, `sla_days`, `responsible_department_id` from SQLite. `sensitive = cat_sensitive or guard_triggered`; `identity_hiding = cat.identity_hiding or force_identity_hiding or guard_triggered`. If routed to District Coordination (`D020`, `C028`, `C029`), sets `auto_resolution_allowed = False`.
3. **PII Masking Enforcement (`:122-130`, `mask_pii`):** If `identity_hiding` is `True`, redacts Indian 10-digit phones (Latin & Devanagari digits), emails, 12-digit `XXXX XXXX XXXX` Aadhaar numbers, citizen name tokens (`>= 4` chars), exact locality, and replaces name/contact with `[ANONYMOUS_CITIZEN]` / `[CONFIDENTIAL_PROTECTED]`.
4. **Forced Human Review Reasons (`:134-157`):** Adds a blocking reason if **ANY** of these is true:
   - `cat_sensitive == True`
   - `guard_triggered == True` (any of the 4 signals: category, intake, `>= 2` precedents at sim `>= 0.60`, or lexicon)
   - `fell_back_to_d020 == True` (`D020`, `C028`, `C029`) OR `auto_resolution_allowed == False`
   - **`ai_confidence < 0.85`**
   - RAG evidence verdict is **`NO_PRECEDENT`** (`best_similarity < 0.45`) or **`WEAK`** (`composite score < 0.50`, or `>50%` historical citizens `'Not satisfied'` when `EVIDENCE_FAIL_MAJORITY_CAP=true`, or `FALLBACK` embedder mode).
   If `reasons` is non-empty -> `HUMAN_REVIEW_REQUIRED`; otherwise -> `AUTO_ROUTED`.
5. **Creation Auto-Confirm Gate (`main.py:1121-1129`):** Even after `AUTO_ROUTED`, a new ticket ONLY receives `"Resolved - awaiting citizen confirmation"` if ALL 7 hold: `not sensitive/identity_hiding/guard`, `not D020/C028/C029`, `verdict == "STRONG"`, `auto_resolution_allowed == True`, `policy_gate_status == "AUTO_ROUTED"`, and `confidence >= 0.85`.

---

## 14. SLA Prediction & Backtest (`backend/agents/sla_predictor.py`)

### How Risk Score & Traffic-Light Tiers Are Calculated
1. **Training Data (`load_and_precompute`, `:172-278`):** Reads ONLY **resolved** rows (`496` out of `800` in `mock_grievance_history.csv`) where `breached = (resolution_date - submission_date).days > sla_days`. Open/unresolved rows are excluded so unresolved tickets never bias delay rates.
2. **4-Level Empirical Fallback Chain (`get_historical_risk`, `:349-468`, min sample size `N = 5`):**
   - `L1`: `(category_id, taluka, department_id)` if `sample_size >= 5`
   - `L2`: `(category_id, taluka)` if `sample_size >= 5`
   - `L3`: `(category_id)` if `sample_size >= 5`
   - `L4`: Dataset-wide breach rate prior (`~0.65`)
3. **Time-Elapsed Aging Curve (`calculate_sla`, `:578-586`):**  
   Let `u = elapsed_seconds / (sla_days * 86400)`.  
   - At creation (`u <= 0`): `risk = base_risk`.  
   - At or past deadline (`u >= 1.0`): `risk = 1.0` (`is_already_breached = True`).  
   - In-progress (`0 < u < 1`): **`risk = min(1.0, base_risk + (1 - base_risk) * u^2)`**.  
   - `sla_breach_risk` becomes `True` when `elapsed_ratio >= 0.75`, `is_already_breached`, or `STRONG` precedent yields `predicted_risk == "LIKELY_BREACH"`.
4. **Dynamic Percentile Cutoffs (`get_alert_tier`, `:61-71, :330-345`):**  
   At startup, `load_and_precompute` takes the 50th, 75th, and 90th percentiles of baseline risks across resolved history (`p50 YELLOW`, `p75 ORANGE`, `p90 RED` — matching saved backtest thresholds `0.6667`, `0.8125`, `0.8667`). For **sensitive / identity-hiding** tickets, every cutoff shifts **`0.10` earlier** (`0.5667`, `0.7125`, `0.7667`).

### What `run_backtest()` Does (`:1406-1866`)
- Sorts the `496` resolved cases strictly by `submission_date`.
- Splits chronologically: **oldest 75% (`372` cases) = train**, **newest 25% (`124` cases) = unseen test** (zero future leakage).
- Fits lookup tables and percentile cutoffs on the 372 train cases only, then predicts each of the 124 test cases at **Day 0 (`u = 0`, zero elapsed time)**.
- Evaluates `ORANGE`/`RED` alerts (`TP=24`, `FP=8`, `TN=36`, `FN=56` -> `75.0%` precision, `30.0%` recall, `2.04` days average warning lead time) and compares against Category-only, Naive 1-day-left, and Always-Predict-Breach baselines, saving output to `backend/backtest_results.json`.

---

## 15. Duplicate Matching: All 9 Stages (`backend/agents/incident_matcher.py`)

Checked inside `IncidentMatchingPipeline.match_grievance` (`:319-568`):
1. **Stage 1 — Normalization & Extraction (`extract_incident`, `:79`):** `IncidentExtractor` parses `category_id`, `problem_type`, `problem_subtype`, `taluka`, `locality`, `landmark`, `street_road`, and consequence attributes (`two_wheeler_slipping`, `waterlogging`, etc.). *(Sensitive categories immediately exit as `NEW` before searching candidates.)*
2. **Stage 2 — Candidate Retrieval (`retrieve_candidates`, `:94`):** Queries SQLite `live_grievances` for active non-sensitive, non-identity-hiding tickets in the same `taluka` submitted within the last **`72` hours** (max `50` candidates).
3. **Stage 3 — Category & Problem Validation (`validate_category_and_problem`, `:130`):** Score `1.0` (exact category + problem), `0.75` (same category, different subtype), or `0.0` -> **HARD REJECT** (Roads vs Water/Electricity never merge).
4. **Stage 4 — Location & Landmark Validation (`validate_location`, `:160`):** **HARD REJECT** if landmarks, localities, or roads conflict (`Vishnupuri` vs `Station Area`). Positive scores range from `1.0` (same landmark) down to `0.20` (whole-taluka only, no landmark/road).
5. **Stage 5 — Multilingual Semantic Matching (`embedder.compute_similarity`, `:417`):** Computes `max(sim(normalized_EN), sim(raw_text))` via `MultilingualEmbedder` (`512d` TF-IDF in `hybrid` mode or `384d` MiniLM in `neural` mode).
6. **Stage 6 — Temporal Proximity Validation (`validate_temporal`, `:228`):** Within `12h` -> `1.0`, `24h` -> `0.90`, `48h` -> `0.75`, `72h` -> `0.50`, `> 72h` -> `0.0` (**HARD REJECT**, treated as recurring incident).
7. **Stage 7 — Detail & Consequence Correlation (`compare_incident_details`, `:257`):** Jaccard overlap on incident attributes (`0.75` boost for cause-consequence pairs like `pothole` + `two_wheeler_slipping`, else `0.40–0.50` default).
8. **Stage 8 — Cluster Consistency Anti-Chaining (`validate_cluster_consistency`, `:286`):** If a candidate already belongs to an `INC-*` cluster, verifies the new ticket matches the cluster's *representative* ticket (landmark, category, similarity) -> **HARD REJECT** (`0.0`) on conflict to stop drift/chaining.
9. **Stage 9 — Weighted Composite & Guarded Decision (`:445-568`):**
   - `confidence = 0.35*semantic + 0.30*location + 0.15*cat_prob + 0.10*temporal + 0.05*detail + 0.05*cluster`
   - **Vague-location safeguard:** If `loc_score <= 0.25` (taluka-only), caps confidence at **`0.55`** so whole-taluka complaints never auto-merge. Applies landmark/road boosts when `cat_ok` and strong semantic similarity hold.
   - Decision thresholds: **`>= 0.78` -> `MATCH`** (`AUTOMATIC_MERGE`, links both tickets under `INC-...` retaining both IDs); **`0.55–0.78` -> `REVIEW`** (`suggested_incident_id`); **`< 0.55` -> `NEW`**.

---

## 16. The 15-Minute Background SLA Scheduler (`main.py` & `sla_predictor.py`)

1. **Startup & Singleton Guard (`main.py:197-257`):** During FastAPI `lifespan` startup, creates one async background task (`periodic_sla_scheduler`), protected by `_is_scheduler_loop_active` so uvicorn reloads never launch duplicate loops.
2. **Every 15 Minutes (`await asyncio.sleep(900)` in `main.py:216`):** Calls `sla_predictor.evaluate_and_escalate_live_tickets(db, webhook_dispatcher=dispatch_work_order)`.
3. **Inside Each Sweep (`sla_predictor.py:1175-1395`):**
   - Reads **only open tickets** in `live_grievances` (`Resolved` and `Closed` excluded; 800 CSV rows untouched).
   - Recalculates `calculate_sla` using current time `now`.
   - **De-duplication rule:** Only alerts if `target_tier` became **strictly worse** than `sla_last_alerted_tier` (or fires one `SLA_OVERDUE_ESCALATION` if newly breached). If reassignment lowered severity earlier, `sla_last_alerted_tier` resets so future worsening can re-alert.
   - Refreshes Pre-Mortem text on `ORANGE`/`RED`/`OVERDUE` tickets if stored numbers drifted.
   - Fires mock work-order dispatch (`/api/work-orders`), writes an `AI_SYSTEM` audit log (`model="sla-empirical-baseline-v1"`, `risk_score`, `sample_size`), updates `sla_last_alerted_tier` **only if webhook succeeded**, and **never alters status or auto-closes any ticket**.

---

## 17. Login, Passwords, Tokens & Role Checks (`backend/auth.py` & `main.py`)

1. **Password Hashing (`auth.py:67-105`):** Never stores plain passwords. Every citizen (`signup`), officer (`create_officer`), and seed account uses **PBKDF2-HMAC-SHA256 with `200,000` iterations** and a random 16-byte salt (`pbkdf2_sha256$200000$<salt>$<digest>`). (`verify_password` also supports SHA-256 hex for custom hashes via `hmac.compare_digest` constant-time check.)
2. **Where Accounts Live (`main.py:2203-2325`, `auth.py:194-220`):**  
   - **Citizens & Officers** live in the SQLite `users` table (phone contacts normalized cleanly across `+91` / `0` / 10 digits via `normalize_contact`).  
   - **Admin & Developer** credentials come directly from `ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH` and `DEV_USERNAME` / `DEV_PASSWORD_HASH` in `.env` (`authenticate_env_role`).
3. **Brute-Force Lockout (`auth.py:140-175`):** Tracks failures per account and per IP+account in `login_attempts`. After **`5` wrong passwords**, locks that account for **`900` seconds (15 min)** (`HTTP 429`), without locking other users out.
4. **Tokens & Sessions (`auth.py:222-320`):** Successful login generates a cryptographically random URL token (`secrets.token_urlsafe(32)`), stores only its **SHA-256 hash** in SQLite `auth_sessions` (`expires_at = +24h`, `revoked = False`), and returns the raw token to the browser. Logout (`POST /api/auth/logout`) marks `revoked = True`.
5. **RBAC Guards (`auth.py:323-367`):** Endpoints declare `Depends(require_roles("officer", "admin"))` etc. `get_current_user` verifies the `Bearer` token hash, expiry, `revoked` flag, and `user.is_active`, while routes verify department ownership (for officers) and citizen ownership (for citizens), or accept `MCP_SERVICE_TOKEN` via `require_roles_or_mcp_service` on protected MCP endpoints.

---

*(End of Part 3 — Say **"continue"** when you are ready for Part 4: Frontend, API, Limits, Real vs Simulated, Glossary, and 20 Viva Questions.)*


---

# PART 4: FRONTEND, API, LIMITS AND VIVA

## 18. Every Frontend Page & Component (`frontend/src/`)

`frontend/src/App.jsx` acts as the main switcher: it loads categories, departments, and the logged-in user (`fetchCategories`, `fetchDepartments`, `fetchCurrentUser`), wraps screens in a React `ErrorBoundary`, and renders the view matching `currentUser.role`. All HTTP calls go through `frontend/src/api.js` (attaching the saved `Bearer` token via `authHeaders()`).

| File (`frontend/src/components/` or `src/`) | Role / Where Shown | What It Displays | API Functions / Endpoints Called |
|---|---|---|---|
| **`App.jsx`** | Root shell (all users) | Sticky header + footer, loading screen, error fallback, switches between `LoginScreen`, `CitizenPortal`, `OfficerDashboard`, `AdminDashboard`, `DeveloperConsole`. | `fetchCategories` (`/api/categories`), `fetchDepartments` (`/api/departments`), `fetchCurrentUser` (`/api/auth/me`), `fetchLiveGrievances` (`/api/grievances`), `logoutUser` (`/api/auth/logout`) |
| **`Navbar.jsx`** | Top bar (all users) | Demo disclaimer strip, app branding, logged-in user badge + role pill, ticket count, account dossier button, Sign Out button. | None directly (receives `currentUser` and `onLogout` from `App.jsx`) |
| **`Footer.jsx`** | Bottom bar (all users) | Demo disclaimer notice and quick navigation links. | None (receives `onNavigateTab` callback) |
| **`LoginScreen.jsx`** | Unauthenticated users | 3-choice portal login selector (**Citizen**, **Officer**, **Other** for Admin/Developer) plus Citizen Sign-Up form. | `loginUser` (`POST /api/auth/login`), `signupCitizen` (`POST /api/auth/signup`) |
| **`CitizenPortal.jsx`** | Logged-in **Citizen** | Tabs for Form Filing (with Chrome voice dictation, GPS landmark picker, photo upload, sample scenarios, AI draft confirm gate), Track Ticket / Confirm / Dispute, AI Assistant tab, and Community Feed tab. | `analyzeIntake` (`POST /api/intake`), `cleanupVoiceTranscript` (`POST /api/voice/cleanup`), `submitGrievance` (`POST /api/grievances`), `fetchGrievanceById` (`GET /api/grievances/{id}`), `updateGrievanceStatus` (`PATCH /api/grievances/{id}/status`) |
| **`CitizenChatbot.jsx`** | Citizen -> AI Chat tab | Conversational Marathi/Hindi/English chat bubbles, Chrome mic dictation, missing-location prompts, quick-reply chips, duplicate notice, and editable confirmation card. | `sendChatMessage` (`POST /api/chatbot/message`), `confirmChatbotComplaint` (`POST /api/chatbot/confirm`), `cleanupVoiceTranscript` (`POST /api/voice/cleanup`) |
| **`CommunityFeed.jsx`** | Citizen -> Community tab | Public active non-sensitive complaints filtered by taluka with `"I have this problem too"` citizen upvote counters. | `fetchCommunityFeed` (`GET /api/grievances/community-feed`), `upvoteGrievance` (`POST /api/grievances/{id}/vote`) |
| **`CitizenAccountModal.jsx`** | Navbar click (Citizen) | Pop-up profile dossier showing user ID, name, username, role, and privacy notice (`currentUser` prop). | None via `fetch` (uses `currentUser` from session; mentions `/api/auth/me` only conceptually) |
| **`ComplaintReceiptModal.jsx`** | Citizen / Officer ticket view | Formal demo acknowledgment slip with embedded vector QR SVG, copyable link, print button, and PDF download button. | `fetchComplaintReceipt` (`GET /api/complaints/{id}/receipt`), `downloadComplaintReceiptPdf` (`GET /api/complaints/{id}/receipt/pdf`) |
| **`ComplaintTimeline.jsx`** | Citizen & Officer detail views | Vertical step-by-step lifecycle timeline (Registration -> Triage -> Reassign/Updates -> Proposed Resolution -> Dispute) plus Officer form to add new timeline milestones. | `fetchComplaintTimeline` (`GET /api/complaints/{id}/timeline`), `addTimelineMilestone` (`POST /api/complaints/{id}/timeline`) |
| **`OfficerDashboard.jsx`** | Logged-in **Officer** | Department queue table, filters, duplicate clusters tab, weekly PDF download button, and 3-level ticket dossier (`TicketReportCard` — exported for Admin too) with reassign, resolve, confirm-group, and audit modals. | `fetchLiveGrievances`, `fetchGrievanceById`, `confirmIncidentGroup`, `assignGrievance`, `updateGrievanceStatus`, `fetchAuditLogs`, `fetchClusterReport` (`/api/mcp/cluster-report`), `fetchClusterMembers` (`/api/mcp/cluster-members/{id}`), `downloadWeeklyReport` (`/api/reports/weekly`) |
| **`EvidenceCard.jsx`** | Inside Officer ticket dossier | Displays `STRONG` / `WEAK` / `NO_PRECEDENT` badge, top-3 historical precedents, SLA delay reason, and 0–100 priority breakdown (`Severity`, `Urgency`, `Affected`). | `fetchGrievanceEvidence` (`GET /api/grievances/{id}/evidence`) |
| **`ActionCenter.jsx`** | Officer -> Action Center tab | Lets officers manually execute actions on a ticket or trigger SLA escalation sweep, and inspect simulated WhatsApp messages, Email alerts, and Webhook logs. | Direct `fetch`: `POST /api/actions/execute/{id}`, `POST /api/actions/escalate-sla`, `GET /api/actions/webhooks`, `GET /api/actions/notifications` (with `authHeaders()`) |
| **`HotspotMap.jsx`** | Officer -> GIS Map tab | Interactive Leaflet map with red/yellow/green pins by priority (excluding sensitive/identity-hiding/`HUMAN_REVIEW_REQUIRED` tickets) and taluka/category filters. | `fetchLiveGrievances` (`GET /api/grievances`) |
| **`LocationDetailsModal.jsx`** | Clicking location pin in dossier | Modal showing a zoomed Leaflet pin map for a single ticket's GPS coordinates and landmark address. | None (uses passed `ticket` prop) |
| **`PerformanceTracker.jsx`** | Officer / Admin -> Performance tab | Leaderboard ranking departments by resolution rate (`>=80%` green, `50–80%` yellow, `<50%` red), average resolution days, and SLA breaches. | `fetchPerformanceLeaderboard` (`GET /api/performance/leaderboard`), `fetchOfficerPerformance` (`GET /api/performance/officers`) |
| **`SLABacktestProof.jsx`** | Officer / Admin -> SLA Proof tab | Shows the synthetic 496-case (`372` train / `124` test) validation report, confusion matrix, baseline comparisons, and Bayesian smoothing (`k=5`) toggle. | `fetchSLABacktest` (`GET /api/sla/backtest`) |
| **`OfficerAccountModal.jsx`** | Navbar click (Officer) | Pop-up dossier showing officer identity and assigned department. | None (uses `currentUser` prop) |
| **`AdminDashboard.jsx`** | Logged-in **Admin** | District-wide ticket oversight (`Tickets` tab reusing `TicketReportCard`), Officer account management (`create`, `edit`, `enable/disable`, `reset password`), and full `Audit Logs` tab. | `fetchLiveGrievances`, `fetchGrievanceById`, `fetchAuditLogs`, `fetchAdminOfficers`, `createOfficerAccount`, `toggleOfficerStatus`, `updateOfficerAccount`, `resetOfficerPassword`, `assignGrievance`, `updateGrievanceStatus`, `confirmIncidentGroup` |
| **`DeveloperConsole.jsx`** | Logged-in **Developer** | Runtime health flags, SQLite & ChromaDB vector counts, masked live ticket table, masked audit logs, and demo reset / expire-SLA buttons. | `fetchDevSystemHealth` (`GET /api/dev/system`), `fetchAuditLogs` (`GET /api/audit-logs`), `fetchLiveGrievances` (`GET /api/grievances`), `expireTicketSla` (`POST /api/grievances/{id}/expire-sla`), `resetDevDatabase` (`POST /api/dev/reset-db`) |

---

## 19. Complete API Endpoints Table

### Core App Endpoints (`backend/main.py`)

| Method | Path | Who Can Call It | What It Does |
|---|---|---|---|
| `GET` | `/api/health` | Public (no login) | Returns `{"status": "healthy"}` server check. |
| `GET` | `/api/categories` | Public (no login) | Returns all dynamic categories from SQLite (`Category`). |
| `GET` | `/api/departments` | Public (no login) | Returns all departments from SQLite (`Department`). |
| `POST` | `/api/auth/signup` | Public (no login) | Creates a Citizen account (always forces role `"citizen"`), returns Bearer token. |
| `POST` | `/api/auth/login` | Public (no login) | Verifies password/PBKDF2 hash, checks 5-fail lockout (`429`), creates `AuthSession`. |
| `POST` | `/api/auth/logout` | Any Bearer header | Revokes current session token in SQLite (`revoked=True`). |
| `GET` | `/api/auth/me` | Any logged-in user (`get_current_user`) | Returns current authenticated user profile (`AuthUserOut`). |
| `GET` | `/api/grievances/history` | `officer`, `admin`, `developer` | Lists paginated `mock_grievance_history` rows with filters. |
| `GET` | `/api/grievances` | `citizen`, `officer`, `admin`, `developer` | Auto-closes expired 72h proposals, lists role-scoped tickets (`developer` gets protected masked), updates live SLA tier. |
| `GET` | `/api/grievances/community-feed` | `citizen`, `officer`, `admin`, `developer` | Lists top upvoted open non-sensitive complaints (`citizen_contact=None`, `citizen_name` still returned). |
| `GET` | `/api/grievances/{grievance_id}` | `citizen`, `officer`, `admin`, `developer` | Returns single ticket (scoped: own for citizen, own dept for officer, masked for developer). |
| `GET` | `/api/grievances/{grievance_id}/evidence` | `officer`, `admin`, `developer` | Read-only RAG top-3 retrieval, evidence verdict, SLA delay reason, priority breakdown. |
| `POST` | `/api/grievances/{grievance_id}/vote` | `citizen`, `officer`, `admin` | Increments `vote_count` on non-sensitive live tickets (`403` on sensitive/protected). |
| `POST` | `/api/intake` | `citizen`, `officer`, `admin`, `developer` | Analyzes text or `audio_base64` into a structured draft (no DB write). |
| `POST` | `/api/voice/cleanup` | `citizen`, `officer`, `admin`, `developer` | Cleans speech recognition typos in MR/HI/EN without adding facts. |
| `POST` | `/api/grievances` | `citizen` only | Runs full 10-step agent pipeline (or repeat/reminder check) and saves `LiveGrievance`. |
| `PATCH` | `/api/grievances/{grievance_id}/assign` | `officer`, `admin` | Reassigns department, recalculates SLA risk, logs timeline + `HUMAN_OFFICER` audit. |
| `PATCH` | `/api/grievances/{grievance_id}/status` | `citizen`, `officer`, `admin` | Citizen confirm/dispute reopen, OR officer status update / `Proposed Resolved` (72h timer). |
| `POST` | `/api/grievances/{grievance_id}/expire-sla` | `developer`, `admin` | Demo helper: shifts `submission_date` & `sla_due_date` into the past to test overdue flows. |
| `POST` | `/api/grievances/{grievance_id}/confirm-group` | `officer`, `admin` | Links ticket to `incident_group_id` without merging or deleting any record. |
| `POST` | `/api/work-orders` | `officer`, `admin` | Mock work-order dispatcher logging `DISPATCH_MOCK_WEBHOOK` to `audit_logs`. |
| `GET` | `/api/sla/risk/{grievance_id}` | `citizen`, `officer`, `admin`, `developer` | Returns live empirical SLA delay risk, tier, elapsed ratio, and historical sample IDs. |
| `POST` | `/api/sla/premortem/{grievance_id}` | `officer`, `admin`, `developer` | Generates/returns cached 2-sentence Pre-Mortem explanation (generic on sensitive tickets). |
| `POST` | `/api/sla/run-scheduler` | `officer`, `admin` | Manually triggers an immediate `evaluate_and_escalate_live_tickets` sweep. |
| `GET` | `/api/sla/backtest` | `officer`, `admin`, `developer` | Runs 75/25 chronological backtest on resolved synthetic history and returns metrics + baselines. |
| `GET` | `/api/audit-logs` | `officer`, `admin`, `developer` | Lists chronological `AuditLog` entries (redacts PII on protected tickets for `developer`). |
| `GET` | `/api/admin/officers` | `admin` only | Lists all officer accounts from SQLite `users`. |
| `POST` | `/api/admin/officers` | `admin` only | Creates new officer account with PBKDF2-hashed password. |
| `PATCH` | `/api/admin/officers/{user_id}` | `admin` only | Updates officer name, department, phone, or username. |
| `POST` | `/api/admin/officers/{user_id}/reset-password` | `admin` only | Resets an officer's password and revokes their active sessions. |
| `PATCH` | `/api/admin/officers/{user_id}/status` | `admin` only | Enables or disables an officer account (`is_active`). |
| `GET` | `/api/dev/system` | `developer` only | Returns live table counts, ChromaDB vector count, embedder mode, and `.env` boolean flags. |
| `POST` | `/api/dev/reset-db` | `developer` only | Demo tool: deletes live tickets, reminders, audit/webhook/notification logs while preserving users. |
| `GET` | `/api/reports/weekly` | `officer`, `admin` | Generates and downloads weekly district summary PDF via ReportLab. |

### Feature Routers (`actions_router.py`, `chatbot_routes.py`, `performance_router.py`, `timeline_routes.py`, `mcp_routes.py`)

| Method | Path | Who Can Call It | What It Does |
|---|---|---|---|
| `POST` | `/api/actions/execute/{grievance_id}` | `officer`, `admin`, `developer` | Runs Feature 06 assignment + webhook + simulated WhatsApp/Email for a ticket. |
| `POST` | `/api/actions/escalate-sla` | `officer`, `admin`, `developer` | Dispatches escalation webhooks and alerts for open tickets flagged with `sla_breach_risk`. |
| `GET` | `/api/actions/webhooks` | `officer`, `admin`, `developer` | Lists `ActionWebhookLog` rows (redacts payload JSON on protected cases for `developer`). |
| `GET` | `/api/actions/notifications` | `officer`, `admin`, `developer` | Lists `ActionNotificationLog` rows (redacts body/address on protected cases for `developer`). |
| `POST` | `/api/chatbot/message` | `citizen` only | Runs one multi-turn chatbot conversation step in MR/HI/EN; persists `ChatSession`. |
| `GET` | `/api/chatbot/session/{session_id}` | `citizen`, `officer`, `admin` | Retrieves stored chat state & messages (citizens scoped to own sessions). |
| `POST` | `/api/chatbot/confirm` | `citizen` only | Validates location fields (`400` if missing) and registers confirmed draft via full pipeline. |
| `GET` | `/api/performance/officers` | `citizen`, `officer`, `admin`, `developer` | Returns department resolution rates, averages, and SLA breach counts (`compute_department_metrics`). |
| `GET` | `/api/performance/leaderboard` | `citizen`, `officer`, `admin`, `developer` | Ranks departments by resolution rate and fastest average resolution days. |
| `GET` | `/api/complaints/{id}/timeline` *(alias `/api/grievances/{id}/timeline`)* | `citizen`, `officer`, `admin`, `developer` | Returns chronological `ComplaintStatusHistory` milestones (scoped by role/owner/dept). |
| `POST` | `/api/complaints/{id}/timeline` *(alias `/api/grievances/{id}/timeline`)* | `officer`, `admin` | Adds a new lifecycle stage/milestone note and logs audit event. |
| `GET` | `/api/complaints/{id}/receipt` *(alias `/api/grievances/{id}/receipt`)* | `citizen`, `officer`, `admin`, `developer` | Returns JSON receipt + embedded SVG vector QR code (masks protected for `developer` -> `403`). |
| `GET` | `/api/complaints/{id}/receipt/pdf` *(alias `/api/grievances/{id}/receipt/pdf`)* | `citizen`, `officer`, `admin`, `developer` | Downloads formal A4 ReportLab PDF acknowledgment receipt with QR code. |
| `POST` | `/api/mcp/search-similar` | **NONE (Unprotected)** | Calls `rag_agent.retrieve_similar_cases` against 800 history vectors. |
| `POST` | `/api/mcp/check-duplicate` | **NONE (Unprotected)** | Runs 9-stage duplicate matching pipeline for a text + taluka. |
| `GET` | `/api/mcp/cluster-report` | `officer`, `admin`, `developer`, or `MCP_SERVICE_TOKEN` | Returns active non-sensitive duplicate clusters with language tags (scoped by officer dept). |
| `GET` | `/api/mcp/cluster-members/{group_id}` | `officer`, `admin`, `developer`, or `MCP_SERVICE_TOKEN` | Returns member tickets for one non-sensitive cluster with coordinates and details. |
| `GET` | `/api/mcp/complaints/{id}/timeline` | **NONE (Unprotected)** | Returns public citizen timeline for any non-sensitive ticket ID (masks `CITIZEN` author name). |
| `GET` | `/api/mcp/complaints/{id}/tracking` | **NONE (Unprotected)** | Returns masked receipt metadata + timeline for any non-sensitive ticket ID. |
| `POST` | `/api/mcp/validate-complaint` | **NONE (Unprotected)** | Checks whether draft fields (`category`, `taluka`, `locality`, `description`, `contact`) are complete. |
| `POST` | `/api/mcp/register-complaint` | `citizen`, `officer`, `admin`, or `MCP_SERVICE_TOKEN` | Registers a confirmed complaint into the unified grievance pipeline. |

---

## 20. How to Run Everything from Zero (Windows PowerShell)

1. **Create & activate Python virtual environment + install backend dependencies:**
   ```powershell
   cd backend
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   *(Note: if you prefer not using a `.venv`, global `python` with `pip install -r requirements.txt` also works — just run `python -m uvicorn main:app ...` instead of `.venv\Scripts\uvicorn`.)*

2. **Configure `backend/.env`:** Copy `backend/.env.example` to `backend/.env`. At minimum set `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, `DEV_USERNAME`, `DEV_PASSWORD_HASH`, `DEMO_CITIZEN_PASSWORD`, `DEMO_OFFICER_PASSWORD` (generating hashes via):
   ```powershell
   cd ..
   python -c "import getpass, sys; sys.path.insert(0, 'backend'); from auth import hash_password; print(hash_password(getpass.getpass('Password: ')))"
   ```
   Add `GEMINI_API_KEY` if online LLM extraction is desired (leaves work offline too if omitted).

3. **Build the Frontend (and install frontend libraries):**
   ```powershell
   cd frontend
   npm install
   npm run build
   ```
   *(Building creates `frontend/dist/`, which FastAPI serves directly at `http://localhost:8000`!)*

4. **Seed Demo Citizen & Officer Accounts (once):**
   ```powershell
   cd ..
   python backend/seed_demo.py
   ```

5. **Run Backend (+ Served Production UI):**
   ```powershell
   cd backend
   python -m uvicorn main:app --host 0.0.0.0 --port 8000
   ```
   *(Or on Windows with a `.venv`, double-click `start.bat`.)*  
   **URLs to open:**
   - **Full Portal (served by FastAPI):** `http://localhost:8000`
   - **Interactive API Docs (Swagger UI):** `http://localhost:8000/docs`
   - **Frontend Hot-Reload Dev Mode (optional, in a 2nd terminal):** `cd frontend; npm run dev` -> opens `http://localhost:5173` (which proxies `/api/*` to `http://127.0.0.1:8000`).

6. **Optional — Build MCP Server & Run Tests:**
   - MCP Server: `cd mcp-server; npm install; npm run build` (runs via stdio `node dist/index.js`).
   - Pytest Suite: `cd backend; python -m pytest tests/ --tb=short -q` (never touches `grievance.db`).
   - Quick Script Smoke Check: `cd backend; python verify_backend.py`.

---

## 21. REAL vs SIMULATED Audit Table

| Feature | Status | Honest Reality in the Codebase |
|---|---|---|
| **Role-Based Auth & PBKDF2 Lockouts** | **REAL** | Real 200k-iteration PBKDF2 hashes, SHA-256 sessions in SQLite, 5-attempt lockout (`429`), strict RBAC isolation. |
| **Dynamic CSV Policy & Sensitive Gates** | **REAL** | Reads `data/*.csv` on startup; `0.85` confidence hold, 4-signal `SensitivityGuard`, `[REDACTED_*]` PII masking, and null GPS/photos are real. |
| **RAG Precedent Search (ChromaDB + FastEmbed)** | **REAL** (Data is **Synthetic**) | Vector search runs locally on real 384d embeddings (`~28 ms`) — **but** the 800 records inside `mock_grievance_history.csv` are synthetic demo records. |
| **Multilingual Voice-to-Text (`mr`/`hi`/`en`)** | **PARTIAL** | Browser dictation uses real Chrome/Edge `SpeechRecognition` + Gemini transcript cleanup (`POST /api/voice/cleanup`), **not** working on non-Chromium browsers; raw `audio_base64` API works via Gemini, though no frontend audio upload UI exists. |
| **9-Stage Duplicate Grouping** | **REAL** | Real 9-stage matcher with `72h` window, landmark anti-conflict rules, and non-destructive `INC-*` grouping (`~8 ms`). |
| **Predictive SLA Engine & Backtest** | **REAL** Method / **Synthetic** Data | Real chronological zero-leakage math (`372` train / `124` test, `75.0%` precision, `30.0%` recall, `2.04d` lead time) validating methodology on synthetic mock dates. |
| **Pre-Mortem Advisories** | **REAL** | Gemini or template-grounded 2-sentence warnings validated strictly against computed risk numbers. |
| **Autonomous DB Assignment & Timeline/Receipts** | **REAL** | Actually updates `LiveGrievance`, logs `ComplaintStatusHistory`, and generates ReportLab QR SVG/PDFs. |
| **WhatsApp & Email Notifications** | **SIMULATED** | Saved as `"SIMULATED_DELIVERED"` rows in `action_notification_logs` (`ActionCenter.jsx`); zero Twilio/WhatsApp Business/SMTP integration exists. |
| **Department Work-Order Webhooks** | **SIMULATED** (Live-ready via `.env`) | Uses `"SIMULATED_MOCK"` (`mock://district-workflows/...`) unless `EXTERNAL_WEBHOOK_URL` is configured in `.env`. |
| **Audit Logs (`audit_logs`)** | **PARTIAL** | Real SQLite log records distinguishing `AI_SYSTEM` vs `HUMAN_OFFICER` vs `CITIZEN`, **but** deterministic/human rows inherit Gemini model names if `model=` is omitted. |
| **LangSmith Tracing** | **REAL** (Optional / Key-Dependent) | Works via `langsmith.trace` with PII redaction when enabled; degrades cleanly to a no-op when disabled/offline. (`Langfuse` env keys are unused.) |

---

## 22. Known Limitations & Bugs Found in Audit

1. **Concurrency ID Race (`500 IntegrityError`):** `create_grievance_internal` (`main.py:673-682`) computes `GRV-LIVE-{max_num + 1}` without locking. Running 5 concurrent ticket submissions crashes multiple threads with `sqlite3.IntegrityError: UNIQUE constraint failed: live_grievances.grievance_id`.
2. **5 Unprotected MCP Endpoints:** `mcp_routes.py` routes `/search-similar`, `/check-duplicate`, `/complaints/{id}/timeline`, `/complaints/{id}/tracking`, and `/validate-complaint` lack `Depends(require_roles_or_mcp_service...)`, letting unauthenticated callers enumerate ticket tracking/timelines.
3. **Gemini Quota (`429`) Latency & Non-Deterministic Priority (`59/60` Pytest):** Default `gemini-3.5-flash-lite` hits `15 RPM` free-tier limits (`~19.96s` slow responses on chained calls). During live pytest (`test_api_flows_and_auth.py`), LLM fallback scored `'my cow ate a rocket'` urgency as `HIGH`, failing `test_part3_4_vague_and_cow_rocket_held_medium_no_sla_alarm` (`59 passed, 1 failed` out of `60`).
4. **Chatbot Silently Defaults Missing Taluka to `"Nanded"`:** If a citizen provides a street/landmark without specifying taluka, `chatbot_agent.py:236` silently fills `"Nanded"` and enables submission.
5. **Audit Log Model / Confidence Leakage:** `AuditLogger.log` (`audit_logger.py:27`) falls back to `get_gemini_model()`, logging `"gemini-2.5-flash"` / `"gemini-3.5-flash-lite"` + `confidence=None` onto deterministic rules (`SLA_PREDICTION`, `PRIORITY_SCORE`) and even `HUMAN_OFFICER` rows.
6. **Notification & Scheduler Log Discrepancies:** Reassignment (`assign_grievance`) and 72h auto-close (`_auto_close_expired_confirmations`) do not call `ActionAgent.send_status_notifications`; the 15-min SLA scheduler logs into `audit_logs` rather than `action_webhook_logs` / `action_notification_logs`.
7. **Frontend / UI Polish Bugs:** `SLABacktestProof.jsx:68` reads wrong key `fallback_level_distribution_test_set` (backend sends `test_fallback_level_distribution`); `CommunityFeed.jsx` & `CitizenPortal.jsx` contain leftover `"Nashik"` strings; `/api/grievances/community-feed` keeps `citizen_name`; Chrome-only voice dictation; no `taluka x category` supervisor bottleneck matrix; no automated frontend test suite.
8. **3x Redundant Embedder Startup Load & Empty-Categories Risk:** `RAGDuplicateAgent` + MiniLM-L12 initialize 3 separate times (`main.py`, `mcp_routes.py`, `chatbot_routes.py`), and an empty `categories` DB table crashes `ChatbotAgent` (`IndexError` at line 210).

---

## 23. Glossary of Technical Terms

- **API (Application Programming Interface):** A menu of structured URLs (`endpoints`) allowing one program (like React in the browser) to ask another program (FastAPI on the backend) for data or actions.
- **Async Scheduler:** A background timer (`asyncio.sleep(900)`) that wakes up automatically every 15 minutes without freezing user web requests.
- **Audit Log:** A permanent, tamper-evident diary (`audit_logs` table) recording *who* acted (`AI_SYSTEM`, `HUMAN_OFFICER`, `CITIZEN`), *when*, and *why*.
- **Base64:** A way to encode binary files (like photos or `.webm` audio) as ordinary plain-text letters inside JSON messages.
- **Bearer Token:** A random login ticket (`Authorization: Bearer <token>`) sent with every API request so the server knows who you are.
- **ChromaDB:** Our local vector search database saved inside `backend/chroma_db/` that finds similar past complaints fast.
- **Confusion Matrix (`TP`, `FP`, `TN`, `FN`):** A 2×2 scorecard showing True Positives (warned & breached), False Positives (false alarms), True Negatives (safe & quiet), and False Negatives (missed breaches).
- **CORS (`Cross-Origin Resource Sharing`):** Browser security rules controlling which websites can talk to our backend URL (`allow_origins=["*"]` in `main.py`).
- **Endpoint:** One specific URL path + HTTP action (`GET`, `POST`, `PATCH`) like `POST /api/grievances`.
- **Embedding:** A list of numbers (e.g., `384` numbers from MiniLM) capturing a sentence's meaning so similar Marathi, Hindi, and English texts get nearby numbers.
- **Heuristic Fallback:** Smart deterministic Python rules (keywords + regex) that take over seamlessly when Gemini AI is offline or rate-limited.
- **JSON:** Simple `{"key": "value"}` text format used to pass data between React, FastAPI, Gemini, and SQLite.
- **ORM (`SQLAlchemy`):** A Python tool that lets us query database rows using clean Python classes (`LiveGrievance`) instead of writing repetitive SQL strings.
- **PBKDF2 & Salt:** A slow, secure password scrambler (`200,000` rounds + random bytes) so stolen databases never reveal real passwords.
- **PII Masking:** Hiding names, phones, emails, Aadhaar numbers, and home streets (`[ANONYMOUS_CITIZEN]`, `[REDACTED_PHONE]`) before sharing sensitive records.
- **Policy Gate:** Our deterministic safety checkpoint (`PolicyGateAgent`) enforcing human review before any risky AI shortcut happens.
- **Precision vs. Recall:** **Precision (`75.0%`)** = *"When we sound an alarm, how often is a breach actually coming?"* **Recall (`30.0%`)** = *"Out of all real future breaches, how many did we catch on Day 0 before any time elapsed?"*
- **Pre-Mortem:** A short 2-sentence explanation generated *before* a deadline fails explaining why history shows this category is risky.
- **Race Condition:** A bug where two users hit the exact same code at the exact same millisecond (causing two requests to claim `GRV-LIVE-0004` at once).
- **RAG:** Searching real past records first ("open-book lookup") so the system relies on verified evidence rather than guessing.
- **RBAC:** Checking role permissions (`citizen`, `officer`, `admin`, `developer`) before letting anyone view or change a route.
- **SLA:** The target resolution deadline (in days) defined per category in `grievance_category_master.csv`.
- **Vector Search / Cosine Similarity:** Measuring the angle between two embedding lists (`0.0` unrelated to `1.0` identical meaning).
- **Webhook:** An automated HTTP JSON push sent to notify another system (`ActionAgent.dispatch_department_webhook`).

---

## 24. 20 Judge Viva Questions & Short, Accurate Answers

1. **Q: Why use FastAPI + SQLite instead of heavy enterprise tools?**  
   **A:** Zero external setup — FastAPI gives fast typed APIs (`uvicorn`), and SQLite + ChromaDB run in local files on one laptop with full relational & vector power.
2. **Q: Why load rules from CSVs instead of putting `if/else` categories in code?**  
   **A:** Judges or district admins can swap `grievance_category_master.csv` or `department_directory.csv` without editing code; `ingestion.py` reloads rules dynamically on startup.
3. **Q: Does Gemini have direct access to your database or auto-close sensitive complaints?**  
   **A:** Never. Gemini only extracts drafts, cleans voice text, writes Pre-Mortems, or translates; `PolicyGateAgent` + `main.py` (`ai_auto_closed=False`) block all sensitive/low-confidence (`<0.85`) auto-closures.
4. **Q: What happens if a citizen uses a regional word for bribery like `"rishwat"` or `"laach"` and picks the wrong category?**  
   **A:** `sensitivity_guard.has_bribery_signal` catches multilingual & Romanized terms (`rishwat`, `laach`, `लाच`, `रिश्वत`) and `resolve_corruption_category` overrides routing to `C026` (`D016`, sensitive + masked), verified in unseen stress tests.
5. **Q: How does RAG work without burning Gemini API quota on 800 rows?**  
   **A:** We embed the 800 history records locally on CPU using FastEmbed ONNX (`paraphrase-multilingual-MiniLM-L12-v2`, `384d`) stored inside `backend/chroma_db` — zero Gemini calls needed per search (`~28 ms`).
6. **Q: Why do you say RAG is "evidence only"?**  
   **A:** Top-3 matches compute an evidence `verdict` (`STRONG`, `WEAK`, `NO_PRECEDENT`); `WEAK` or `NO_PRECEDENT` forces human review and caps initial priority, but RAG alone never rejects or closes any ticket.
7. **Q: How do you prevent two different problems in the same taluka from wrongly merging?**  
   **A:** `IncidentMatchingPipeline` hard-rejects conflicting categories (Stage 3), conflicting landmarks/localities (Stage 4), and `>72h` gaps (Stage 6), checks cluster consistency against the lead ticket (Stage 8), and caps taluka-only matches at `0.55` (below the `0.78` auto-group threshold).
8. **Q: When duplicate tickets are grouped, do you delete the citizen's ticket?**  
   **A:** No — every citizen keeps their own unique `grievance_id`; we only link a shared `incident_group_id` (`INC-GRV-LIVE-XXXX`).
9. **Q: What is the difference between a Duplicate (different citizens) and a Repeat (same citizen)?**  
   **A:** Duplicates from different people get grouped under `INC-*`. A repeat from the *same* citizen (`citizen_user_id` or `citizen_contact_hash`) returns HTTP `200` on their existing open ticket — and if the SLA has passed, adds a `Reminder` + `+1` urgency star (`max 1/24h`).
10. **Q: What happens at 3 stars and 5 stars on repeats or disputes?**  
    **A:** At `3` stars, `_bump_priority_one_level` raises priority automatically; at `5` stars, `sla_breach_risk=True` triggers `_notify_supervisor_five_stars` (`SLA_ESCALATION`).
11. **Q: How does your citizen confirmation & dispute loop stop unfair officer closures?**  
    **A:** When an officer clicks Resolve, status becomes `"Proposed Resolved"`, starting a 72h clock. The citizen can confirm or click `"Not fixed"`, which reopens `"Reopened - Dispute Under Review"`, forces `HUMAN_REVIEW_REQUIRED`, adds a star, and computes a fresh SLA.
12. **Q: How did you avoid cheating ("data leakage") in your SLA backtest?**  
    **A:** `SLAPredictor.run_backtest` excludes open cases, sorts `496` resolved cases strictly by `submission_date`, fits lookup rates & percentile cutoffs on the oldest `75%` (`372` cases), and tests the newest `25%` (`124` cases) at Day 0 (`u=0`).
13. **Q: Why is recall only 30.0% in that backtest?**  
    **A:** Because Day-0 scoring happens at creation time (`u=0`) with zero elapsed duration yet. It prioritizes **low false-alarm precision (`75.0%` on Red/Orange alerts, `84.2%` actual breach rate in Red tier)** while the quadratic aging curve `R_base + (1 - R_base)*u^2` catches remaining tickets as time passes.
14. **Q: What breaks if internet dies during our live demo?**  
    **A:** Almost nothing for core flow: `IntakeAgent` drops to `_heuristic_intake` (`307 ms` verified), `ChromaDB + FastEmbed` stay 100% local, `PolicyGate` + `PriorityScorer` + `SLAPredictor` run deterministically, Pre-Mortem uses templates, and LangSmith failures are silently ignored. Only Gemini voice-audio transcription and Chrome `SpeechRecognition` need internet.
15. **Q: What happens if a citizen clicks "Analyze" with voice in Firefox or Safari?**  
    **A:** Right now voice dictation uses `window.SpeechRecognition || webkitSpeechRecognition`, so non-Chromium browsers show a clear notice and ask the user to type (an audio upload fallback via `MediaRecorder` -> `/api/intake` is a noted Round 2 improvement).
16. **Q: How do you guarantee sensitive complaints don't leak to developers, maps, feeds, or LangSmith?**  
    **A:** Protected tickets strip GPS & photos (`None`) in SQLite, redact text/names/phones via regex, mark LangSmith traces sensitive so `_SENSITIVE_STRIP_KEYS` are removed pre-export, exclude them from `HotspotMap` & `CommunityFeed`, return masked fields for `developer`, and block sensitive MCP routes (`403`).
17. **Q: Are your WhatsApp messages and work-order webhooks actually sending real messages?**  
    **A:** Honestly no — by default both are simulated (`"SIMULATED_DELIVERED"` rows in `action_notification_logs` and `"SIMULATED_MOCK"` in `action_webhook_logs` / `audit_logs`) so judges see exact payloads without paid third-party keys. Setting `EXTERNAL_WEBHOOK_URL` switches webhooks to live HTTP via `httpx.post`.
18. **Q: What does the TypeScript MCP Server add if you already have REST APIs?**  
    **A:** It wraps 8 FastAPI endpoints (`search`, `check-duplicate`, `cluster-report`, `cluster-members`, `validate`, `register`, `timeline`, `tracking`) into standard Model Context Protocol tools over stdio so external AI agents can use SamadhanAI safely without raw DB credentials.
19. **Q: How are Admin & Developer logins handled differently from Citizens & Officers?**  
    **A:** Citizens and Officers are stored in SQLite `users` (`PBKDF2` hashes + phone normalization); Admin and Developer accounts are checked via constant-time `hmac.compare_digest` against hashed credentials in `backend/.env`. All 4 roles share SHA-256 `AuthSession` tokens and 5-attempt lockouts (`429`).
20. **Q: Why does one screenshot say 39 tests while the PPT mentions 60?**  
    **A:** Commit `fd941c` originally had 39 tests; later commits added 12 API/auth tests (`de3dab5`) and 9 multilingual/guard tests (`9825549`), totaling `60` collected tests. In our latest live verification, `59` pass and `1` test (`test_part3_4_vague_and_cow_rocket_held_medium_no_sla_alarm`) failed due to Gemini returning `HIGH` priority under `429` model fallback.
