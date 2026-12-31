# SamadhanAI (Team Hari-Connect) — Demo Login Credentials

> **Live App (AWS Amplify):** https://hackfusion-96d1ki.amplify.app/
> **Note:** Real `.env` secrets and `ADMIN_PASSWORD` are intentionally **excluded** from GitHub. Below are the seeded **demo accounts** for evaluation.

## Quick Login Tab Guide
* **Citizens** $\rightarrow$ **`CITIZEN`** tab
* **Officers, Dept Supervisors, All-Dept Supervisors, Senior Officer, Field Workers** $\rightarrow$ **`OFFICER`** tab
* **Admin / Developer** $\rightarrow$ **`OTHER`** tab

---

## 1. District Supervisors, Senior Officer & Admin
| Role | Name | Login Tab | Username | Password | Scope |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Admin | District Admin | `OTHER` | `admin_supervisor` *(from `.env`)* | *(Provided separately)* | All Departments, Policy V1–V4, SLA Extensions |
| All-Dept Supervisor | District All-Dept Supervisor | `OFFICER` | `sup_district` | `SupPass@123` | All Departments + Unmask Quorum |
| All-Dept Supervisor | District Grievance Supervisor | `OFFICER` | `demo_supervisor` | `SupPass@123` | All Departments + Unmask Quorum |
| Senior Officer | Senior District Officer | `OFFICER` | `senior_nanded` | `SenPass@123` | Level 3 Escalation + Unmask Quorum |

---

## 2. Key Demo Officers & Department Heads
| Dept ID | Department | Role | Login Tab | Username | Password |
| :--- | :--- | :--- | :--- | :--- | :--- |
| D001 | Public Works (Roads) | Dept Head | `OFFICER` | `sup_pwd_d001` | `SupPass@123` |
| D001 | Public Works (Roads) | Officer | `OFFICER` | `officer_d001` | `OffPass@123` |
| D002 | Water Supply | Dept Head | `OFFICER` | `sup_water_d002` | `SupPass@123` |
| D002 | Water Supply | Officer | `OFFICER` | `officer_d002` | `OffPass@123` |
| D003 | Sanitation | Dept Head | `OFFICER` | `sup_d003` | `SupPass@123` |
| D003 | Sanitation | Officer | `OFFICER` | `officer_d003` | `OffPass@123` |
| D004 | Public Health / Drainage | Dept Head | `OFFICER` | `sup_d004` | `SupPass@123` |
| D004 | Public Health / Drainage | Officer | `OFFICER` | `officer_d004` / `officer_d004_b` | `OffPass@123` |
| D005 | Electricity Distribution | Dept Head | `OFFICER` | `sup_d005` | `SupPass@123` |
| D005 | Electricity Distribution | Officer | `OFFICER` | `officer_d005` / `officer_d005_b` | `OffPass@123` |
| D016 | Police / Vigilance (Sensitive) | Dept Head | `OFFICER` | `sup_d016` | `SupPass@123` |
| D016 | Police / Vigilance (Sensitive) | Officer | `OFFICER` | `officer_d016` | `OffPass@123` |
| D022 | Water Operations Cell (`V2+`) | Dept Head | `OFFICER` | `sup_d022` | `SupPass@123` |
| D022 | Water Operations Cell (`V2+`) | Officer | `OFFICER` | `officer_d022_b` | `OffPass@123` |

> **All other departments (`D006`–`D028`):**
> * Dept Head (`OFFICER` tab): `sup_dXXX` / `SupPass@123`
> * Officer B (`OFFICER` tab): `officer_dXXX_b` / `OffPass@123`

---

## 3. Field Workers (`OFFICER` Tab)
| Dept ID | Name | Username | Password |
| :--- | :--- | :--- | :--- |
| D001 | Ramesh Suryawanshi (PWD FW-1) | `fw_d001_a` | `FwPass@123` |
| D001 | Suresh Kamble (PWD FW-2) | `fw_d001_b` | `FwPass@123` |
| D002 | Mahesh Chavan (Water FW) | `fw_d002_a` | `FwPass@123` |
| D003 | Kiran Patil (FW) | `fw_d003_a` | `FwPass@123` |
| D004–D028 | Dept Field Worker | `fw_dXXX` *(or `demo_fw_dXXX`)* | `FwPass@123` |

---

## 4. Demo Citizens (`CITIZEN` Tab)
| Name | Phone / Username | Password | Notes |
| :--- | :--- | :--- | :--- |
| Anita Kale | `9823001122` | `CitPass@123` | Email + Push notifications enabled |
| Rohit Patil | `9823001133` | `CitPass@123` | Email enabled |
| Sunita More | `9823001144` | `CitPass@123` | Optional email blank |
