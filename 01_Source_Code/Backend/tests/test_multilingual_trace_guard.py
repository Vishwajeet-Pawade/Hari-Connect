import json
from fastapi.testclient import TestClient

import main
from agents.sensitivity_guard import assess_sensitivity, SENSITIVITY_MIN_SIMILARITY
from agents.tracer import AgentTracer, hide_inputs, hide_outputs, is_tracing_enabled
from models import LiveGrievance


def test_part_a_original_text_saved_and_masked_on_sensitive_ticket(db_session, citizen_session):
    """
    Part A:
    - Saves original_text and detected_language on ticket creation.
    - For sensitive/identity-hiding tickets, masks original_text identically to complaint_text
      (no citizen name, phone, or exact locality).
    """
    client = TestClient(main.app)
    orig_msg = (
        "Urgent threat near Bahadarpura School Road: Rameshwar Patil demands bribe. "
        "Call Suresh Deshmukh at 9876543210 immediately."
    )
    res = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": orig_msg,
            "citizen_name": "Suresh Deshmukh",
            "citizen_contact": citizen_session["phone"],
            "category_id": "C018",
            "broad_location_taluka": "Kandhar",
            "broad_location_locality": "Bahadarpura School Road",
            "priority": "CRITICAL",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()

    assert data["detected_language"] in ("en", "mr", "hi")
    assert data["original_text"] is not None
    # No unmasked name, phone, or exact locality in original_text or complaint_text
    for field_name in ("original_text", "complaint_text", "original_complaint_text"):
        val = data[field_name]
        assert "9876543210" not in val
        assert "Suresh Deshmukh" not in val
        assert "Bahadarpura School Road" not in val
        assert "[REDACTED_PHONE]" in val
        assert "[REDACTED_NAME]" in val
        assert "[REDACTED_LOCALITY]" in val


def test_part_a_detected_language_and_localized_resolution(db_session, citizen_session, officer_headers):
    """
    Part A:
    - Non-English complaint saves detected_language and original_text separately from English complaint_text.
    - Officer resolution updates localize citizen-facing resolution text with English fallback.
    """
    client = TestClient(main.app)
    mr_text = "नांदेड स्टेशन रोडवर सरकारी दवाखान्यासमोर खूप मोठा खड्डा पडला आहे."
    res = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": mr_text,
            "citizen_name": "Gajanan Patil",
            "citizen_contact": citizen_session["phone"],
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "language": "mr",
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    gid = data["grievance_id"]
    assert data["detected_language"] == "mr"
    assert data["original_text"] == mr_text

    # Officer marks Proposed Resolved with standard template -> localized in Marathi
    r_upd = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "Proposed Resolved"},
    )
    assert r_upd.status_code == 200, r_upd.text
    assert "अधिकाऱ्याने" in r_upd.json()["resolution_text"]


def test_part_b_tracer_off_and_redaction_rules(monkeypatch):
    """
    Part B:
    - Tracing is silently off when LANGCHAIN_API_KEY / LANGCHAIN_TRACING_V2 are unset.
    - hide_inputs / hide_outputs strip PII and reduce sensitive payloads to category_id, flags, confidence, decision.
    """
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    assert is_tracing_enabled() is False

    tracer = AgentTracer()
    with tracer.pipeline("grievance_pipeline", inputs={"citizen_name": "Ravi", "original_text": "secret"}) as p:
        p.set_outputs({"ok": True})

    redacted_in = hide_inputs({
        "citizen_name": "Ramesh Kumar",
        "citizen_contact": "9876543210",
        "original_text": "Original Marathi text",
        "broad_location_locality": "Bahadarpura Lane 4",
        "complaint_text": "Contact 9876543210 at test@example.com",
        "category_id": "C001",
    })
    assert redacted_in["citizen_name"] == "[REDACTED]"
    assert redacted_in["citizen_contact"] == "[REDACTED]"
    assert redacted_in["original_text"] == "[REDACTED]"
    assert redacted_in["broad_location_locality"] == "[REDACTED]"
    assert "9876543210" not in json.dumps(redacted_in)
    assert "test@example.com" not in json.dumps(redacted_in)

    sensitive_out = hide_outputs(
        {
            "category_id": "C018",
            "sensitive": True,
            "identity_hiding": True,
            "ai_confidence": 0.94,
            "policy_gate_status": "HUMAN_REVIEW_REQUIRED",
            "complaint_text": "Should never leak",
            "broad_location_taluka": "Kandhar",
        },
        sensitive=True,
    )
    assert sensitive_out == {
        "category_id": "C018",
        "sensitive": True,
        "identity_hiding": True,
        "ai_confidence": 0.94,
        "policy_gate_status": "HUMAN_REVIEW_REQUIRED",
    }


