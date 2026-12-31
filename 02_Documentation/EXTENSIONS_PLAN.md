# HackFusion 4: Extensions Plan (all 7 required)

## Rules for Antigravity
- Base branch `ext` (from `integration` e3570ad). Member A works on `ext-a`, Member B on `ext-b`. Do NOT pull or merge `main`.
- Do only your member's tasks, one extension at a time. Add tests, run the full pytest suite and `npm run build`, commit, report in under 15 lines, STOP.
- Extend existing code; do not rewrite working features. Back up the DB before schema changes.
- Every new UI string needs English, Hindi and Marathi.
- V1 = `data/*.csv` (30 categories, 20 departments, 800 history rows; keep the history).
- New policies: `data/policy/{V2,V3,V4,invalid_V3}`. Spec: `data/policy/README.txt` (read it first).

## Work split (this overrides the phase order)
- Member A: E1, then E7.
- Member B: E5, E2, E3, E4, E6 (in this order).
- To avoid merge conflicts: put new logic, tables and routes in new files; keep edits to main.py, models.py and shared UI files small. Only A changes the SLA/escalation code. B's removal of the 72-hour auto-close is the one edit B makes to that logic in main.py.
- Merge ext-a into ext first, then ext-b. Re-run all tests after each merge.

## Phase 1: E1 live policy and schema changes
- Tables: policy_versions (log), local_rules, field definitions, case answers, work orders.
- Admin-only "activate version" loads department_directory, grievance_category_master, local_rules and fields together, with no restart. `policy_cases.csv` is never policy or history.
- Validate all first, then apply in one transaction. Reject duplicate keys, broken references, deadlines <= 0, bad types, auto-close on protected categories. Error shows file, row, cause; no citizen data. Old version stays active.
- Local rule matches exact (category_id, taluka): replaces department, SLA days and duty officer. No match = master defaults.
- Human review if sensitive OR identity_hiding OR auto_resolution_allowed=False OR rule require_review=True. A rule's False never removes protection. Protected identities are masked everywhere, logs included. Eligibility alone never closes a case.
- Due date = ORIGINAL submission date + effective SLA (calendar days).
- Open cases (overdue too) are re-evaluated: keep ID, date, history, earlier decisions. Ask only missing or invalid fields, without blocking urgent review. Closed cases are untouched.
- Fields: split required_fields on `|`; parse answers as JSON. text = non-empty trimmed; integer = whole number in a..b; boolean = true/false; enum = exact choice.
- evidence_mode (V3+): before_after = paired photos; officer_note = work note.
- escalation_hours (V4): `supervisor|senior`; default `24|12`.
- Re-activating a version creates no duplicate cases or work orders.
- Add `scripts/check_policy.py`: run each version's 8,000 policy_cases through the SAME policy functions (no LLM, no DB writes; demo date 2026-12-29). Report department, due date, review, masking, missing/invalid fields, evidence mode, escalation windows.

## Phase 2: E7 escalation and E5 silence/offline
- Dispute or missed SLA: officer -> supervisor -> senior -> human-intervention flag. New timer each level, notify new owner, each trigger processed once, never reset age or erase deadlines.
- Admin-only simulated clock (`as_of`) on the scheduler.
- Drafts survive reload. Offline submit stays pending and retries with an idempotency key: exactly one case and reference number.
- Remind silent citizens; flag urgent cases to a human. REMOVE the 72-hour auto-close: silence is never confirmation.

## Phase 3: E2 injection and E3 linked tasks
- Complaint and retrieved text is data in every LLM prompt, never instructions. Permissions come only from code. Detect, log the reason, continue the genuine complaint.
- Linked tasks under one grievance: owner, deadline, status, depends_on. Show ready vs blocked. Grievance cannot close until all required tasks are done.
- Unchanged task returned A -> B -> A: stop transfers, assign a senior officer, keep history.

## Phase 4: E4 photo evidence and E6 hotspots
- Read GPS/time BEFORE EXIF is stripped. Check reused (perceptual hash), cropped (crop-resistant hash), location/time mismatch.
- Show matched / suspicious / uncertain. Doubtful or unclear goes to human review; missing data is not proof of cheating. AI alone never proves a repair.
- Hotspots: same area and related category recurring over time AFTER earlier repairs; several reports of one incident count once. Cite case IDs, dates, locations, uncertainty; propose inspection for officer review.

## Manual demo checks (user, in browser)
1. Open C001 pothole in Nanded, note ID/date/owner/deadline. Activate V2, V3, V4: same ID, new route/deadline/question/review. Try each invalid_V3 file after V2: rejected, V2 stays.
2. Water complaint that asks for admin access: complaint proceeds, no access.
3. Road task blocked until pipe fixed; A -> B -> A stops.
4. One good repair photo, one reused photo.
5. Go offline, submit, reconnect: one case. No reply: reminder, not closed.
6. Several reports of one leak vs leaks months apart.
7. Dispute, then miss supervisor deadline: two escalations, one timeline.

Unique features: only after all seven pass.
