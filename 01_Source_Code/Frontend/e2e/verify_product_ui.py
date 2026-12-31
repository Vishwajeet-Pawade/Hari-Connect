"""Phase 5 Playwright E2E Suite + Responsive Visual Regression Audit."""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(r"C:\Users\LENOVO\OneDrive\Desktop\Study\Portflio\hackfusion")
BACKEND = ROOT / "backend"
AFTER_DIR = Path(r"C:\Users\LENOVO\.gemini\antigravity\brain\87844270-b13c-4717-a486-d9cb25ccd8fb\screenshots\after")
AFTER_DIR.mkdir(parents=True, exist_ok=True)
REPORT_JSON = Path(r"C:\Users\LENOVO\.gemini\antigravity\brain\87844270-b13c-4717-a486-d9cb25ccd8fb\scratch\phase5_report.json")

MAIN_VIEWPORTS = [
    ("360x640", 360, 640),
    ("768x1024", 768, 1024),
    ("1366x768", 1366, 768),
]

EXTRA_VIEWPORTS = [
    ("390x844", 390, 844),
    ("1024x768", 1024, 768),
    ("1920x1080", 1920, 1080),
    ("landscape_640x360", 640, 360),
]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _hash_pw_pbkdf2(pw: str) -> str:
    salt = os.urandom(16)
    dig = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256$200000${salt.hex()}${dig.hex()}"


def _inspect_dom(page) -> dict:
    return page.evaluate("""() => {
        const vw = window.innerWidth;
        const sw = document.documentElement.scrollWidth;
        const bodyStyle = getComputedStyle(document.body);
        const bodyFontSize = parseFloat(bodyStyle.fontSize || '16');

        const visibleControls = Array.from(document.querySelectorAll('button, a[href], input:not([type="file"]), select, textarea, [role="button"]'))
            .filter(el => {
                const st = getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden' || st.opacity === '0') return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            });

        const smallTargets = visibleControls
            .map(el => {
                const r = el.getBoundingClientRect();
                return {
                    tag: el.tagName.toLowerCase(),
                    text: (el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('placeholder') || '').trim().slice(0, 40),
                    w: Math.round(r.width),
                    h: Math.round(r.height),
                };
            })
            .filter(t => t.h < 40 || t.w < 40);

        const textEls = Array.from(document.querySelectorAll('p, span, div, td, th, label, button, h1, h2, h3'))
            .filter(el => {
                if (!el.childNodes.length) return false;
                const hasDirectText = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim().length > 0);
                if (!hasDirectText) return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            });

        let sampleFonts = new Set();
        for (const el of textEls) {
            const st = getComputedStyle(el);
            if (/[\\u0900-\\u097F]/.test(el.textContent || '')) {
                sampleFonts.add(st.fontFamily);
            }
        }

        const visibleTablesOnMobile = vw < 768
            ? Array.from(document.querySelectorAll('table')).filter(t => {
                const r = t.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            }).length
            : 0;

        return {
            viewportWidth: vw,
            scrollWidth: sw,
            hasHorizontalScroll: sw > vw + 1,
            bodyFontSize,
            smallTargetCount: smallTargets.length,
            smallTargetExamples: smallTargets.slice(0, 6),
            visibleTablesOnMobile,
            devanagariFonts: Array.from(sampleFonts).slice(0, 3),
        };
    }""")