def test_part_c_sensitivity_guard_threshold_and_romanized_terms():
    """
    Part C:
    - Default similarity threshold is 0.60: weak precedents (< 0.60) on exposed-wire complaints
      must NOT flag sensitive.
    - Romanized rishwat, laach, dhamki (and close spellings) trigger keyword_lexicon.
    """
    assert abs(SENSITIVITY_MIN_SIMILARITY - 0.60) < 1e-9

    weak_precedents = [
        {"grievance_id": "HIST-1", "sensitive": True, "similarity": 0.52},
        {"grievance_id": "HIST-2", "sensitive": True, "similarity": 0.58},
        {"grievance_id": "HIST-3", "sensitive": False, "similarity": 0.72},
    ]
    wire_res = assess_sensitivity(
        text="Exposed electrical live wire hanging over main street pole",
        category_sensitive=False,
        intake_sensitive=False,
        intake_identity_hiding=False,
        similar_cases=weak_precedents,
    )
    assert wire_res["triggered"] is False
    assert wire_res["by_precedent"] is False

    strong_precedents = [
        {"grievance_id": "HIST-1", "sensitive": True, "similarity": 0.65},
        {"grievance_id": "HIST-2", "sensitive": True, "similarity": 0.71},
    ]
    strong_res = assess_sensitivity(
        text="Exposed electrical live wire hanging over main street pole",
        similar_cases=strong_precedents,
    )
    assert strong_res["by_precedent"] is True
    assert strong_res["triggered"] is True

    for term in ("rishwat", "rishvat", "rishwatkhor", "laach", "lach", "laachkhor", "dhamki", "dhamkee", "dhamaki", "dhamkiyan"):
        res = assess_sensitivity(f"Officer gave {term} warning")
        assert res["by_keywords"] is True, f"Expected romanized term '{term}' to match"
        assert res["triggered"] is True


def test_chatbot_marathi_station_road_produces_draft_and_missing_location_asks(db_session, citizen_session):
    """
    Bug 3 regression check:
    - Marathi complaint with Devanagari location ('नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे')
      must produce ready_for_confirmation=True and a structured review_card.
    - Complaint missing location must NOT say 'खालील तपशील तपासा' and must set ready_for_confirmation=False.
    """
    client = TestClient(main.app)
    r_ok = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"message": "नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे", "language": "mr"},
    )
    assert r_ok.status_code == 200, r_ok.text
    d_ok = r_ok.json()
    assert d_ok["ready_for_confirmation"] is True
    assert d_ok["review_card"] is not None
    assert d_ok["extracted_state"]["taluka"] == "Nanded"
    assert d_ok["extracted_state"]["locality"] == "Station Road"

    r_missing = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"message": "रस्त्यावर मोठा खड्डा पडला आहे", "language": "mr"},
    )
    assert r_missing.status_code == 200, r_missing.text
    d_miss = r_missing.json()
    assert d_miss["ready_for_confirmation"] is False
    assert d_miss["review_card"] is None
    assert "खालील तपशील" not in d_miss["reply_text"]


def test_intake_audio_without_transcript_returns_error_no_canned_text(db_session, citizen_session):
    """
    Bug 1 regression check:
    - If Gemini cannot transcribe audio and no speech fallback text was provided,
      /api/intake returns an explicit 422 error instead of canned sample text.
    """
    client = TestClient(main.app)
    orig_client = main.intake_agent.client
    main.intake_agent.client = None
    try:
        r = client.post(
            "/api/intake",
            headers=citizen_session["headers"],
            json={"audio_base64": "data:audio/webm;base64," + ("A" * 100), "language": "mr"},
        )
        assert r.status_code == 422, r.text
    finally:
        main.intake_agent.client = orig_client


