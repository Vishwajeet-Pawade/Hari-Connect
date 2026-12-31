# Officer Portal Flow & Real Backend Behaviour

Documented from `backend/main.py` and `frontend/src/ui2/OfficerApp2.jsx` before refactoring the officer UI.

## 1. Exact Status Strings in Backend
- `Pending Review` — routed for human officer review (`HUMAN_REVIEW_REQUIRED` / sensitive / low confidence).
- `In Progress` — active complaint assigned to a department officer (default for new non-sensitive complaints after removing AI auto-resolution).
- `Proposed Resolved` — officer marked as fixed awaiting citizen confirmation / 72h window.
- `Resolved - awaiting citizen confirmation` — legacy awaiting confirmation state.
- `Resolved` / `Closed` — resolved grievance.
- `Reopened - Dispute Under Review` / `Reopened` — citizen disputed/reopened an unresolved complaint.

## 2. Ticket Fields Used
- `grievance_id` (unique tracking ID, e.g., `GRV-LIVE-0006`)
- `status`, `priority` (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`), `priority_score`
- `department_id`, `category`, `subcategory`
- `broad_location_taluka`, `broad_location_locality`
- `complaint_text`, `english_translation`
- `sensitive`, `identity_hiding`, `citizen_name`, `citizen_phone`
- `sla_due_date`, `resolution_date`, `awaiting_confirmation_since`
- `dispute_count`, `stars`, `repeat_count`, `incident_group_id`

## 3. Dispute / Status Endpoint
- `PATCH /api/grievances/{id}/status`
  - Accepts `{ status, actor, resolution_text?, dispute_reason? }`.
  - When `actor` includes `CITIZEN` and status is `Reopened` / disputed, the ticket returns to unresolved/reopened state and increments dispute/reopen tracking.
  - When `actor` is `HUMAN_OFFICER` and status is `Resolved`, the ticket transitions to `Proposed Resolved` / `Resolved`.

## 4. Alerts Source & Proposal for Persistent Cross-Device Alerts
- **Current frontend source:** `GET /api/grievances` (polled every 30s while visible + on focus + Refresh). Reopened alerts are derived by comparing each ticket's `status` and `dispute_count` against the officer's last-seen map in `localStorage`.
## 5. Backend Proposal: Enforce Action Rules Server-Side (NOT IMPLEMENTED — Awaiting Approval)
To prevent direct API calls from bypassing frontend rules in `PATCH /api/grievances/{id}/status` and `PATCH /api/grievances/{id}/assign`:

- **Rule:** For `officer` and `admin` callers, if the ticket's current status is in `("Proposed Resolved", "Resolved", "Resolved - awaiting citizen confirmation", "Closed")`, reject reassignment and resolution updates with **HTTP `409 Conflict`** and message: `"This complaint is already resolved or awaiting citizen confirmation. It can only be updated if the citizen reopens it."`
- **Citizen callers** confirming or disputing/reopening remain allowed.
- **Minimal diff sketch (`backend/main.py`):**
  ```python
  LOCKED_STATUSES = {"proposed resolved", "resolved", "resolved - awaiting citizen confirmation", "closed"}
  if actor_role in ("officer", "admin") and (ticket.status or "").strip().lower() in LOCKED_STATUSES:
      raise HTTPException(status_code=409, detail="This complaint is already resolved or awaiting citizen confirmation. It can only be updated if the citizen reopens it.")
  ```
- **Risk to existing tests:** Any pytest that updates a resolved ticket as an officer without reopening it first would need to either reopen first or run on an open ticket.
- **New tests to add:** (1) officer PATCH resolve on `Resolved` → `409`, (2) officer PATCH assign on `Proposed Resolved` → `409`, (3) citizen dispute on `Proposed Resolved` → `200`.
