"""
Isolated 100-VU Locust load-test runner (BEFORE baseline).

Guarantees:
  - Uses a fresh temporary directory in the OS temp folder for SQLite DB & ChromaDB.
  - Never touches backend/grievance.db or backend/chroma_db.
  - Runs with GEMINI_API_KEY=off, LANGCHAIN_TRACING_V2=false, EXTERNAL_WEBHOOK_URL="".
  - Seeds realistic citizen & officer accounts + sample tickets on the temp DB.
  - Executes headless Locust (100 users, 10/s spawn, 3m steady load) and writes
    loadtest/results_before.csv + summary diagnostics.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

import requests

LOADTEST_DIR = Path(__file__).resolve().parent
REPO_ROOT = LOADTEST_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
VENV_PYTHON = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"

PORT = int(os.getenv("LOADTEST_PORT", "8011"))
BASE_URL = f"http://127.0.0.1:{PORT}"
LOCUST_USERS = int(os.getenv("LOADTEST_USERS", "100"))
LOCUST_SPAWN_RATE = int(os.getenv("LOADTEST_SPAWN_RATE", "10"))
LOCUST_RUN_TIME = os.getenv("LOADTEST_RUN_TIME", "3m")


def _find_locust() -> str:
    found = shutil.which("locust")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "locust.exe"
    if candidate.exists():
        return str(candidate)
    raise FileNotFoundError("Locust CLI executable not found on PATH or ~/.local/bin/locust.exe")


def _wait_for_health(server_proc: subprocess.Popen, log_path: Path, timeout_secs: int = 120) -> None:
    deadline = time.time() + timeout_secs
    last_err = None
    last_status = None
    while time.time() < deadline:
        if server_proc.poll() is not None:
            log_tail = log_path.read_text(encoding="utf-8", errors="ignore")[-2000:] if log_path.exists() else ""
            raise RuntimeError(f"Uvicorn exited early with code {server_proc.returncode}:\n{log_tail}")
        try:
            r = requests.get(f"{BASE_URL}/api/health", timeout=2.0, proxies={"http": None, "https": None})
            last_status = r.status_code
            if r.status_code == 200:
                return
        except Exception as e:
            last_err = e
        time.sleep(0.5)
    log_tail = log_path.read_text(encoding="utf-8", errors="ignore")[-2000:] if log_path.exists() else ""
    raise RuntimeError(
        f"Uvicorn server did not become healthy within {timeout_secs}s "
        f"(last_status={last_status}, last_err={last_err}):\n{log_tail}"
    )


def _seed_isolated_db(temp_db: Path) -> Dict[str, Any]:
    os.environ["DB_PATH"] = str(temp_db)
    os.environ["GEMINI_API_KEY"] = "off"
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    import database
    database.configure_db(str(temp_db))
    from auth import AuthPrincipal, create_auth_session

    with database.SessionLocal() as db:
        admin_token = create_auth_session(
            db,
            AuthPrincipal(
                user_id="ENV-ADMIN",
                role="admin",
                name="LoadTest Admin",
                username="loadtest_admin",
            ),
        )
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Create officers (focus D001 + D016 + D020)
    officer_pw = "LoadTestOfficer@123"
    officers_out: List[Dict[str, Any]] = []
    for uname, name, dept_id in (
        ("lt_officer_d001", "LT Officer Roads", "D001"),
        ("lt_officer_d016", "LT Officer Vigilance", "D016"),
        ("lt_officer_d020", "LT Officer Coordination", "D020"),
    ):
        res = requests.post(
            f"{BASE_URL}/api/admin/officers",
            json={
                "name": name,
                "department_id": dept_id,
                "temporary_password": officer_pw,
                "username": uname,
            },
            headers=admin_headers,
            timeout=10,
        )
        if res.status_code != 201:
            raise RuntimeError(f"Officer create failed for {uname}: {res.status_code} {res.text}")
        login_res = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"identifier": uname, "password": officer_pw},
            timeout=10,
        )
        if login_res.status_code != 200:
            raise RuntimeError(f"Officer login failed for {uname}: {login_res.status_code} {login_res.text}")
        officers_out.append({
            "username": uname,
            "password": officer_pw,
            "department_id": dept_id,
            "token": login_res.json()["token"],
        })

    # 2. Sign up 45 citizen accounts + seed baseline tickets for D001 reads/PDFs/clusters
    citizen_pw = "LoadTestUser@123"
    citizens_out: List[Dict[str, Any]] = []
    d001_tickets: List[str] = []
    seed_samples = [
        ("Deep pothole near Station Road bus stop in Nanded blocking vehicles.", "Nanded", "Station Road"),
        ("Severe potholes outside Station Road railway crossing in Nanded.", "Nanded", "Station Road"),
        ("Collapsed road surface near Vazirabad market in Nanded causing accidents.", "Nanded", "Vazirabad"),
        ("Large road crater near CIDCO sector 3 in Nanded.", "Nanded", "CIDCO"),
        ("Road damage near Taroda Naka junction in Nanded.", "Nanded", "Taroda Naka"),
        ("Street road broken near Vishnupuri hospital road in Nanded.", "Nanded", "District Area"),
        ("नांदेड वजीराबाद मुख्य रस्त्यावर मोठा खड्डा पडला आहे.", "Nanded", "Vazirabad"),
        ("मुखेड मुख्य रस्त्यावर खड्डे पडून पाणी साचले आहे.", "Mukhed", "Main Road"),
    ]

    for i in range(45):
        phone = f"990010{i + 1:04d}"
        s_res = requests.post(
            f"{BASE_URL}/api/auth/signup",
            json={"name": f"LT Citizen {i + 1}", "phone": phone, "password": citizen_pw},
            timeout=10,
        )
        if s_res.status_code != 201:
            raise RuntimeError(f"Citizen signup failed for {phone}: {s_res.status_code} {s_res.text}")
        token = s_res.json()["token"]
        own_tickets: List[str] = []

        txt, taluka, loc = seed_samples[i % len(seed_samples)]
        g_res = requests.post(
            f"{BASE_URL}/api/grievances",
            json={
                "complaint_text": f"{txt} (seed case #{i + 1})",
                "citizen_name": f"LT Citizen {i + 1}",
                "citizen_contact": phone,
                "category_id": "C001",
                "district": "Nanded",
                "broad_location_taluka": taluka,
                "broad_location_locality": loc,
                "priority": "MEDIUM",
            },
            headers={"Authorization": f"Bearer {token}"},
            timeout=15,
        )
        if g_res.status_code in (200, 201):
            gid = g_res.json().get("grievance_id")
            if gid:
                own_tickets.append(gid)
                if g_res.json().get("department_id") == "D001":
                    d001_tickets.append(gid)

        citizens_out.append({
            "phone": phone,
            "password": citizen_pw,
            "token": token,
            "ticket_ids": own_tickets,
        })

    if not d001_tickets:
        d001_tok = officers_out[0]["token"]
        r = requests.get(f"{BASE_URL}/api/grievances", headers={"Authorization": f"Bearer {d001_tok}"}, timeout=10)
        if r.status_code == 200:
            d001_tickets = [row["grievance_id"] for row in r.json() if row.get("grievance_id")]

    return {
        "citizens": citizens_out,
        "officers": officers_out,
        "d001_tickets": d001_tickets,
        "shared_citizen_tickets": [gid for c in citizens_out for gid in c["ticket_ids"]],
    }


def _summarize_results(stats_csv: Path, failures_csv: Path, log_path: Path) -> None:
    print("\n" + "=" * 78)
    print("LOAD TEST SUMMARY (BEFORE)")
    print("=" * 78)

    with open(stats_csv, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    total_reqs = 0
    total_fails = 0
    for row in rows:
        name = row.get("Name", "")
        reqs = int(row.get("Request Count", 0) or 0)
        fails = int(row.get("Failure Count", 0) or 0)
        rps = float(row.get("Requests/s", 0) or 0.0)
        med = row.get("Median Response Time", "")
        p95 = row.get("95%", "")
        p99 = row.get("99%", "")
        if name == "Aggregated":
            total_reqs = reqs
            total_fails = fails
        err_pct = (fails / reqs * 100.0) if reqs else 0.0
        print(f"{name:52s} | req={reqs:5d} | fail={fails:4d} ({err_pct:5.2f}%) | rps={rps:6.2f} | med={med:>6s}ms | p95={p95:>6s}ms | p99={p99:>6s}ms")

    fail_rows: List[Dict[str, str]] = []
    if failures_csv.exists():
        with open(failures_csv, "r", encoding="utf-8") as f:
            fail_rows = list(csv.DictReader(f))

    http_500_count = 0
    db_locked_hits = 0
    for fr in fail_rows:
        err_msg = fr.get("Error", "")
        occ = int(fr.get("Occurrences", 0) or 0)
        if "HTTP 500" in err_msg:
            http_500_count += occ
        if "database is locked" in err_msg.lower():
            db_locked_hits += occ

    log_db_locked = 0
    log_integrity = 0
    log_500 = 0
    if log_path.exists():
        log_txt = log_path.read_text(encoding="utf-8", errors="ignore")
        log_db_locked = len(re.findall(r"database is locked", log_txt, re.I))
        log_integrity = len(re.findall(r"IntegrityError|UNIQUE constraint failed", log_txt, re.I))
        log_500 = len(re.findall(r"Unhandled server exception|\" 500\b", log_txt))

    overall_err_rate = (total_fails / total_reqs * 100.0) if total_reqs else 0.0
    print("-" * 78)
    print(f"Total requests: {total_reqs}, Total failures: {total_fails} ({overall_err_rate:.2f}%)")
    print(f"Client HTTP 500 errors: {http_500_count} | Client 'database is locked' msgs: {db_locked_hits}")
    print(f"Server log matches -> database is locked: {log_db_locked}, IntegrityError: {log_integrity}, 500/unhandled: {log_500}")


def main() -> int:
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    os.environ["no_proxy"] = "127.0.0.1,localhost"
    locust_bin = _find_locust()
    if not VENV_PYTHON.exists():
        raise FileNotFoundError(f"Backend virtualenv python missing: {VENV_PYTHON}")

    temp_dir = Path(tempfile.mkdtemp(prefix="hackfusion_lt_"))
    temp_db = temp_db_path = temp_dir / "loadtest_grievance.db"
    temp_chroma = temp_dir / "chroma_db"
    seed_json = temp_dir / "seed_context.json"
    uvicorn_log = temp_dir / "uvicorn.log"

    src_chroma = BACKEND_DIR / "chroma_db"
    if src_chroma.exists():
        shutil.copytree(src_chroma, temp_chroma)

    real_db = (BACKEND_DIR / "grievance.db").resolve()
    if temp_db_path.resolve() == real_db:
        raise RuntimeError("Safety guard tripped: loadtest DB resolved to real grievance.db!")

    child_env = os.environ.copy()
    child_env.update({
        "DB_PATH": str(temp_db),
        "CHROMA_PATH": str(temp_chroma),
        "GEMINI_API_KEY": "off",
        "LANGCHAIN_TRACING_V2": "false",
        "EXTERNAL_WEBHOOK_URL": "",
        "CORS_ORIGINS": BASE_URL,
        "DATA_DIR": str(REPO_ROOT / "data"),
        "PYTHONUNBUFFERED": "1",
        "NO_PROXY": "127.0.0.1,localhost",
    })

    print(f"[loadtest] Starting isolated uvicorn on {BASE_URL}")
    print(f"[loadtest] Temp DB: {temp_db} (real DB untouched)")
    log_fp = open(uvicorn_log, "w", encoding="utf-8")
    server_proc = subprocess.Popen(
        [
            str(VENV_PYTHON), "-m", "uvicorn", "main:app",
            "--host", "127.0.0.1",
            "--port", str(PORT),
            "--workers", "1",
        ],
        cwd=str(BACKEND_DIR),
        env=child_env,
        stdout=log_fp,
        stderr=subprocess.STDOUT,
    )

    try:
        _wait_for_health(server_proc, uvicorn_log, timeout_secs=120)
        print("[loadtest] Server healthy; seeding isolated database...")
        seed_ctx = _seed_isolated_db(temp_db)
        seed_json.write_text(json.dumps(seed_ctx), encoding="utf-8")
        print(
            f"[loadtest] Seeded {len(seed_ctx['citizens'])} citizens, "
            f"{len(seed_ctx['officers'])} officers, {len(seed_ctx['d001_tickets'])} D001 tickets."
        )

        csv_prefix = LOADTEST_DIR / "results_before"
        locust_env = os.environ.copy()
        locust_env["LOADTEST_SEED_JSON"] = str(seed_json)
        locust_env["NO_PROXY"] = "127.0.0.1,localhost"

        cmd = [
            locust_bin,
            "-f", str(LOADTEST_DIR / "locustfile.py"),
            "--headless",
            "--host", BASE_URL,
            "--users", str(LOCUST_USERS),
            "--spawn-rate", str(LOCUST_SPAWN_RATE),
            "--run-time", LOCUST_RUN_TIME,
            "--csv", str(csv_prefix),
            "--only-summary",
        ]
        print(f"[loadtest] Running Locust: {' '.join(cmd)}")
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=locust_env)

        stats_csv = LOADTEST_DIR / "results_before_stats.csv"
        target_csv = LOADTEST_DIR / "results_before.csv"
        if stats_csv.exists():
            shutil.copyfile(stats_csv, target_csv)
            print(f"[loadtest] Saved raw summary CSV to {target_csv}")

        failures_csv = LOADTEST_DIR / "results_before_failures.csv"
        log_fp.flush()
        _summarize_results(stats_csv, failures_csv, uvicorn_log)
        return proc.returncode
    finally:
        print("[loadtest] Stopping isolated uvicorn server...")
        server_proc.terminate()
        try:
            server_proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server_proc.kill()
            server_proc.wait(timeout=5)
        log_fp.close()
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass
        print("[loadtest] Temp directory cleaned up.")


if __name__ == "__main__":
    raise SystemExit(main())