def test_bug1_chatbot_confirm_saves_fields_and_d020_never_auto_resolves(db_session, citizen_session):
    """
    Bug 1 tests:
    - Confirmed chatbot draft saves English complaint_text, original_text, category, taluka, and locality.
    - Ticket routed to D020 fallback or with weak evidence is NEVER auto-resolved.
    """
    client = TestClient(main.app)
    r_turn = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"message": "नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे", "language": "mr"},
    )
    assert r_turn.status_code == 200, r_turn.text
    d = r_turn.json()
    card = d["review_card"]
    assert card and card["description"] and card["original_text"]

    r_conf = client.post(
        "/api/chatbot/confirm",
        headers=citizen_session["headers"],
        json={
            "session_id": d["session_id"],
            "category_id": card["category_id"],
            "problem_type": card["problem"],
            "description": card["description"],
            "original_text": card["original_text"],
            "taluka": card["taluka"],
            "locality": card["locality"],
            "priority": card["severity"],
        },
    )
    assert r_conf.status_code == 201 or r_conf.status_code == 200, r_conf.text
    gid = r_conf.json()["grievance_id"]
    saved = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    assert saved is not None
    assert saved.complaint_text.strip() != ""
    assert saved.original_text.strip() != ""
    assert saved.broad_location_taluka == "Nanded"
    assert saved.broad_location_locality == "Station Road"
    assert saved.category_id == "C001"

    # D020 fallback category (C028/C029) must never auto-resolve
    r_d020 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "My civic grievance was sent to wrong office desk in Nanded",
            "category_id": "C029",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert r_d020.status_code == 201, r_d020.text
    d020_data = r_d020.json()
    assert d020_data["ai_auto_closed"] is False
    assert "Resolved" not in d020_data["status"]


def test_bug2_department_routing_and_admin_officer_management(db_session, citizen_session, officer_headers):
    """
    Bug 2 & 3 tests:
    - Officer in D001 sees only D001 tickets and gets 403 on D002 ticket; Officer in D002 sees D002 ticket.
    - Admin sees all tickets and can edit/reset-password/toggle officers with audit logging.
    """
    import uuid
    import secrets
    from datetime import datetime
    from models import User, AuditLog
    from auth import hash_password, create_auth_session, AuthPrincipal

    client = TestClient(main.app)

    # Create D001 and D002 tickets
    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Deep road pothole on Station Road Nanded",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r1.status_code == 201, r1.text
    gid_d001 = r1.json()["grievance_id"]

    r2 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Water supply pipeline burst near Vazirabad Nanded",
            "category_id": "C003",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert r2.status_code == 201, r2.text
    gid_d002 = r2.json()["grievance_id"]

    # officer_headers fixture is D001
    r_list_d001 = client.get("/api/grievances", headers=officer_headers)
    assert r_list_d001.status_code == 200
    d001_ids = {t["grievance_id"] for t in r_list_d001.json()}
    assert gid_d001 in d001_ids
    assert gid_d002 not in d001_ids
    assert all(t["department_id"] == "D001" for t in r_list_d001.json())
    assert client.get(f"/api/grievances/{gid_d002}", headers=officer_headers).status_code == 403

    # Create D002 officer
    suffix = uuid.uuid4().hex[:6]
    uname2 = f"off_d002_{suffix}"
    pw2 = secrets.token_urlsafe(12)
    off2 = User(
        user_id=f"USR-TEST-D2-{suffix.upper()}",
        role="officer",
        name="Water Officer",
        username=uname2,
        department_id="D002",
        password_hash=hash_password(pw2),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(off2)
    db_session.commit()
    l2 = client.post("/api/auth/login", json={"identifier": uname2, "password": pw2})
    assert l2.status_code == 200
    h2 = {"Authorization": f"Bearer {l2.json()['token']}"}
    d002_ids = {t["grievance_id"] for t in client.get("/api/grievances", headers=h2).json()}
    assert gid_d002 in d002_ids
    assert gid_d001 not in d002_ids

    # Admin token sees all and can edit & reset password for off2
    adm_tok = create_auth_session(
        db_session,
        AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="admin_test"),
    )
    adm_headers = {"Authorization": f"Bearer {adm_tok}"}
    adm_ids = {t["grievance_id"] for t in client.get("/api/grievances", headers=adm_headers).json()}
    assert gid_d001 in adm_ids and gid_d002 in adm_ids

    r_edit = client.patch(
        f"/api/admin/officers/{off2.user_id}",
        headers=adm_headers,
        json={"name": "Senior Water Officer", "department_id": "D003", "phone": "9823098230"},
    )
    assert r_edit.status_code == 200, r_edit.text
    assert r_edit.json()["department_id"] == "D003"
    assert client.patch(
        f"/api/admin/officers/{off2.user_id}",
        headers=officer_headers,
        json={"name": "Blocked"},
    ).status_code == 403

    r_pw = client.post(
        f"/api/admin/officers/{off2.user_id}/reset-password",
        headers=adm_headers,
        json={"new_password": "NewStrongPass#9"},
    )
    assert r_pw.status_code == 200
    assert "NewStrongPass" not in r_pw.text
    assert client.post("/api/auth/login", json={"identifier": uname2, "password": "NewStrongPass#9"}).status_code == 200

    # Voice cleanup endpoint requires auth and falls back safely to raw transcript without client
    assert client.post("/api/voice/cleanup", json={"transcript": "रस्त्यावर खड्डा आहे", "language": "mr"}).status_code == 401
    r_vc = client.post(
        "/api/voice/cleanup",
        headers=citizen_session["headers"],
        json={"transcript": "रस्त्यावर खड्डा आहे", "language": "mr"},
    )
    assert r_vc.status_code == 200
    assert r_vc.json()["cleaned_text"] != ""


