# Extension 3 (Linked Tasks & Transfer Loop Stop) — Audit

## Scope Audited
- `backend/linked_tasks.py`
- `backend/linked_tasks_router.py`
- `backend/tests/test_e3_linked_tasks.py`
- `backend/access.py`
- `backend/main.py` (`GET /api/grievances`, `PATCH /api/grievances/{id}/status`)
- `frontend/src/ui2/OfficerApp2.jsx`

## What Exists & Can Be Kept
- Safe `CREATE TABLE IF NOT EXISTS` bootstrap for linked task tables.
- `GET /api/grievances/{id}/tasks`, `POST /api/grievances/{id}/tasks`, `GET /api/tasks/department/{dept_id}` route structure.
- Basic `MIX` badge pill in `OfficerApp2.jsx` Queue table.
- Real seeded senior officer accounts in DB:
  - `demo_senior` (from `backend/seed_demo.py`, role `senior`)
  - `senior_nanded` (from `backend/seed_explore.py`, role `senior`, name `Senior District Officer`)

## Defects Found Against the Requirement
1. **Queue / Visibility Bug (`backend/access.py` & `backend/main.py`):**
   - `filter_tickets_for_user()` in `backend/access.py` only filters on `LiveGrievance.department_id == user.department_id` (plus `escalation_level == 'OFFICER'`). It does not include tickets where the officer owns or has ever held a task in `grievance_tasks` / `task_transfers`.
   - `ensure_ticket_access()` queries `list_tasks_for_grievance()` in a separate `SessionLocal()`, ignoring past holders in `task_transfers`.
   - No single shared `officer_can_see(ticket, user, db)` helper is used across list, detail, evidence, timeline, receipt, status, assign, and MCP routes.
2. **Wrong Data Model (`backend/linked_tasks.py`):**
   - `grievance_tasks` lacks `task_id`, `category_id`, `department_id`, `owner_user_id`, `owner_name`, `due_date`, `policy_version`, `started_at`, `completed_at`, `completed_by`, `completion_note`, `progress_marker`, and `UNIQUE(grievance_id, category_id)`.
   - Single `depends_on_id` column cannot model a general DAG (no `grievance_task_dependencies` table, no cycle detection).
   - No `task_transfers` table with `progress_marker_at_transfer` and `outcome` (`ACCEPTED` / `LOOP_STOPPED`).
3. **Hardcoded Departments & Wrong SLA-Ordered Chain:**
   - `auto_create_linked_tasks()` hardcodes 8 department IDs (`D001`–`D016`), keywords, and SLA days instead of reading `categories`, `departments`, active E1 policy (`policy_engine.py` if present), and `data/task_dependency_rules.csv`.
   - It sorts by SLA descending and chains everything sequentially, which wrongly makes parallel tasks (e.g. Electricity streetlight inspection) wait on Water.
   - Deadline is computed from `datetime.now()` instead of the **original** `grievance.submission_date`.
4. **Incomplete Lifecycle & Missing Auth:**
   - `linked_tasks_router.py` endpoints lack `Depends(require_roles(...))` and department ownership checks.
   - Missing `PATCH /api/tasks/{task_id}/start` and `PATCH /api/tasks/{task_id}/complete` (with required `completion_note`).
   - Does not notify the owner via notification row + in-app alert + `MIX_TASK_READY` audit log on unblock.
   - Completing all tasks moves parent directly to `Resolved` instead of `Proposed Resolved` (citizen confirm/dispute flow).
5. **Broken Transfer Loop Detection:**
   - Uses caller-supplied `changed: bool` instead of a computed `progress_marker` hash.
   - Assigns fake label `"SENIOR_SUPERVISOR"` instead of the real seeded `senior` user account.
   - Does not catch 3 consecutive unchanged transfers across `A -> B -> C`.
   - Does not lock further transfers until the senior officer reassigns with a note.
6. **Existing E3 Tests (`backend/tests/test_e3_linked_tasks.py`):**
   - Tests assert the old wrong SLA-chained behaviour and `"SENIOR_SUPERVISOR"` string; they must be replaced with tests covering the DAG rules, parallel execution, `progress_marker` loop stop, real senior officer assignment, and `Proposed Resolved` parent transition.

## Plan
1. **Step 0b/0c:** Reproduce Queue visibility bug with an isolated SQLite test, add centralized `officer_can_see()` in `backend/access.py`, wire into `filter_tickets_for_user` and `ensure_ticket_access`.
2. **Step 1:** Create `data/task_dependency_rules.csv`, new schema (`grievance_tasks`, `grievance_task_dependencies`, `task_transfers`) + `plan_tasks()` reading active policy/DB.
3. **Step 2:** Implement `start`, `complete`, `add task`, close gate (`Proposed Resolved`), `MIX_TASK_READY` notifications with idempotency and RBAC.
4. **Step 3:** Implement `progress_marker`-based loop detection (`A -> B -> A` and 3 consecutive unchanged transfers) assigning real seeded `senior` officer.
5. **Step 4:** Implement `detect_issues()` with deterministic EN/MR/HI/romanized fallback + optional Gemini structured output bounded to active `category_ids`.
6. **Step 5:** Update `OfficerApp2.jsx` and `CitizenApp2.jsx` (Queue pill + filter, Linked tasks table & DAG diagram, Start/Complete/Transfer controls, loop-stopped banner, citizen plain-word progress).
7. **Step 6:** Create `scripts/seed_e3_demo.py`, run tests and frontend build, report exact outputs.
