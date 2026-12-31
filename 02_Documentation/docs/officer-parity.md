# Officer Portal Parity Map

All items from the previous officer portal (`?ui=old` -> `OfficerDashboard.jsx`) mapped to the rebuilt `OfficerApp2.jsx` (`frontend/src/ui2/OfficerApp2.jsx`).

**Missing count: 0**

| Old Item | Old Label / Location | New Location in `OfficerApp2.jsx` | Status |
|---|---|---|---|
| Navigation workspace label | Operations Workspace | Sidebar header: **Officer Desk** | Present (renamed) |
| Queue / All Complaints | Dashboard / All Complaints | Sidebar: **Queue** (with count) | Present |
| Duplicate Clusters | Incident Clusters / Clusters | Sidebar: **Duplicate Groups** (with count) | Present (renamed) |
| GIS Hotspot Map | GIS Hotspot Map | Sidebar: **Map** (`HotspotMap`) | Present |
| Weekly PDF Export | Weekly PDF button | Header: **Weekly PDF** + Reports -> **Weekly report** | Present |
| Action Center | Action Center | Reports -> **Action Center** (`ActionCenter`) | Present |
| Performance Dashboard | Performance | Reports -> **Performance** (`PerformanceTracker`) | Present |
| SLA Backtest Proof | SLA Backtest Proof | Reports -> **Prediction Accuracy Report** (`SLABacktestProof`) | Present (renamed) |
| Audit Trail / Logs | Reports & Audit | Reports -> **Audit entries** | Present |
| Alerts | Alerts header button | Header: **Alerts (count)** section | Present |
| Officer Account Dossier | View Account Dossier | Sidebar & Header: **My Profile** (`OfficerAccountModal`) | Present (renamed) |
| Sign Out | Sign Out | Sidebar & Header: **Sign out** | Present |
| Dark Mode Toggle | Dark button | Removed (uses **Contrast** high-contrast mode in utility bar) | Intentionally removed |
| Language Switcher | MR / HI / EN in header | Utility bar only (not duplicated inside page header) | Moved |
| Text Size Controls | A- / A / A+ | Utility bar (`100%` / `112.5%` / `125%` root font size) | Present |
| Status Tabs | All, Needs Action, Due Soon, In Progress, Resolved | Queue status tabs with live counts | Present |
| View Switch | Table View / Detailed Cards | **Split pane** / **Table view** / **Detailed cards** | Present |
| Search Box | Search by Case ID, citizen, taluka | Queue search bar | Present |
| Filters | Sort, Time, Taluka, Category, Priority, Routing Gates | Sort, Time, Taluka, Category, Priority, **Routing decision**, **At-risk only** | Present (renamed) |
| Detail Tabs | Overview / AI Evidence & Policy Gate / Timeline & Audit | **Overview** / **Similar cases and routing decision** / **Timeline and audit** | Present (renamed) |
| Actions | View, Reassign, Mark Resolved, Location Details | Right pane & modal actions | Present |
| Deadline Display | Closed / numeric | Plain phrases (`3 days left`, `Overdue by 2 days`, `Met`) | Present (improved) |
