"""
Locust 100-VU Load Test Plan (BEFORE baseline) for District Grievance AI.

VU Mix (weight sums to 100):
  - CitizenReadUser   (40): categories, departments, grievances list, community feed, timeline
  - OfficerTriageUser (25): officer grievances list, ticket detail, evidence, SLA risk, performance, audit logs
  - CitizenWriteUser  (20): intake, chatbot message + confirm, grievance create, info-request respond
  - HeavyReportUser   (15): receipt PDF, weekly PDF report, MCP cluster report, SLA backtest
"""

from __future__ import annotations

import itertools
import json
import os
import random
import threading
import uuid
from typing import Any, Dict, List, Optional

from locust import HttpUser, between, task


_SEED_LOCK = threading.Lock()
_SEED_CACHE: Optional[Dict[str, Any]] = None
_CITIZEN_COUNTER = itertools.count(1)
_COMPLAINT_COUNTER = itertools.count(1)

_CITIZEN_LOCALITIES = [
    ("Nanded", "Station Road"),
    ("Nanded", "Vazirabad"),
    ("Nanded", "CIDCO"),
    ("Nanded", "Taroda Naka"),
    ("Nanded", "Vishnupuri"),
    ("Nanded", "Shivaji Nagar"),
    ("Mukhed", "Main Bazaar Road"),
    ("Degloor", "Bus Stand Road"),
    ("Loha", "Gandhi Chowk"),
    ("Kandhar", "Hospital Road"),
]

_CIVIC_TEMPLATES = [
    "Deep potholes on {loc} main road in {taluka} causing severe traffic delays and water logging issue #{idx}.",
    "Broken drinking water pipeline leaking continuously near {loc} in {taluka} wasting water report #{idx}.",
    "Non-functional street lights along {loc} in {taluka} making night travel unsafe complaint #{idx}.",
    "Overflowing garbage bin and choked drainage gutter near {loc} ward in {taluka} civic case #{idx}.",
    "नांदेड {loc} रस्त्यावर मोठा खड्डा पडला असून वाहतूक कोंडी होत आहे तक्रार क्र. {idx}.",
    "{taluka} के {loc} क्षेत्र में मुख्य सड़क पर पानी और गड्ढे की गंभीर समस्या है शिकायत {idx}.",
]


def _load_seed_context() -> Dict[str, Any]:
    global _SEED_CACHE
    with _SEED_LOCK:
        if _SEED_CACHE is not None:
            return _SEED_CACHE
        seed_path = os.getenv("LOADTEST_SEED_JSON", "").strip()
        if seed_path and os.path.exists(seed_path):
            with open(seed_path, "r", encoding="utf-8") as f:
                _SEED_CACHE = json.load(f)
        else:
            _SEED_CACHE = {"citizens": [], "officers": [], "tickets": [], "d001_tickets": []}
        return _SEED_CACHE


def _pick_unique_complaint(tag: str = "") -> Dict[str, str]:
    idx = next(_COMPLAINT_COUNTER)
    taluka, locality = _CITIZEN_LOCALITIES[idx % len(_CITIZEN_LOCALITIES)]
    tmpl = _CIVIC_TEMPLATES[idx % len(_CIVIC_TEMPLATES)]
    text = tmpl.format(loc=locality, taluka=taluka, idx=f"{idx}-{tag or uuid.uuid4().hex[:5]}")
    return {
        "complaint_text": text,
        "taluka": taluka,
        "locality": locality,
        "category_id": ["C001", "C004", "C007", "C005"][idx % 4],
    }


def _record_status_failure(resp, allowed=(200, 201)):
    if resp.status_code not in allowed:
        body_preview = (resp.text or "")[:180].replace("\n", " ")
        resp.failure(f"HTTP {resp.status_code}: {body_preview}")