def main():
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    tmp_dir = Path(tempfile.mkdtemp(prefix="samadhan_p5_"))
    tmp_db = tmp_dir / "p5_grievance.db"
    real_db = BACKEND / "grievance.db"
    if real_db.exists():
        shutil.copyfile(real_db, tmp_db)

    env = os.environ.copy()
    env["DB_PATH"] = str(tmp_db)
    env["DEMO_CITIZEN_PASSWORD"] = "CitizenTest#1"
    env["DEMO_OFFICER_PASSWORD"] = "OfficerTest#1"
    env["ADMIN_USERNAME"] = "p5_admin"
    env["ADMIN_PASSWORD_HASH"] = _hash_pw_pbkdf2("AdminTest#1")
    env["DEV_USERNAME"] = "p5_dev"
    env["DEV_PASSWORD_HASH"] = _hash_pw_pbkdf2("DevTest#1")
    env["LANGCHAIN_TRACING_V2"] = "false"
    env["LANGSMITH_TRACING"] = "false"
    env["GEMINI_API_KEY"] = ""

    seed_code = """
import os, database, main
from seed_demo import seed_demo
from models import User, LiveGrievance
from auth import hash_password
from datetime import datetime
database.configure_db(os.environ['DB_PATH'])
main.ensure_schema_migrations()
seed_demo(os.environ['DB_PATH'])
with database.SessionLocal() as db:
    for uname, pw in (('9823001122', 'CitizenTest#1'), ('demo_officer_d001', 'OfficerTest#1')):
        u = db.query(User).filter((User.username == uname) | (User.phone == uname)).first()
        if u:
            u.password_hash = hash_password(pw)
    if not db.query(LiveGrievance).filter(LiveGrievance.grievance_id == 'GRV-AUD-MR01').first():
        db.add(LiveGrievance(
            grievance_id='GRV-AUD-MR01',
            complaint_text='Large pothole on Station Road near Hospital in Nanded',
            original_text='नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे, तात्काळ दुरुस्ती करावी.',
            original_complaint_text='नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे, तात्काळ दुरुस्ती करावी.',
            detected_language='mr', original_language='mr',
            category_id='C001', category='Roads and Infrastructure', subcategory='Road Damage',
            department_id='D001', district='Nanded', broad_location_taluka='Nanded', broad_location_locality='Station Road',
            status='In Progress', priority='HIGH', sla_days=7, sla_due_date='2026-12-30',
            submission_date=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            citizen_name='Audit Citizen', citizen_contact='9823001122',
            citizen_user_id='USR-CIT-E1C65AC0',
            data_origin='AI_CHATBOT'
        ))
    db.commit()
"""
    subprocess.run([sys.executable, "-c", seed_code], cwd=str(BACKEND), env=env, check=True)

    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    report = {"screens": [], "e2e": [], "extraChecks": []}
    try:
        for _ in range(45):
            try:
                r = httpx.get(f"{base_url}/api/health", timeout=2.0)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("Server failed to become healthy")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            def switch_english(page):
                en_btn = page.get_by_role("button", name="Switch interface language to English")
                if en_btn.count() > 0 and en_btn.first.is_visible():
                    en_btn.first.click()
                    page.wait_for_timeout(150)

            def do_login(page, role_choice, ident, pw):
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_timeout(300)
                switch_english(page)
                if role_choice == "officer":
                    page.get_by_role("button", name="Officer", exact=True).click()
                elif role_choice == "other":
                    page.get_by_role("button", name="Other", exact=True).click()
                page.locator('input[type="text"]').first.fill(ident)
                page.locator('input[type="password"]').first.fill(pw)
                page.get_by_role("button", name="Sign In", exact=True).click()
                page.wait_for_timeout(900)

            def capture(page, screen, vp_name, console_errs, save_shot=True):
                metrics = _inspect_dom(page)
                metrics["screen"] = screen
                metrics["viewport"] = vp_name
                metrics["consoleErrorCount"] = len(console_errs)
                metrics["consoleErrors"] = console_errs[:]
                report["screens"].append(metrics)
                if save_shot:
                    safe = screen.replace(" ", "_").lower()
                    page.screenshot(path=str(AFTER_DIR / f"{safe}_{vp_name}.png"), full_page=False)

            # Part A: After Screenshots & DOM Metrics across 360x640, 768x1024, 1366x768
            for vp_name, w, h in MAIN_VIEWPORTS:
                # 1. Login
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_timeout(350)
                capture(page, "login", vp_name, errs)
                ctx.close()

                # 2. Citizen Screens
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                do_login(page, "citizen", "9823001122", "CitizenTest#1")
                capture(page, "citizen_home", vp_name, errs)
                page.get_by_role("button", name="Multilingual AI Chatbot").first.click()
                page.wait_for_timeout(350)
                capture(page, "citizen_chatbot", vp_name, errs)
                page.get_by_role("button", name="Standard Form Filing").first.click()
                page.wait_for_timeout(350)
                capture(page, "citizen_standard_form", vp_name, errs)
                page.get_by_role("button", name="My Complaints").first.click()
                page.wait_for_timeout(500)
                capture(page, "citizen_my_complaints", vp_name, errs)
                track_btn = page.get_by_role("button", name="Track", exact=True).first
                if track_btn.count() > 0:
                    track_btn.click()
                    page.wait_for_timeout(500)
                capture(page, "citizen_track", vp_name, errs)
                page.get_by_role("button", name="Community Feed").first.click()
                page.wait_for_timeout(450)
                capture(page, "citizen_community", vp_name, errs)
                ctx.close()

                # 3. Officer Screens
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                do_login(page, "officer", "demo_officer_d001", "OfficerTest#1")
                capture(page, "officer_dashboard", vp_name, errs)
                q_btn = page.get_by_role("button", name="All Complaints").first
                if not q_btn.is_visible():
                    page.get_by_label("Open navigation").click()
                    page.wait_for_timeout(200)
                q_btn.click()
                page.wait_for_timeout(500)
                capture(page, "officer_queue", vp_name, errs)
                view_btn = page.get_by_role("button", name="View", exact=True).first
                if view_btn.count() > 0 and view_btn.is_visible():
                    view_btn.click()
                else:
                    det_btn = page.get_by_role("button", name="View Details", exact=True).first
                    if det_btn.count() > 0:
                        det_btn.click()
                page.wait_for_timeout(500)
                capture(page, "officer_ticket_detail", vp_name, errs)
                # Verify Back arrow cleanly closes dossier and does not reopen
                back_btn = page.get_by_role("button", name="Back to queue")
                back_btn.click()
                page.wait_for_timeout(700)
                assert "Case Dossier" not in page.inner_text("body"), f"Back arrow failed to close dossier at {vp_name}"
                ctx.close()

                # 4. Admin Screens
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                do_login(page, "other", "p5_admin", "AdminTest#1")
                capture(page, "admin_overview", vp_name, errs)
                page.get_by_role("tab", name="All Tickets").first.click()
                page.wait_for_timeout(350)
                capture(page, "admin_tickets", vp_name, errs)
                page.get_by_role("tab", name="Officer Accounts").first.click()
                page.wait_for_timeout(350)
                capture(page, "admin_officers", vp_name, errs)
                page.get_by_role("tab", name="Audit Log").first.click()
                page.wait_for_timeout(350)
                capture(page, "admin_audit", vp_name, errs)
                ctx.close()

                # 5. Developer Screen
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                do_login(page, "other", "p5_dev", "DevTest#1")
                capture(page, "developer_console", vp_name, errs)
                ctx.close()

            # Part B: Extra Viewports (390x844, 1024x768, 1920x1080, landscape_640x360) + Zoom 150%/200% checks
            for vp_name, w, h in EXTRA_VIEWPORTS:
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                do_login(page, "officer", "demo_officer_d001", "OfficerTest#1")
                m_off = _inspect_dom(page)
                report["extraChecks"].append({"check": f"officer_{vp_name}", **m_off})
                ctx.close()

                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                do_login(page, "citizen", "9823001122", "CitizenTest#1")
                m_cit = _inspect_dom(page)
                report["extraChecks"].append({"check": f"citizen_{vp_name}", **m_cit})
                ctx.close()

            for zoom_pct in (150, 200):
                ctx = browser.new_context(viewport={"width": 1366, "height": 768})
                page = ctx.new_page()
                do_login(page, "citizen", "9823001122", "CitizenTest#1")
                page.evaluate(f"document.documentElement.style.zoom = '{zoom_pct}%'")
                page.wait_for_timeout(200)
                m_z = _inspect_dom(page)
                report["extraChecks"].append({"check": f"citizen_zoom_{zoom_pct}", **m_z})
                ctx.close()

            # Part C: Full End-to-End Journeys at 360x640 AND 1366x768
            for vp_name, w, h in [("360x640", 360, 640), ("1366x768", 1366, 768)]:
                suffix = f"{w}x{h}_{int(time.time()) % 10000}"
                phone_num = f"98765{str(w)}{str(int(time.time()))[-2:]}"
                citizen_pw = "E2ECitizen#1"

                # 1) Citizen signup, login, file complaint, confirm, track
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                dialogs = []
                page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))

                page.goto(base_url, wait_until="networkidle")
                page.wait_for_timeout(250)
                switch_english(page)
                page.get_by_role("button", name="New citizen? Sign up").click()
                page.locator("#signup-name").fill(f"E2E Citizen {suffix}")
                page.locator("#signup-phone").fill(phone_num)
                page.locator("#signup-pw").fill(citizen_pw)
                page.get_by_role("button", name="Register & Sign In").click()
                page.wait_for_timeout(900)

                # Guided File flow (Step 1 -> 2 -> 3 -> Submit)
                # Quick verification that switching language updates entire page (MR/HI/EN)
                mr_nav = page.get_by_role("button", name="Switch interface language to Marathi")
                if mr_nav.count() > 0 and mr_nav.first.is_visible():
                    mr_nav.first.click()
                    page.wait_for_timeout(150)
                    assert "तक्रार नोंदवा" in page.inner_text("body")
                    switch_english(page)
                    page.wait_for_timeout(150)
                page.get_by_role("button", name="File a Complaint").first.click()
                page.wait_for_timeout(300)
                page.locator("textarea").first.fill(f"Damaged culvert Slab and sunken road shoulder near Mukhed College Gate {suffix}")
                page.get_by_role("button", name="Next: Location & Photo").click()
                page.wait_for_timeout(300)
                # Select Mukhed taluka if selector present on Step 2
                step2_selects = page.locator("select").all()
                for sel in step2_selects:
                    if sel.is_visible():
                        opts = [o.inner_text() for o in sel.locator("option").all()]
                        if any("Mukhed" in o for o in opts):
                            sel.select_option("Mukhed")
                            break
                page.get_by_role("button", name="Next: Review AI Draft").click()
                page.wait_for_timeout(900)
                page.get_by_role("button", name="Confirm & Submit Complaint").click()
                page.wait_for_timeout(1200)

                body_txt = page.inner_text("body")
                assert "GRV-LIVE-" in body_txt, f"Expected grievance ID on confirmation at {vp_name}"
                # Extract created ID
                import re
                m_gid = re.search(r"GRV-LIVE-\d+", body_txt)
                assert m_gid is not None
                created_gid = m_gid.group(0)

                # Track the ticket
                page.get_by_role("button", name="My Complaints").first.click()
                page.wait_for_timeout(600)
                page.get_by_role("button", name="Track", exact=True).first.click()
                page.wait_for_timeout(600)
                assert created_gid in page.inner_text("body")
                report["e2e"].append({
                    "journey": f"citizen_signup_file_confirm_track_{vp_name}",
                    "passed": len(dialogs) == 0 and len(errs) == 0,
                    "grievance_id": created_gid,
                    "dialogs": dialogs,
                    "consoleErrors": errs,
                })
                ctx.close()

                # 2) Officer review, reassign (reason), resolve -> Citizen dispute -> Officer resolve -> Citizen confirm
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                dialogs = []
                page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                do_login(page, "officer", "demo_officer_d001", "OfficerTest#1")
                q_btn = page.get_by_role("button", name="All Complaints").first
                if not q_btn.is_visible():
                    page.get_by_label("Open navigation").click()
                    page.wait_for_timeout(200)
                q_btn.click()
                page.wait_for_timeout(500)
                page.get_by_placeholder("Search by Case ID, citizen name, complaint, taluka...").fill(created_gid)
                page.wait_for_timeout(350)
                # Open ticket detail
                if w >= 1024:
                    page.get_by_role("button", name="View", exact=True).first.click()
                else:
                    page.get_by_role("button", name="View Details").first.click()
                page.wait_for_timeout(600)
                # Verify AI evidence collapsed by default and expands
                ai_btn = page.get_by_role("button", name="AI Evidence & Routing Rationale").first
                assert ai_btn.get_attribute("aria-expanded") == "false"
                ai_btn.click()
                page.wait_for_timeout(250)
                assert ai_btn.get_attribute("aria-expanded") == "true"

                # Mark as Fixed (Resolve) - if AI-closed on submit, verify Reassign/Add Update Note work cleanly; otherwise resolve now
                fix_btn = page.get_by_role("button", name="Mark as Fixed").first
                if fix_btn.count() == 0:
                    fix_btn = page.get_by_role("button", name="Mark Fixed").first
                body_snap = page.inner_text("body")
                was_ai_closed = ("awaiting citizen confirmation" in body_snap) or ("Proposed Resolved" in body_snap)
                if fix_btn.count() > 0:
                    fix_btn.scroll_into_view_if_needed()
                    fix_btn.click()
                    page.wait_for_timeout(250)
                    page.locator("textarea").last.fill("Drainage cleared and road patched by municipal crew.")
                    page.get_by_role("button", name="Confirm Resolution").click()
                    page.wait_for_timeout(800)
                    assert "Proposed Resolved" in page.inner_text("body")
                elif not was_ai_closed:
                    raise AssertionError(f"Resolve button missing for {created_gid} on {vp_name}")
                ctx.close()

                # Citizen disputes -> Officer resolves -> Citizen confirms
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                do_login(page, "citizen", phone_num, citizen_pw)
                page.get_by_role("button", name="My Complaints").first.click()
                page.wait_for_timeout(600)
                page.get_by_role("button", name="Track", exact=True).first.click()
                page.wait_for_timeout(600)
                dispute_btn = page.get_by_role("button", name="No, not fixed", exact=True)
                dispute_btn.scroll_into_view_if_needed()
                dispute_btn.click()
                page.wait_for_timeout(250)
                page.locator("textarea").last.fill("Pothole resurfaced after rain, still unsafe.")
                page.get_by_role("button", name="Confirm Reopen & Appeal").click()
                page.wait_for_timeout(800)
                assert "Reopened" in page.inner_text("body")
                ctx.close()

                # Officer resolves again -> Citizen confirms "Yes, it is fixed"
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                do_login(page, "officer", "demo_officer_d001", "OfficerTest#1")
                q_btn = page.get_by_role("button", name="All Complaints").first
                if not q_btn.is_visible():
                    page.get_by_label("Open navigation").click()
                    page.wait_for_timeout(200)
                q_btn.click()
                page.wait_for_timeout(450)
                page.get_by_placeholder("Search by Case ID, citizen name, complaint, taluka...").fill(created_gid)
                page.wait_for_timeout(300)
                if w >= 1024:
                    page.get_by_role("button", name="View", exact=True).first.click()
                else:
                    page.get_by_role("button", name="View Details").first.click()
                page.wait_for_timeout(500)
                fix_btn2 = page.get_by_role("button", name="Mark as Fixed").first
                if fix_btn2.count() == 0:
                    fix_btn2 = page.get_by_role("button", name="Mark Fixed").first
                fix_btn2.scroll_into_view_if_needed()
                fix_btn2.click()
                page.wait_for_timeout(200)
                page.locator("textarea").last.fill("Permanent hot-mix repair verified by site engineer.")
                page.get_by_role("button", name="Confirm Resolution").click()
                page.wait_for_timeout(700)
                ctx.close()

                # Citizen confirms "Yes, it is fixed"
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                do_login(page, "citizen", phone_num, citizen_pw)
                page.get_by_role("button", name="My Complaints").first.click()
                page.wait_for_timeout(600)
                page.get_by_role("button", name="Track", exact=True).first.click()
                page.wait_for_timeout(600)
                yes_btn = page.get_by_role("button", name="Yes, it is fixed").first
                yes_btn.scroll_into_view_if_needed()
                yes_btn.click()
                page.wait_for_timeout(250)
                page.get_by_role("button", name="Yes, it is fixed").last.click()
                page.wait_for_timeout(800)
                assert "Resolved" in page.inner_text("body")
                ctx.close()

                # Officer Reassign with reason on GRV-AUD-MR01
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                do_login(page, "officer", "demo_officer_d001", "OfficerTest#1")
                q_btn = page.get_by_role("button", name="All Complaints").first
                if not q_btn.is_visible():
                    page.get_by_label("Open navigation").click()
                    page.wait_for_timeout(200)
                q_btn.click()
                page.wait_for_timeout(450)
                page.get_by_placeholder("Search by Case ID, citizen name, complaint, taluka...").fill("GRV-AUD-MR01")
                page.wait_for_timeout(300)
                v_btn = page.get_by_role("button", name="View", exact=True).first if w >= 1024 else page.get_by_role("button", name="View Details").first
                if v_btn.count() > 0:
                    v_btn.click()
                    page.wait_for_timeout(500)
                    reassign_btn = page.get_by_role("button", name="Reassign").first
                    reassign_btn.scroll_into_view_if_needed()
                    reassign_btn.click()
                    page.wait_for_timeout(250)
                    modal_select = page.locator("div.fixed select").last
                    if modal_select.count() > 0:
                        opts = modal_select.locator("option").all()
                        if len(opts) > 2:
                            val = opts[2].get_attribute("value")
                            if val:
                                modal_select.select_option(val)
                    page.locator("div.fixed textarea").last.fill(f"Routing follow-up inspection {vp_name}.")
                    page.get_by_role("button", name="Confirm Transfer").click()
                    page.wait_for_timeout(700)
                ctx.close()

                report["e2e"].append({
                    "journey": f"officer_review_assign_resolve_dispute_confirm_{vp_name}",
                    "passed": len(dialogs) == 0 and len(errs) == 0,
                    "grievance_id": created_gid,
                    "dialogs": dialogs,
                    "consoleErrors": errs,
                })

                # 3) Admin creates officer via UI
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                errs = []
                dialogs = []
                page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errs.append(str(e)))
                do_login(page, "other", "p5_admin", "AdminTest#1")
                page.get_by_role("tab", name="Officer Accounts").first.click()
                page.wait_for_timeout(350)
                uname = f"e2e_off_{suffix}"
                page.locator("#admin-off-name").fill(f"Inspector {suffix}")
                page.locator("#admin-off-username").fill(uname)
                page.locator("#admin-off-pw").fill("OffPass#123")
                page.get_by_role("button", name="Provision Officer").click()
                page.wait_for_timeout(250)
                page.get_by_role("button", name="Create Officer").click()
                page.wait_for_timeout(800)
                assert uname in page.inner_text("body")
                report["e2e"].append({
                    "journey": f"admin_create_officer_{vp_name}",
                    "passed": len(dialogs) == 0 and len(errs) == 0,
                    "username": uname,
                    "dialogs": dialogs,
                    "consoleErrors": errs,
                })
                ctx.close()

            browser.close()

        REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        bad_scroll = [s["screen"] + "@" + s["viewport"] for s in report["screens"] if s["hasHorizontalScroll"]]
        bad_errs = [s["screen"] + "@" + s["viewport"] for s in report["screens"] if s["consoleErrorCount"] > 0]
        bad_mob_tbl = [s["screen"] + "@" + s["viewport"] for s in report["screens"] if s["visibleTablesOnMobile"] > 0]
        bad_extra = [e["check"] for e in report["extraChecks"] if e["hasHorizontalScroll"]]
        print(json.dumps({
            "screens_checked": len(report["screens"]),
            "after_shots": len(list(AFTER_DIR.glob("*.png"))),
            "e2e_passed": sum(1 for x in report["e2e"] if x["passed"]),
            "e2e_total": len(report["e2e"]),
            "horizontal_scroll_failures": bad_scroll,
            "console_error_failures": bad_errs,
            "mobile_table_failures": bad_mob_tbl,
            "extra_viewport_failures": bad_extra,
        }, indent=2))
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
