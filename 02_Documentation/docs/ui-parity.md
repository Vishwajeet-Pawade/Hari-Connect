# UI Parity Inventory (`?ui=old` vs `ui2`)

This file tracks feature parity between the previous UI (`demo-safe` / `?ui=old`) and the new `frontend/src/ui2/` government portal redesign.

**Final Count Summary**
- **Present / Moved:** 42
- **Intentionally removed:** 5 (Dark mode toggle, dark left sidebar shell, decorative KPI stat cards moved into tables, Quick Operations Modules duplicate links, corner toast style moved inline under page title, Table View/Cards toggle)
- **Missing:** 0

| Item | Role | Old Location | New Location | Status |
|---|---|---|---|---|
| Landing page (3 primary entries, 4 steps, categories, sensitive notice, notices, FAQ) | Public | `LoginScreen.jsx` | `LandingPage.jsx` | present |
| About / Help / Contact / Accessibility / Website Policies / Privacy Notice | Public | `Footer.jsx` | `Footer.jsx` + `InfoPagesModal.jsx` | present |
| Language switch (`MR`/`HI`/`EN`), `A-`/`A`/`A+`, High Contrast, Skip link | All | `Navbar.jsx` | `GovShell.jsx` + `Navbar.jsx` | present |
| Dark mode toggle | All | `Navbar.jsx` / `OfficerDashboard.jsx` | Removed per wireframe | intentionally removed |
| Citizen Home (hero, action-needed band, 8 category tiles, recent table + 5-step progress) | Citizen | `CitizenPortal.jsx` | `CitizenApp2.jsx` | present |
| AI Chatbot (multi-turn, chips, missing-location prompt, duplicate notice, voice fallback) | Citizen | `CitizenChatbot.jsx` | `CitizenApp2.jsx` → Lodge (`Speak or chat`) | present |
| Standard Form Filing (fields, GPS/landmark, photo, dictation, AI review) | Citizen | `CitizenPortal.jsx` | `CitizenApp2.jsx` → Lodge (`Fill a form`) | present |
| Track Complaint (ID search, details, 5-step progress, timeline, confirm/dispute) | Citizen | `CitizenPortal.jsx` | `CitizenApp2.jsx` → Track Complaint | present |
| My Complaints (full list, receipt QR/PDF, stars, officer messages) | Citizen | `CitizenPortal.jsx` | `CitizenApp2.jsx` → My Complaints + Track | present |
| Community Feed (vote + taluka filter, no PII) | Citizen | `CommunityFeed.jsx` | `CitizenApp2.jsx` → Community Issues | present |
| My Profile modal | Citizen | `CitizenAccountModal.jsx` | `GovShell.jsx` → `My Profile` | moved |
| Help / FAQ (10+ questions accordion) | Citizen | `CitizenPortal.jsx` | `CitizenApp2.jsx` → Help | present |
| Officer Home (`Complaints at a glance` linked table) | Officer | `OfficerDashboard.jsx` KPI cards | `OfficerApp2.jsx` → Home | moved |
| Dark left sidebar shell & Quick Operations Modules | Officer | `OfficerDashboard.jsx` | Removed per wireframe | intentionally removed |
| Complaints queue (search, filter, full-width table, number link, plain deadline) | Officer | `OfficerDashboard.jsx` | `OfficerApp2.jsx` → Complaints | present |
| Table View / Detailed Cards switch | Officer | `OfficerDashboard.jsx` | All fields on detail page | intentionally removed |
| Full ticket detail (EN + original, lang, cat, dept, location, GPS/map, photo, evidence, SLA, cluster, stars, receipt, timeline, audit) | Officer | `ComplaintDetailsView.jsx` | `OfficerApp2.jsx` → Detail | present |
| Actions (reassign, status, mark fixed, note, info request, confirm group, release spam, execute actions, reopen) | Officer | `OfficerDashboard.jsx` | `OfficerApp2.jsx` → `Take action` | present |
| Duplicate Groups | Officer | `OfficerDashboard.jsx` | `OfficerApp2.jsx` → Duplicate Groups | present |
| GIS Hotspot Map | Officer | `HotspotMap.jsx` | `OfficerApp2.jsx` → Map | present |
| Performance & Leaderboard | Officer | `PerformanceTracker.jsx` | `OfficerApp2.jsx` → Performance | present |
| Reports Dropdown (Weekly PDF, Action Center, Prediction Accuracy Report, Audit entries) | Officer | `OfficerDashboard.jsx` | `GovShell.jsx` dropdown → `OfficerApp2.jsx` | moved |
| Alerts / notifications | Officer | `OfficerDashboard.jsx` popover | `OfficerApp2.jsx` → Alerts | moved |
| Admin Home (department-wise & age-wise tables) | Admin | `AdminDashboard.jsx` | `AdminApp2.jsx` → Home | moved |
| Officer management (create, edit, enable/disable, reset password) | Admin | `AdminDashboard.jsx` | `AdminApp2.jsx` → Officers | present |
| Departments and Performance (with Taluka × Category bottlenecks) | Admin | `AdminDashboard.jsx` | `AdminApp2.jsx` → Departments and Performance | present |
| Admin Reports dropdown (Weekly PDF, Action Center, Prediction Accuracy Report) | Admin | `AdminDashboard.jsx` | `GovShell.jsx` dropdown → `AdminApp2.jsx` | moved |
| Audit Log (with actor & ticket filters) | Admin | `AdminDashboard.jsx` | `AdminApp2.jsx` → Audit Log | present |
| Developer console (health, DB/vector counts, masked tickets, expire-SLA, reset) | Developer | `DeveloperConsole.jsx` | `DeveloperConsole.jsx` | present |