class CitizenReadUser(HttpUser):
    weight = 40
    wait_time = between(1.0, 2.5)

    def on_start(self):
        seed = _load_seed_context()
        self.headers: Dict[str, str] = {}
        self.ticket_ids: List[str] = []

        citizens = seed.get("citizens") or []
        if citizens:
            idx = (next(_CITIZEN_COUNTER) - 1) % len(citizens)
            acct = citizens[idx]
            res = self.client.post(
                "/api/auth/login",
                json={"identifier": acct["phone"], "password": acct["password"]},
                name="POST /api/auth/login",
            )
            if res.status_code == 200:
                self.headers = {"Authorization": f"Bearer {res.json()['token']}"}
            else:
                self.headers = {"Authorization": f"Bearer {acct['token']}"}
            if acct.get("ticket_ids"):
                self.ticket_ids = list(acct["ticket_ids"])
        if not self.headers:
            num = 9910000000 + next(_CITIZEN_COUNTER)
            res = self.client.post(
                "/api/auth/signup",
                json={"name": f"LT Citizen {num}", "phone": str(num), "password": "LoadTestUser@123"},
                name="POST /api/auth/signup",
            )
            if res.status_code in (200, 201):
                self.headers = {"Authorization": f"Bearer {res.json()['token']}"}

        if not self.ticket_ids and self.headers:
            sample = _pick_unique_complaint("seedread")
            g_res = self.client.post(
                "/api/grievances",
                json={
                    "complaint_text": sample["complaint_text"],
                    "category_id": sample["category_id"],
                    "district": "Nanded",
                    "broad_location_taluka": sample["taluka"],
                    "broad_location_locality": sample["locality"],
                    "priority": "MEDIUM",
                },
                headers=self.headers,
                name="POST /api/grievances",
            )
            if g_res.status_code in (200, 201) and g_res.json().get("grievance_id"):
                self.ticket_ids = [g_res.json()["grievance_id"]]

    @task(1)
    def list_categories(self):
        with self.client.get("/api/categories", name="GET /api/categories", catch_response=True) as resp:
            _record_status_failure(resp, (200,))

    @task(1)
    def list_departments(self):
        with self.client.get("/api/departments", name="GET /api/departments", catch_response=True) as resp:
            _record_status_failure(resp, (200,))

    @task(4)
    def list_own_grievances(self):
        with self.client.get(
            "/api/grievances",
            headers=self.headers,
            name="GET /api/grievances [citizen]",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                try:
                    rows = resp.json()
                    if isinstance(rows, list) and rows:
                        self.ticket_ids = [r["grievance_id"] for r in rows[:20] if r.get("grievance_id")]
                except Exception:
                    pass
            else:
                _record_status_failure(resp, (200,))

    @task(3)
    def community_feed(self):
        with self.client.get(
            "/api/grievances/community-feed?limit=10",
            headers=self.headers,
            name="GET /api/grievances/community-feed",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(3)
    def view_timeline(self):
        if not self.ticket_ids:
            return
        gid = random.choice(self.ticket_ids)
        with self.client.get(
            f"/api/grievances/{gid}/timeline",
            headers=self.headers,
            name="GET /api/grievances/{id}/timeline",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))


class OfficerTriageUser(HttpUser):
    weight = 25
    wait_time = between(1.0, 2.5)

    def on_start(self):
        seed = _load_seed_context()
        self.headers: Dict[str, str] = {}
        self.dept_ticket_ids: List[str] = list(seed.get("d001_tickets") or [])
        officers = seed.get("officers") or []
        d001 = next((o for o in officers if o.get("department_id") == "D001"), None) or (officers[0] if officers else None)
        if d001:
            res = self.client.post(
                "/api/auth/login",
                json={"identifier": d001["username"], "password": d001["password"]},
                name="POST /api/auth/login [officer]",
            )
            if res.status_code == 200:
                self.headers = {"Authorization": f"Bearer {res.json()['token']}"}
            else:
                self.headers = {"Authorization": f"Bearer {d001['token']}"}

    @task(4)
    def list_dept_grievances(self):
        with self.client.get(
            "/api/grievances",
            headers=self.headers,
            name="GET /api/grievances [officer]",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                try:
                    rows = resp.json()
                    if isinstance(rows, list) and rows:
                        self.dept_ticket_ids = [r["grievance_id"] for r in rows[:30] if r.get("grievance_id")]
                except Exception:
                    pass
            else:
                _record_status_failure(resp, (200,))

    @task(3)
    def ticket_detail(self):
        if not self.dept_ticket_ids:
            return
        gid = random.choice(self.dept_ticket_ids)
        with self.client.get(
            f"/api/grievances/{gid}",
            headers=self.headers,
            name="GET /api/grievances/{id}",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(3)
    def ticket_evidence(self):
        if not self.dept_ticket_ids:
            return
        gid = random.choice(self.dept_ticket_ids)
        with self.client.get(
            f"/api/grievances/{gid}/evidence",
            headers=self.headers,
            name="GET /api/grievances/{id}/evidence",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(3)
    def ticket_sla_risk(self):
        if not self.dept_ticket_ids:
            return
        gid = random.choice(self.dept_ticket_ids)
        with self.client.get(
            f"/api/sla/risk/{gid}",
            headers=self.headers,
            name="GET /api/sla/risk/{id}",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(2)
    def department_performance(self):
        with self.client.get(
            "/api/performance/officers",
            headers=self.headers,
            name="GET /api/performance/officers",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(2)
    def audit_logs(self):
        with self.client.get(
            "/api/audit-logs?limit=50",
            headers=self.headers,
            name="GET /api/audit-logs",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))


class CitizenWriteUser(HttpUser):
    weight = 20
    wait_time = between(1.5, 3.0)

    def _signup_fresh_citizen(self):
        num = 9920000000 + next(_CITIZEN_COUNTER)
        self.phone = str(num)
        self.name = f"Write Citizen {num}"
        self.writes_for_acct = 0
        self.created_ids: List[str] = []
        res = self.client.post(
            "/api/auth/signup",
            json={"name": self.name, "phone": self.phone, "password": "LoadTestUser@123"},
            name="POST /api/auth/signup",
        )
        if res.status_code in (200, 201):
            self.headers = {"Authorization": f"Bearer {res.json()['token']}"}
        else:
            self.headers = {}

    def on_start(self):
        self._signup_fresh_citizen()

    def _rotate_if_near_flood_cap(self):
        # Spam guard Layer 5 limits each citizen account to 10 submissions/hr.
        if getattr(self, "writes_for_acct", 0) >= 7:
            self._signup_fresh_citizen()

    @task(3)
    def intake_analyze(self):
        sample = _pick_unique_complaint("intake")
        with self.client.post(
            "/api/intake",
            json={"text": sample["complaint_text"], "language": "auto"},
            headers=self.headers,
            name="POST /api/intake",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(2)
    def chatbot_message_and_confirm(self):
        self._rotate_if_near_flood_cap()
        sample = _pick_unique_complaint("chat")
        sid = f"CHAT-LT-{uuid.uuid4().hex[:8].upper()}"
        with self.client.post(
            "/api/chatbot/message",
            json={
                "session_id": sid,
                "message": sample["complaint_text"],
                "language": "en",
                "citizen_name": self.name,
                "citizen_contact": self.phone,
                "citizen_taluka": sample["taluka"],
            },
            headers=self.headers,
            name="POST /api/chatbot/message",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                _record_status_failure(resp, (200,))
                return

        with self.client.post(
            "/api/chatbot/confirm",
            json={
                "session_id": sid,
                "category_id": sample["category_id"],
                "problem_type": "Civic Infrastructure",
                "description": sample["complaint_text"],
                "original_text": sample["complaint_text"],
                "taluka": sample["taluka"],
                "locality": sample["locality"],
                "priority": "MEDIUM",
            },
            headers=self.headers,
            name="POST /api/chatbot/confirm",
            catch_response=True,
        ) as c_resp:
            if c_resp.status_code in (200, 201):
                self.writes_for_acct += 1
                try:
                    gid = c_resp.json().get("grievance_id")
                    if gid:
                        self.created_ids.append(gid)
                except Exception:
                    pass
            else:
                _record_status_failure(c_resp, (200, 201))

    @task(4)
    def create_grievance(self):
        self._rotate_if_near_flood_cap()
        sample = _pick_unique_complaint("form")
        with self.client.post(
            "/api/grievances",
            json={
                "complaint_text": sample["complaint_text"],
                "citizen_name": self.name,
                "citizen_contact": self.phone,
                "category_id": sample["category_id"],
                "district": "Nanded",
                "broad_location_taluka": sample["taluka"],
                "broad_location_locality": sample["locality"],
                "priority": "MEDIUM",
            },
            headers=self.headers,
            name="POST /api/grievances",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 201):
                self.writes_for_acct += 1
                try:
                    gid = resp.json().get("grievance_id")
                    if gid:
                        self.created_ids.append(gid)
                except Exception:
                    pass
            else:
                _record_status_failure(resp, (200, 201))

    @task(1)
    def respond_to_open_info_request(self):
        if not self.created_ids:
            return
        gid = random.choice(self.created_ids)
        with self.client.get(
            f"/api/grievances/{gid}/info-requests",
            headers=self.headers,
            name="GET /api/grievances/{id}/info-requests",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                _record_status_failure(resp, (200,))
                return
            try:
                reqs = resp.json()
            except Exception:
                return
        open_reqs = [r for r in reqs if r.get("status") == "OPEN" and r.get("type") in ("LOCATION_TEXT", "DETAILS")]
        if not open_reqs:
            return
        target = open_reqs[0]
        payload = {"action": "ANSWER"}
        if target["type"] == "LOCATION_TEXT":
            payload["location_text"] = "Near Bus Stand Road ward office"
        else:
            payload["details_text"] = "Issue persisting since 3 days near main crossing"
        with self.client.post(
            f"/api/grievances/{gid}/info-requests/{target['id']}/respond",
            json=payload,
            headers=self.headers,
            name="POST /api/grievances/{id}/info-requests/{req}/respond",
            catch_response=True,
        ) as r_resp:
            _record_status_failure(r_resp, (200,))


class HeavyReportUser(HttpUser):
    weight = 15
    wait_time = between(1.5, 3.0)

    def on_start(self):
        seed = _load_seed_context()
        self.headers: Dict[str, str] = {}
        self.dept_ticket_ids: List[str] = list(seed.get("d001_tickets") or [])
        officers = seed.get("officers") or []
        d001 = next((o for o in officers if o.get("department_id") == "D001"), None) or (officers[0] if officers else None)
        if d001:
            self.headers = {"Authorization": f"Bearer {d001['token']}"}

    @task(4)
    def download_receipt_pdf(self):
        if not self.dept_ticket_ids:
            return
        gid = random.choice(self.dept_ticket_ids)
        with self.client.get(
            f"/api/complaints/{gid}/receipt/pdf",
            headers=self.headers,
            name="GET /api/complaints/{id}/receipt/pdf",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(2)
    def weekly_pdf_report(self):
        with self.client.get(
            "/api/reports/weekly",
            headers=self.headers,
            name="GET /api/reports/weekly",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(3)
    def mcp_cluster_report(self):
        with self.client.get(
            "/api/mcp/cluster-report?min_count=2",
            headers=self.headers,
            name="GET /api/mcp/cluster-report",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))

    @task(1)
    def sla_backtest(self):
        with self.client.get(
            "/api/sla/backtest?force_recompute=false",
            headers=self.headers,
            name="GET /api/sla/backtest",
            catch_response=True,
        ) as resp:
            _record_status_failure(resp, (200,))