def test_bug6_bribery_complaints_map_to_sensitive_category_held_masked_generic(db_session, citizen_session):
    """
    Bug 6 tests:
    - Hindi, Marathi, and Romanized bribery complaints (रिश्वत, लाच, rishwat, laach)
      map to the sensitive category from category master (not D020), and are held, masked, and generic.
    """
    client = TestClient(main.app)
    samples = [
        "कार्यालय अधिकारी से रिश्वत मांग रहा है, मेरा नाम Suresh Deshmukh और फोन 9876543210 है।",
        "अधिकारी प्रमाणपत्रासाठी लाच मागत आहे, पत्ता Bahadarpura Nanded.",
        "Clerk demanding rishwat at counter in Mukhed",
        "Officer asking laach to clear file in Nanded",
    ]
    for msg in samples:
        res = client.post(
            "/api/grievances",
            headers=citizen_session["headers"],
            json={
                "complaint_text": msg,
                "citizen_name": "Suresh Deshmukh",
                "citizen_contact": "9876543210",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Bahadarpura",
            },
        )
        assert res.status_code == 201, res.text
        data = res.json()
        assert data["department_id"] != "D020", f"Bribery complaint mapped to D020: {msg}"
        assert data["category_id"] not in ("C028", "C029")
        assert data["sensitive"] is True
        assert data["identity_hiding"] is True
        assert data["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
        assert data["status"] == "Pending Review"
        assert data["ai_auto_closed"] is False
        assert data["citizen_name"] == "[ANONYMOUS_CITIZEN]"
        assert data["citizen_contact"] == "[CONFIDENTIAL_PROTECTED]"
        assert "Confidential" in (data["ai_summary"] or "")
        assert "Suresh Deshmukh" not in (data["ai_summary"] or "")
        assert "9876543210" not in (data["complaint_text"] or "")


def test_cross_script_name_masking_hindi_and_english_translation(db_session, citizen_session, officer_headers):
    """
    Sensitive/anonymous tickets must mask the complainant's name across scripts:
    - Hindi/Devanagari account name hides its English transliteration in translations.
    - Self-introduced Hindi name hides its transliterated English name even when account name is anonymous/different.
    - English/Latin account name hides its Devanagari transliteration while keeping unrelated accused names intact.
    - Existing DB rows with leaked translated names are masked at display time without altering the DB row.
    """
    from agents.policy_gate_agent import PolicyGateAgent, extract_self_intro_names
    from auth import AuthPrincipal, create_auth_session
    from models import User
    from schemas import GrievanceCreate

    pa = PolicyGateAgent()

    # 1. Hindi citizen_name -> masks both Hindi original and English transliteration
    hi_name = "सुनीता वर्मा"
    hi_orig = "मेरा नाम सुनीता वर्मा है। अधिकारी मुझसे रिश्वत मांग रहा है।"
    en_trans = "My name is Sunita Verma. An officer is demanding a bribe from me."
    en_third_person = "Sunita Varma reports that an officer is demanding a bribe."

    masked_hi = pa.mask_pii(hi_orig, citizen_name=hi_name)["masked_text"]
    masked_en = pa.mask_pii(en_trans, citizen_name=hi_name)["masked_text"]
    masked_en_var = pa.mask_pii(en_third_person, citizen_name=hi_name)["masked_text"]
    assert "सुनीता" not in masked_hi and "वर्मा" not in masked_hi
    assert "[REDACTED_NAME]" in masked_hi
    assert "Sunita" not in masked_en and "Verma" not in masked_en
    assert "[REDACTED_NAME]" in masked_en
    assert "Sunita" not in masked_en_var and "Varma" not in masked_en_var
    assert "[REDACTED_NAME]" in masked_en_var

    # 2. Self-intro extraction bridges Hindi original -> third-person English translation even without citizen_name
    extracted = extract_self_intro_names("मेरा नाम कविता जोशी है। मुझे रिश्वत मांगी गई।")
    assert any("कविता" in n for n in extracted)
    masked_bridge = pa.mask_pii(
        "Kavita Joshi reported that a bribe was demanded.",
        citizen_name="[ANONYMOUS_CITIZEN]",
        extra_names=extracted,
    )["masked_text"]
    assert "Kavita" not in masked_bridge and "Joshi" not in masked_bridge
    assert "[REDACTED_NAME]" in masked_bridge

    # 3. Stopwords / common English phrases and unrelated accused names must not be over-redacted
    safe_txt = "I am afraid to report this bribe. This is urgent. Rameshwar Patil sent a message."
    masked_safe = pa.mask_pii(safe_txt, citizen_name="सुरेश देशमुख")["masked_text"]
    assert "I am afraid" in masked_safe
    assert "This is urgent" in masked_safe
    assert "Rameshwar Patil" in masked_safe
    assert "sent" in masked_safe

    # 4. Latin citizen_name masks Devanagari transliteration
    masked_dev = pa.mask_pii("मैं सुरेश देशमुख बोल रहा हूँ, मुझे धमकी मिली।", citizen_name="Suresh Deshmukh")["masked_text"]
    assert "सुरेश" not in masked_dev and "देशमुख" not in masked_dev
    assert "[REDACTED_NAME]" in masked_dev

    # 5. End-to-end NEW sensitive ticket: Hindi original + English translation containing transliterated name
    auth_user = AuthPrincipal(
        user_id=citizen_session["user"]["user_id"],
        role="citizen",
        name=hi_name,
        username=citizen_session["phone"],
        phone=citizen_session["phone"],
    )
    created = main.create_grievance_internal(
        payload=GrievanceCreate(
            complaint_text="मेरा नाम सुनीता वर्मा है। क्लर्क रिश्वत मांग रहा है।",
            citizen_name=hi_name,
            citizen_contact=citizen_session["phone"],
            category_id="C018",
            broad_location_taluka="Nanded",
            broad_location_locality="Private Lane 9",
        ),
        db=db_session,
        current_user=auth_user,
        detected_lang_override="hi",
        original_text_override="मेरा नाम सुनीता वर्मा है। क्लर्क रिश्वत मांग रहा है।",
        english_description_override="Sunita Verma reports that a clerk demanded a bribe in Private Lane 9.",
    )
    for field_name in ("complaint_text", "original_text", "original_complaint_text", "ai_summary"):
        val = getattr(created, field_name) or ""
        assert "सुनीता" not in val, f"Hindi first name leaked in {field_name}: {val}"
        assert "वर्मा" not in val, f"Hindi last name leaked in {field_name}: {val}"
        assert "Sunita" not in val, f"English first name leaked in {field_name}: {val}"
        assert "Verma" not in val, f"English last name leaked in {field_name}: {val}"
    assert "[REDACTED_NAME]" in created.complaint_text
    assert "[REDACTED_NAME]" in created.original_text
    assert created.citizen_name == "[ANONYMOUS_CITIZEN]"

    # 6. End-to-end EXISTING leaked DB row: GET /api/grievances & GET /api/grievances/{id} mask at display time without DB write
    leaked_uid = "USR-HI-LEAK-01"
    if not db_session.query(User).filter(User.user_id == leaked_uid).first():
        db_session.add(User(
            user_id=leaked_uid,
            role="citizen",
            name="सुनीता वर्मा",
            username="sunita_leak_test",
            phone="9900112233",
            password_hash="hashed_pw_unused",
            is_active=True,
            created_at="2026-01-01 00:00:00",
        ))
    leaked_gid = "GRV-LEAK-DISPLAY-01"
    existing = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == leaked_gid).first()
    if existing:
        db_session.delete(existing)
        db_session.commit()
    db_session.add(LiveGrievance(
        grievance_id=leaked_gid,
        complaint_text="Sunita Verma reports that a clerk demanded a bribe.",
        original_text="मेरा नाम सुनीता वर्मा है। क्लर्क रिश्वत मांग रहा है।",
        original_complaint_text="मेरा नाम सुनीता वर्मा है। क्लर्क रिश्वत मांग रहा है।",
        ai_summary="Sunita Verma bribery complaint.",
        category_id="C018",
        category="Corruption & Bribery",
        subcategory="Bribe Demand",
        department_id="D001",
        district="Nanded",
        broad_location_taluka="Nanded",
        broad_location_locality="District Area",
        submission_date="2026-12-20 10:00:00",
        status="Pending Review",
        priority="CRITICAL",
        sla_days=3,
        sensitive=True,
        identity_hiding=True,
        ai_auto_closed=False,
        citizen_name="[ANONYMOUS_CITIZEN]",
        citizen_contact="[CONFIDENTIAL_PROTECTED]",
        citizen_user_id=leaked_uid,
        original_language="hi",
        detected_language="hi",
        policy_gate_status="HUMAN_REVIEW_REQUIRED",
    ))
    db_session.commit()

    client = TestClient(main.app)
    r_list = client.get("/api/grievances", headers=officer_headers)
    assert r_list.status_code == 200, r_list.text
    row_list = next(t for t in r_list.json() if t["grievance_id"] == leaked_gid)
    for field_name in ("complaint_text", "original_text", "original_complaint_text", "ai_summary"):
        val = row_list[field_name] or ""
        assert "Sunita" not in val and "Verma" not in val, f"Leaked English name in list {field_name}: {val}"
        assert "सुनीता" not in val and "वर्मा" not in val, f"Leaked Hindi name in list {field_name}: {val}"

    r_detail = client.get(f"/api/grievances/{leaked_gid}", headers=officer_headers)
    assert r_detail.status_code == 200, r_detail.text
    row_detail = r_detail.json()
    for field_name in ("complaint_text", "original_text", "original_complaint_text", "ai_summary"):
        val = row_detail[field_name] or ""
        assert "Sunita" not in val and "Verma" not in val, f"Leaked English name in detail {field_name}: {val}"
        assert "सुनीता" not in val and "वर्मा" not in val, f"Leaked Hindi name in detail {field_name}: {val}"

    # Verify DB row itself was NOT modified by GET requests
    db_session.expire_all()
    raw_row = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == leaked_gid).first()
    assert "Sunita Verma" in raw_row.complaint_text
    assert "सुनीता वर्मा" in raw_row.original_text


