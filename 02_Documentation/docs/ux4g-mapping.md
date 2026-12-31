# UX4G Screen & Pattern Mapping

| Screen / Flow | Role | Current Component | UX4G Pattern / Template | Notes |
|---|---|---|---|---|
| Global Frame | All | `frontend/src/ui2/GovShell.jsx`, `Navbar.jsx`, `Footer.jsx` | Header, Utility Bar, Breadcrumb, Footer | Skip link, `A-`/`A`/`A+`, `MR`/`HI`/`EN`, Contrast toggle, no Dark toggle, own `SamadhanAI` wordmark |
| Public Landing Page | Public | `frontend/src/components/LandingPage.jsx` | Template Sections: Hero Banner, Our Services, About, Media, Footer | Entry points for Lodge, Track, Officer/Admin Login + Sensitive complaints alert + FAQ |
| Sign In / Sign Up | Public | `frontend/src/components/LoginScreen.jsx` | Identity & Access Pattern | No Aadhaar/PAN inputs; demo phone/username auth |
| Static Info Pages | Public | `frontend/src/components/InfoPagesModal.jsx` | Content / Policy Template | About, Help/FAQs, Contact, Accessibility Statement, Website Policies, Privacy Notice |
| Citizen Home & My Complaints | Citizen | `frontend/src/ui2/CitizenApp2.jsx` | Dashboard Pattern | Action-needed alert first, 8 service tiles, recent complaints table + 5-step progress |
| Lodge Complaint | Citizen | `frontend/src/ui2/CitizenApp2.jsx` + `CitizenChatbot.jsx` | Application & Submission + Consent & Declaration | 3-step stepper, inline validation, voice + fallback, confirmation + receipt |
| Track Complaint | Citizen | `frontend/src/ui2/CitizenApp2.jsx` | Grievance Status Tracker Pattern | Progress bar, timeline table, confirm fixed / reopen dispute, receipt QR & PDF |
| Community Issues | Citizen | `frontend/src/components/CommunityFeed.jsx` | Search & Discovery / Card List | Taluka filter, `"I have this problem too"` vote, zero PII |
| Officer Home | Officer | `frontend/src/ui2/OfficerApp2.jsx` | Dashboard Pattern | Plain `"Complaints at a glance"` table with linked counts (no dark sidebar, no KPI cards) |
| Officer Complaints List | Officer | `frontend/src/ui2/OfficerApp2.jsx` | Search & Discovery / Data Table | Labelled search & filter panel, complaint number links, plain deadline phrases |
| Officer Complaint Detail | Officer | `frontend/src/ui2/OfficerApp2.jsx` | Grievance Status Tracker + Take Action Form | Original/EN text, masked PII notice, `EvidenceCard`, timeline, receipt, GPS/map, single action form |
| Duplicate Groups / Map / Reports / Performance / Alerts | Officer | `OfficerApp2.jsx` + `HotspotMap.jsx`, `ActionCenter.jsx`, `SLABacktestProof.jsx`, `PerformanceTracker.jsx` | Tabs, Dropdown Nav, Tables, Alerts | Full parity via `Reports` dropdown |
| Admin Console | Admin | `frontend/src/ui2/AdminApp2.jsx` | Dashboard, Data Table, Form Patterns | Department-wise & age-wise tables, officers CRUD, bottlenecks, reports dropdown, audit log |
| Developer Console | Developer | `frontend/src/components/DeveloperConsole.jsx` | Diagnostics / Admin Table | System health, DB/vector counts, masked tickets, demo tools |