def test_complainant_label_redacted_at_display_time_without_hiding_accused(db_session, officer_headers):
    """
    Regression for GRV-LIVE-0002 shape:
    - Hindi original already stores [REDACTED_NAME].
    - English text has "Complainant <Name> (Phone: ...) reports that <Accused Official> ..."
    - Linked User.name does NOT match <Name>.
    - Display-time masking on GET /api/grievances and GET /api/grievances/{id} must hide <Name>,
      keep the accused official's name visible, and leave the DB row unchanged.
    """
    from agents.policy_gate_agent import PolicyGateAgent
    from models import User

    pa = PolicyGateAgent()
    # Unit checks for "The complainant", comma form, and non-matching verb form
    t_comma = "The complainant, Anita Deshmukh, reported that Inspector Vijay Mane took a bribe."
    m_comma = pa.mask_pii(t_comma, citizen_name="[ANONYMOUS_CITIZEN]")["masked_text"]
    assert "Anita" not in m_comma and "Deshmukh" not in m_comma
    assert "[REDACTED_NAME]" in m_comma
    assert "Vijay Mane" in m_comma

    t_verb = "The complainant reports that Inspector Vijay Mane demanded a bribe."
    m_verb = pa.mask_pii(t_verb, citizen_name="[ANONYMOUS_CITIZEN]")["masked_text"]
    assert "complainant reports" in m_verb.lower()
    assert "Vijay Mane" in m_verb

    # Exact GRV-LIVE-0002 style DB row with mismatched linked User.name
    mismatch_uid = "USR-MISMATCH-0002"
    if not db_session.query(User).filter(User.user_id == mismatch_uid).first():
        db_session.add(User(
            user_id=mismatch_uid,
            role="citizen",
            name="Completely Different Name",
            username="mismatch_0002",
            phone="9111222333",
            password_hash="hashed_pw_unused",
            is_active=True,
            created_at="2026-01-01 00:00:00",
        ))
    gid = "GRV-LIVE-0002-TEST"
    existing = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    if existing:
        db_session.delete(existing)
        db_session.commit()
    db_session.add(LiveGrievance(
        grievance_id=gid,
        complaint_text="Complainant Rohan Kulkarni (Phone: 9876543210) reports that official Rameshwar Patil demanded a bribe.",
        original_text="मेरा नाम [REDACTED_NAME] है। अधिकारी रामेश्वर पाटिल रिश्वत मांग रहा है।",
        original_complaint_text="मेरा नाम [REDACTED_NAME] है। अधिकारी रामेश्वर पाटिल रिश्वत मांग रहा है।",
        ai_summary="The complainant Rohan Kulkarni alleges bribery by official Rameshwar Patil.",
        category_id="C018",
        category="Corruption & Bribery",
        subcategory="Bribe Demand",
        department_id="D001",
        district="Nanded",
        broad_location_taluka="Nanded",
        broad_location_locality="District Area",
        submission_date="2026-12-26 10:00:00",
        status="Pending Review",
        priority="CRITICAL",
        sla_days=3,
        sensitive=True,
        identity_hiding=True,
        ai_auto_closed=False,
        citizen_name="[ANONYMOUS_CITIZEN]",
        citizen_contact="[CONFIDENTIAL_PROTECTED]",
        citizen_user_id=mismatch_uid,
        original_language="hi",
        detected_language="hi",
        policy_gate_status="HUMAN_REVIEW_REQUIRED",
    ))
    db_session.commit()

    client = TestClient(main.app)

    r_list = client.get("/api/grievances", headers=officer_headers)
    assert r_list.status_code == 200, r_list.text
    row_list = next(t for t in r_list.json() if t["grievance_id"] == gid)
    for field_name in ("complaint_text", "ai_summary"):
        val = row_list[field_name] or ""
        assert "Rohan" not in val and "Kulkarni" not in val, f"Leaked complainant in list {field_name}: {val}"
        assert "[REDACTED_NAME]" in val
        assert "Rameshwar Patil" in val, f"Accused official hidden in list {field_name}: {val}"
    assert "9876543210" not in row_list["complaint_text"]

    r_detail = client.get(f"/api/grievances/{gid}", headers=officer_headers)
    assert r_detail.status_code == 200, r_detail.text
    row_detail = r_detail.json()
    for field_name in ("complaint_text", "ai_summary"):
        val = row_detail[field_name] or ""
        assert "Rohan" not in val and "Kulkarni" not in val, f"Leaked complainant in detail {field_name}: {val}"
        assert "[REDACTED_NAME]" in val
        assert "Rameshwar Patil" in val, f"Accused official hidden in detail {field_name}: {val}"
    assert "9876543210" not in row_detail["complaint_text"]

    # Confirm DB row itself was untouched
    db_session.expire_all()
    raw_row = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    assert "Rohan Kulkarni" in raw_row.complaint_text
    assert "Rohan Kulkarni" in raw_row.ai_summary
    assert "Rameshwar Patil" in raw_row.complaint_text
