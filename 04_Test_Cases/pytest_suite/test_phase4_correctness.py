"""
Phase 4 Core Feature Correctness tests and evaluations.
Task 4.1: Remove silent "Nanded" taluka default; ask citizen when taluka is missing.
"""

import main
import chatbot_routes
from fastapi.testclient import TestClient


def test_phase4_1_mukhed_complaint_routes_to_mukhed(db_session, citizen_session, monkeypatch):
    """Mukhed complaint in chatbot, intake, and grievance creation preserves taluka='Mukhed'."""
    monkeypatch.setattr(main.intake_agent, "client", None)
    monkeypatch.setattr(chatbot_routes.chatbot_agent, "client", None)

    client = TestClient(main.app)

    r_chat = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"message": "मुखेड मुख्य रस्त्यावर मोठा खड्डा पडला आहे", "language": "mr"},
    )
    assert r_chat.status_code == 200, r_chat.text
    d = r_chat.json()
    assert d["ready_for_confirmation"] is True
    assert d["extracted_state"]["taluka"] == "Mukhed"
    assert d["review_card"]["taluka"] == "Mukhed"

    r_intake = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={"text": "Broken water pipe near Main Market in Mukhed", "language": "en"},
    )
    assert r_intake.status_code == 200, r_intake.text
    assert r_intake.json()["broad_location_taluka"] == "Mukhed"

    r_post = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Garbage heap overflowing near Bus Stand in Mukhed",
            "broad_location_locality": "Bus Stand",
        },
    )
    assert r_post.status_code == 201, r_post.text
    assert r_post.json()["broad_location_taluka"] == "Mukhed"


def test_phase4_1_locality_only_complaint_asks_for_taluka_no_nanded_default(db_session, citizen_session, monkeypatch):
    """
    Locality-only complaints must NEVER silently default to Nanded:
    - Chatbot keeps taluka empty, sets ready_for_confirmation=False, includes 'taluka' in missing_fields,
      asks the citizen which taluka it belongs to, and completes once citizen replies with 'Mukhed'.
    - /api/intake returns broad_location_taluka=None and asks for Taluka in missing_details.
    - POST /api/grievances without taluka stores 'Unspecified' + HUMAN_REVIEW_REQUIRED (never 'Nanded').
    """
    monkeypatch.setattr(main.intake_agent, "client", None)
    monkeypatch.setattr(chatbot_routes.chatbot_agent, "client", None)

    client = TestClient(main.app)

    # Marathi locality-only complaint
    r_mr = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"message": "स्टेशन रोडवर मोठा खड्डा पडला आहे", "language": "mr"},
    )
    assert r_mr.status_code == 200, r_mr.text
    d_mr = r_mr.json()
    assert d_mr["ready_for_confirmation"] is False
    assert d_mr["review_card"] is None
    assert "taluka" in d_mr["missing_fields"]
    assert not d_mr["extracted_state"].get("taluka")
    assert "कोणत्या तालुक्यात" in d_mr["reply_text"] or "तालुका" in d_mr["reply_text"]

    # English locality-only complaint -> Turn 1 asks taluka -> Turn 2 provides 'Mukhed'
    r_en1 = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"message": "Large pothole on Station Road causing traffic hazard", "language": "en"},
    )
    assert r_en1.status_code == 200, r_en1.text
    d_en1 = r_en1.json()
    assert d_en1["ready_for_confirmation"] is False
    assert "taluka" in d_en1["missing_fields"]
    assert not d_en1["extracted_state"].get("taluka")
    assert "taluka" in d_en1["reply_text"].lower()

    r_en2 = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"session_id": d_en1["session_id"], "message": "Mukhed", "language": "en"},
    )
    assert r_en2.status_code == 200, r_en2.text
    d_en2 = r_en2.json()
    assert d_en2["ready_for_confirmation"] is True
    assert d_en2["review_card"]["taluka"] == "Mukhed"

    # /api/intake on locality-only text
    r_intake = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={"text": "Large pothole on Station Road", "language": "en"},
    )
    assert r_intake.status_code == 200, r_intake.text
    in_json = r_intake.json()
    assert in_json["broad_location_taluka"] is None
    assert any("taluka" in item.lower() for item in in_json["missing_details"])

    # Server POST /api/grievances on locality-only complaint (no taluka anywhere)
    r_srv = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Open sewage drain overflowing at Shivaji Nagar",
            "broad_location_locality": "Shivaji Nagar",
        },
    )
    assert r_srv.status_code == 201, r_srv.text
    srv = r_srv.json()
    assert srv["broad_location_taluka"] != "Nanded"
    assert srv["broad_location_taluka"] == "Unspecified"
    assert srv["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
    assert srv["status"] == "Pending Review"
    assert "taluka" in (srv["policy_gate_reason"] or "").lower()


def test_phase4_2_language_detection_40_messages(db_session, citizen_session, monkeypatch):
    """
    Task 4.2: Romanized Marathi & Hindi language detection (CM-04 case) and
    40-message evaluation across Devanagari, Romanized, English, and Code-Mixed.
    """
    from agents.incident_extractor import detect_language

    eval_dataset = [
        # --- 10 Devanagari (5 mr, 5 hi) ---
        ("devanagari", "नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे.", "mr"),
        ("devanagari", "आमच्या भागात गेल्या तीन दिवसांपासून पाणी येत नाही.", "mr"),
        ("devanagari", "मुखेड बाजारपेठेत कचरा साचला असून दुर्गंधी येत आहे.", "mr"),
        ("devanagari", "सरकारी दवाखान्यासमोर पथदिवे बंद आहेत.", "mr"),
        ("devanagari", "तलाठी कार्यालयात कामासाठी लाच मागितली आहे.", "mr"),
        ("devanagari", "नांदेड़ स्टेशन रोड पर बड़ा गड्ढा हो गया है।", "hi"),
        ("devanagari", "हमारे मोहल्ले में तीन दिनों से पानी नहीं आ रहा है।", "hi"),
        ("devanagari", "सरकारी अस्पताल के सामने बिजली का खंभा टूट गया है।", "hi"),
        ("devanagari", "बस स्टैंड के पास कचरा पड़ा है और बदबू आ रही है।", "hi"),
        ("devanagari", "कार्यालय में प्रमाण पत्र के लिए रिश्वत मांगी गई।", "hi"),

        # --- 10 Romanized (5 mr, 5 hi) ---
        ("romanized", "Amchya gallit 4 divas pasun paani yet nahi aahe.", "mr"),
        ("romanized", "Rastyavar khup motha khadda padla ahe krupaya lavkar durusti kara.", "mr"),
        ("romanized", "Mukhed davakhanajaval kachra sachla ahe ani durgandhi yetey.", "mr"),
        ("romanized", "Ratriche pathdive band aahet mhanun apghat hotoy.", "mr"),
        ("romanized", "Talathi office madhe kamasathi laach magitli ahe.", "mr"),
        ("romanized", "Hamare mohalle mein teen din se paani nahi aa raha hai.", "hi"),
        ("romanized", "Sadak par bahut bada gaddha ho gaya hai kripaya theek karo.", "hi"),
        ("romanized", "Bijli ka khamba toot gaya hai aur taar neeche gir gaya hai.", "hi"),
        ("romanized", "Bas stand ke paas kachra pada hai aur bahut badbu aa rahi hai.", "hi"),
        ("romanized", "Ration shop wala anaj dene ke liye rishwat maang raha hai.", "hi"),

        # --- 10 English ---
        ("english", "Large pothole on Station Road in Nanded causing traffic jam.", "en"),
        ("english", "Water supply pipeline has been leaking near Main Market in Mukhed.", "en"),
        ("english", "Streetlights are not working in Shivaji Nagar for five nights.", "en"),
        ("english", "Garbage collection van did not arrive in Taroda this week.", "en"),
        ("english", "Exposed live electrical wire hanging near the primary school gate.", "en"),
        ("english", "Overflowing sewage drain beside Degloor Bus Stand needs cleaning.", "en"),
        ("english", "Delay in issuing income certificate at the Tehsil office in Bhokar.", "en"),
        ("english", "Stray dogs near the government hospital entrance pose safety risk.", "en"),
        ("english", "Canal water supply is blocked near Kandhar agriculture farms.", "en"),
        ("english", "Bridge railing is broken on the main highway after heavy rain.", "en"),

        # --- 10 Code-Mixed (CM-04 style: 5 mr-en, 5 hi-en) ---
        ("mixed", "CM-04: Station Road var khup motha khadda aahe please repair kara.", "mr"),
        ("mixed", "Amchya area madhe garbage collection regular hot nahi aahe.", "mr"),
        ("mixed", "Hospital javal water pipeline futli ahe urgent action ghya.", "mr"),
        ("mixed", "School samor streetlight band ahe night time safety issue hotoy.", "mr"),
        ("mixed", "Municipal office madhe officer ne file clear karayla paise magitli ahe.", "mr"),
        ("mixed", "Main market ke paas streetlight band hai, please fix it urgently.", "hi"),
        ("mixed", "Railway station road par heavy pothole hai accident ho raha hai.", "hi"),
        ("mixed", "Hamare ward mein drinking water problem bahut serious hai.", "hi"),
        ("mixed", "Govt hospital gate ke saamne drainage block ho gaya hai clean karo.", "hi"),
        ("mixed", "Local office mein clerk ne certificate ke liye bribe maangi hai.", "hi"),
    ]

    assert len(eval_dataset) == 40
    by_bucket = {}
    misses = []
    correct = 0

    for bucket, text, expected in eval_dataset:
        pred = detect_language(text)
        by_bucket.setdefault(bucket, [0, 0])
        by_bucket[bucket][1] += 1
        if pred == expected:
            correct += 1
            by_bucket[bucket][0] += 1
        else:
            misses.append((bucket, expected, pred, text))

    print(f"\n[LANG EVAL] Overall: {correct}/{len(eval_dataset)} ({100.0 * correct / len(eval_dataset):.1f}%)")
    for b, (ok, tot) in by_bucket.items():
        print(f"  - {b:<11}: {ok}/{tot} ({100.0 * ok / tot:.1f}%)")
    if misses:
        print(f"  - Misses: {misses}")

    assert correct >= 38, f"Language accuracy too low: {correct}/40, misses={misses}"

    # Verify Romanized CM-04 flow through /api/intake (with Gemini offline)
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)
    r_cm04 = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={"text": "Station Road var Nanded madhe khup motha khadda aahe please repair kara", "language": "auto"},
    )
    assert r_cm04.status_code == 200, r_cm04.text
    assert r_cm04.json()["detected_language"] == "mr"


def test_phase4_3_category_accuracy_60_complaints(db_session, monkeypatch):
    """
    Task 4.3: Measure category accuracy on 60 fresh multilingual complaints across categories.
    Reports overall accuracy, per-category accuracy, and every wrong prediction.
    """
    from collections import defaultdict
    monkeypatch.setattr(main.intake_agent, "client", None)

    cases = [
        # C001 (3)
        ("Deep potholes on Station Road in Nanded damaging vehicles.", "C001"),
        ("मुखेड मुख्य रस्त्यावर मोठे खड्डे पडले आहेत.", "C001"),
        ("Bhokar highway par sadak toot gayi hai aur bade gaddhe hain.", "C001"),
        # C002 (2)
        ("Broken footpath tiles near Market Road in Nanded making walking unsafe.", "C002"),
        ("Sidewalk near civil hospital is damaged and encroached.", "C002"),
        # C003 (3)
        ("Main water supply pipeline is leaking heavily in Mukhed.", "C003"),
        ("वजीराबाद येथे पिण्याच्या पाण्याची पाईपलाईन फुटली आहे.", "C003"),
        ("Degloor mein pani ki pipeline se lagatar leakage ho raha hai.", "C003"),
        # C004 (2)
        ("Irregular water supply in Shivaji Nagar Nanded, no tap water for 4 days.", "C004"),
        ("आमच्या भागात आठवड्यातून फक्त दोन दिवस अनियमित पाणीपुरवठा होत आहे.", "C004"),
        # C005 (2)
        ("Foul-smelling muddy drinking water coming from taps in Biloli.", "C005"),
        ("Water quality concern: contaminated yellow water supplied in Loha.", "C005"),
        # C006 (2)
        ("Garbage collection van missed our ward for five consecutive days in Nanded.", "C006"),
        ("घरोघरचा कचरा गाडी सहा दिवसांपासून कचरा उचलायला आली नाही.", "C006"),
        # C007 (2)
        ("Huge open garbage dump piled up near Degloor Bus Stand.", "C007"),
        ("कंधार बाजारपेठेत उघड्यावर कचऱ्याचा ढीग साचला आहे.", "C007"),
        # C008 (3)
        ("Blocked drainage line causing dirty sewage overflow in Taroda Nanded.", "C008"),
        ("पावसाचे सांडपाणी तुंबलेल्या गटारीतून रस्त्यावर वाहत आहे.", "C008"),
        ("Naali jaam hone se sadak par ganda paani bhar gaya hai.", "C008"),
        # C009 (3)
        ("Streetlights have not been working in Vishnupuri Nanded for two weeks.", "C009"),
        ("मुखेड रस्त्यावरील पथदिवे बंद असल्याने रात्री अंधार असतो.", "C009"),
        ("Ward 4 mein street light kharab hai aur raat ko andhera rehta hai.", "C009"),
        # C010 (2)
        ("Exposed live electric wire hanging dangerously near Bhokar chowk.", "C010"),
        ("ट्रान्सफॉर्मरजवळ उघडी विजेची तार लटकत असून धोका आहे.", "C010"),
        # C011 (2)
        ("Doctor absent and medicine stock empty at Primary Health Centre Kinwat.", "C011"),
        ("सरकारी आरोग्य केंद्रात उपचार व औषधे वेळेवर मिळत नाहीत.", "C011"),
        # C012 (2)
        ("Unsafe public sanitation condition and dirty public toilet at Nanded depot.", "C012"),
        ("सार्वजनिक स्वच्छतागृहात प्रचंड अस्वच्छता व संसर्गाचा धोका आहे.", "C012"),
        # C013 (2)
        ("Caste and income certificate application delayed for 3 weeks at Hadgaon tehsil.", "C013"),
        ("तहसील कार्यालयात उत्पन्नाचा दाखला मिळण्यास अनावश्यक विलंब होत आहे.", "C013"),
        # C014 (2)
        ("7/12 land record mutation entry correction pending at Kandhar talathi office.", "C014"),
        ("सातबारा उताऱ्यावर जमीन नोंदणी दुरुस्ती प्रलंबित आहे.", "C014"),
        # C015 (2)
        ("Gram panchayat office in Mudkhed village not providing birth certificate.", "C015"),
        ("ग्रामपंचायतीकडून गावातील नियमित नागरी सेवा मिळत नाहीत.", "C015"),
        # C016 (2)
        ("Broken benches and overgrown weeds in the Nanded municipal public park.", "C016"),
        ("सार्वजनिक उद्यानाची देखभाल नसल्याने खेळणी तुटली आहेत.", "C016"),
        # C017 (2)
        ("Evening harassment and stalking near women hostel in Nanded.", "C017"),
        ("महिलांच्या सुरक्षिततेसाठी बस स्थानकाजवळ त्वरित गस्त वाढवावी.", "C017"),
        # C018 (2)
        ("Harassment and safety threat to school children near Biloli primary school.", "C018"),
        ("शाळकरी मुलांच्या सुरक्षेबाबत गंभीर तक्रार आहे, त्वरित बाल संरक्षण मदत हवी.", "C018"),
        # C019 (2)
        ("Old-age pension and social welfare scheme benefit delayed for four months.", "C019"),
        ("वृद्धापकाळ निवृत्तीवेतन योजनेचा अर्ज अद्याप मंजूर झालेला नाही.", "C019"),
        # C020 (2)
        ("Government school roof leaking and benches broken in Ardhapur.", "C020"),
        ("सरकारी जिल्हा परिषद शाळेची इमारत व वर्गखोली दुरुस्तीची गरज आहे.", "C020"),
        # C021 (2)
        ("Bus stop shelter damaged and public bus service irregular at Naigaon.", "C021"),
        ("बस थांब्याचे छत तुटले असून प्रवाशांना उन्हात उभे राहावे लागते.", "C021"),
        # C022 (2)
        ("Crop advisory and subsidized seeds distribution delayed at Umri krishi kendra.", "C022"),
        ("शेतकऱ्यांना खते व बियाणे कृषी सेवा केंद्रात वेळेवर मिळत नाहीत.", "C022"),
        # C023 (2)
        ("Irrigation canal gate jammed blocking water to Dharmabad farms.", "C023"),
        ("शेती सिंचनासाठी कालवा दुरुस्त करून पाणी सोडण्यात यावे.", "C023"),
        # C024 (2)
        ("Stray dogs menacing pedestrians and veterinary clinic closed in Mahur.", "C024"),
        ("पशुवैद्यकीय दवाखान्यात डॉक्टरांची अनुपस्थिती व भटक्या कुत्र्यांचा त्रास.", "C024"),
        # C025 (2)
        ("Ration shop dealer refusing grain quota and overcharging in Himayatnagar.", "C025"),
        ("स्वस्त धान्य रेशन दुकानात धान्य कमी दिले जाते व जादा पैसे घेतात.", "C025"),
        # C026 (2)
        ("Local clerk demanding Rs 2000 bribe to clear file in Nanded office.", "C026"),
        ("कर्मचाऱ्याने कामासाठी लाच मागितली आणि तक्रार मागे घेण्याची धमकी दिली.", "C026"),
        # C027 (2)
        ("Severe storm uprooted trees and flooded houses in Kinwat taluka.", "C027"),
        ("वादळी वाऱ्यामुळे घरे व पिकांचे नुकसान झाले असून आपत्ती मदत हवी आहे.", "C027"),
        # C030 (2)
        ("Confidential medical service access denied at Nanded hospital maternity ward.", "C030"),
        ("रुग्णालयातील गोपनीय वैद्यकीय उपचार सेवेत अडथळा आणला जात आहे.", "C030"),
    ]
    assert len(cases) == 60

    per_cat = defaultdict(lambda: [0, 0])
    wrong = []
    correct = 0

    for text, expected in cases:
        res = main.intake_agent.process_intake(text=text, db=db_session)
        pred = res["category_id_suggestion"]
        per_cat[expected][1] += 1
        if pred == expected:
            correct += 1
            per_cat[expected][0] += 1
        else:
            wrong.append((expected, pred, text))

    print(f"\n[CATEGORY EVAL] Overall: {correct}/{len(cases)} ({100.0 * correct / len(cases):.1f}%)")
    for cid in sorted(per_cat.keys()):
        ok, tot = per_cat[cid]
        print(f"  - {cid}: {ok}/{tot} ({100.0 * ok / tot:.1f}%)")
    print(f"[CATEGORY EVAL] Wrong predictions ({len(wrong)}):")
    for exp, prd, txt in wrong:
        print(f"  * exp={exp} pred={prd} | {txt}")

    assert correct >= 50, f"Category accuracy too low: {correct}/60"


def test_phase4_4_duplicate_detection_60_pairs(db_session, monkeypatch):
    """
    Task 4.4: 60-pair labelled duplicate benchmark across cross-language true duplicates,
    hard negatives, near-duplicates, different talukas, cluster purity, and anti-chaining.
    Supports both Gemini OFF (default pytest) and real Gemini ON via SAMADHAN_RUN_GEMINI_DUP_EVAL=1.
    """
    import os
    from datetime import datetime, timedelta
    from agents.multilingual_embedder import MultilingualEmbedder
    from agents.incident_matcher import IncidentMatchingPipeline
    from tests.test_incident_matching_evaluation import MockTicket, MockSession
    from models import LiveGrievance

    use_gemini = os.getenv("SAMADHAN_RUN_GEMINI_DUP_EVAL", "").strip() == "1"
    if not use_gemini:
        monkeypatch.setattr(main.intake_agent, "client", None)

    embedder = MultilingualEmbedder()
    pipeline = IncidentMatchingPipeline(embedder=embedder)

    now = datetime.now()
    h18 = (now - timedelta(hours=18)).strftime("%Y-%m-%d %H:%M:%S")
    h96 = (now - timedelta(hours=96)).strftime("%Y-%m-%d %H:%M:%S")

    # 60 labelled pairs: (new_text, candidate_MockTicket, new_taluka, is_positive, bucket)
    pairs = [
        # --- True cross-language & same-incident duplicates (24 pairs) ---
        ("There is a huge pothole outside the government hospital gate in Nanded.", MockTicket("D-01", "सरकारी दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे.", taluka="Nanded", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("सरकारी अस्पताल के पास सड़क में गहरा गड्ढा है, बाइक गिर रही है।", MockTicket("D-02", "Deep dangerous pothole near government hospital entrance in Nanded.", taluka="Nanded", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Government hospital samor rastyavar motha khadda padla aahe.", MockTicket("D-03", "Large pothole on road near civil hospital in Nanded.", taluka="Nanded", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Two-wheelers are slipping due to deep road pothole near Nanded civil hospital.", MockTicket("D-04", "सरकारी दवाखान्याजवळ रस्त्यावर खड्डा पडल्याने दुचाकी घसरत आहेत.", taluka="Nanded", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Main water drinking pipeline ruptured near railway station Nanded.", MockTicket("D-05", "रेल्वे स्टेशनजवळ पिण्याच्या पाण्याची पाईपलाईन फुटली आहे.", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("रेलवे स्टेशन के सामने पानी की पाइपलाइन से भारी रिसाव हो रहा है।", MockTicket("D-06", "Water pipeline leaking continuously outside Nanded railway station.", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("रेल्वे स्टेशनवर पाण्याचा पाईप फुटून पाणी वाया जात आहे.", MockTicket("D-07", "रेलवे स्टेशन के पास पानी की पाइपलाइन फट गई है।", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Drainage overflow in Shivaji Nagar Nanded near market creating foul smell.", MockTicket("D-08", "शिवाजी नगर भाजी मंडई जवळ गटार तुंबले असून सांडपाणी वाहत आहे.", taluka="Nanded", category="Drainage and Flooding", category_id="C008", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("शिवाजी नगर मार्केट के पास नाली जाम हो गई है और गंदा पानी बह रहा है।", MockTicket("D-09", "Sewage drain blocked near Shivaji Nagar market in Nanded.", taluka="Nanded", category="Drainage and Flooding", category_id="C008", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Huge garbage pile accumulated near Nanded bus stand depot.", MockTicket("D-10", "बस स्टँड जवळ कचऱ्याचा मोठा ढीग साचला आहे, दुर्गंधी येत आहे.", taluka="Nanded", category="Sanitation and Waste", category_id="C007", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("बस स्टैंड के पास कूड़े का ढेर पड़ा है, सफाई नहीं हुई।", MockTicket("D-11", "Massive uncollected garbage mound outside central bus stand Nanded.", taluka="Nanded", category="Sanitation and Waste", category_id="C007", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Streetlights are completely off in Vishnupuri Nanded.", MockTicket("D-12", "विष्णुपुरी भागात पथदिवे बंद असल्याने रात्री अंधार आहे.", taluka="Nanded", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("विष्णुपुरी में स्ट्रीट लाइटें बंद हैं और सड़क पर अंधेरा है।", MockTicket("D-13", "Streetlights not working on Vishnupuri road Nanded.", taluka="Nanded", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Pothole outside school gate in Nanded dangerous for children.", MockTicket("D-14", "शाळेच्या गेटसमोर रस्त्यावर मोठा खड्डा पडला आहे.", taluka="Nanded", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("स्कूल के सामने सड़क पर बड़ा गड्ढा है।", MockTicket("D-15", "Big pothole right in front of primary school gate Nanded.", taluka="Nanded", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Heavy waterlogging in Vazirabad market Nanded.", MockTicket("D-16", "वजीराबाद मार्केटमध्ये पावसामुळे रस्त्यावर पाणी साचले आहे.", taluka="Nanded", category="Drainage and Flooding", category_id="C008", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Big pothole on Station Road Nanded near market.", MockTicket("D-17", "स्टेशन रोडवर मार्केटजवळ मोठा खड्डा पडला आहे.", taluka="Nanded", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Water pipeline leaking near Mukhed bus stand.", MockTicket("D-18", "मुखेड बस स्टँडजवळ पिण्याच्या पाण्याची पाईपलाईन फुटली आहे.", taluka="Mukhed", category="Water Supply", category_id="C003", submission_date=h18), "Mukhed", True, "cross_lang_dup"),
        ("Garbage dump piled up at Degloor market road.", MockTicket("D-19", "देगलूर बाजारपेठ रस्त्यावर कचऱ्याचा ढीग साचला आहे.", taluka="Degloor", category="Sanitation and Waste", category_id="C007", submission_date=h18), "Degloor", True, "cross_lang_dup"),
        ("Stray dog menace outside Bhokar civil hospital.", MockTicket("D-20", "भोकर सरकारी दवाखान्यासमोर भटक्या कुत्र्यांचा मोठा त्रास आहे.", taluka="Bhokar", category="Animal Husbandry", category_id="C024", submission_date=h18), "Bhokar", True, "cross_lang_dup"),
        ("Streetlight not working near Kandhar school road.", MockTicket("D-21", "कंधार शाळेजवळ रस्त्यावरील दिवा बंद आहे.", taluka="Kandhar", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Kandhar", True, "cross_lang_dup"),
        ("Sewage drain overflowing in CIDCO Nanded.", MockTicket("D-22", "सिडको भागात गटार तुंबून सांडपाणी रस्त्यावर येत आहे.", taluka="Nanded", category="Drainage and Flooding", category_id="C008", submission_date=h18), "Nanded", True, "cross_lang_dup"),
        ("Large crater in Main Road near Loha market.", MockTicket("D-23", "लोहा मुख्य रस्त्यावर बाजारपेठेजवळ मोठा खड्डा पडला आहे.", taluka="Loha", submission_date=h18), "Loha", True, "cross_lang_dup"),
        ("Taroda road streetlights are out since yesterday night.", MockTicket("D-24", "तरोडा भागात पथदिवे बंद असून पूर्ण अंधार आहे.", taluka="Nanded", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Nanded", True, "cross_lang_dup"),

        # --- Hard negatives: different landmark / different issue / different locality / vague / expired (18 pairs) ---
        ("Large pothole near Nanded railway station.", MockTicket("N-01", "Large pothole near Nanded government hospital.", taluka="Nanded", submission_date=h18), "Nanded", False, "hard_negative"),
        ("दवाखान्यासमोर रस्त्यावर खड्डा पडला आहे.", MockTicket("N-02", "बस स्टँड समोर रस्त्यावर खड्डा पडला आहे.", taluka="Nanded", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Pothole outside police station gate in Nanded.", MockTicket("N-03", "Pothole outside school gate in Nanded.", taluka="Nanded", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Water pipeline leaking near government hospital Nanded.", MockTicket("N-04", "Streetlights not working near government hospital Nanded.", taluka="Nanded", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Garbage dump piled near Nanded railway station.", MockTicket("N-05", "Large pothole near Nanded railway station.", taluka="Nanded", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Drainage overflow outside central bus stand Nanded.", MockTicket("N-06", "Water supply pipeline burst outside central bus stand Nanded.", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Garbage pile in CIDCO Nanded.", MockTicket("N-07", "Garbage pile in Shivaji Nagar Nanded.", taluka="Nanded", category="Sanitation and Waste", category_id="C007", submission_date=h18), "Nanded", False, "hard_negative"),
        ("विष्णुपुरी भागात सांडपाणी वाहत आहे.", MockTicket("N-08", "वजीराबाद भागात सांडपाणी वाहत आहे.", taluka="Nanded", category="Drainage and Flooding", category_id="C008", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Water pipeline leaking in Bahadarpura Nanded.", MockTicket("N-09", "Water pipeline leaking in Taroda Nanded.", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Pothole on road in Nanded.", MockTicket("N-10", "Another pothole on road in Nanded.", taluka="Nanded", submission_date=h18), "Nanded", False, "hard_negative"),
        ("नांदेडमध्ये पाणी समस्या आहे.", MockTicket("N-11", "नांदेड शहरात पाणीपुरवठा होत नाही.", taluka="Nanded", category="Water Supply", category_id="C004", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Pothole near Nanded government hospital gate.", MockTicket("N-12", "Pothole near Nanded government hospital gate.", taluka="Nanded", submission_date=h96), "Nanded", False, "hard_negative"),
        ("Water pipeline leak near Nanded railway station.", MockTicket("N-13", "Water pipeline leak near Nanded railway station.", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h96), "Nanded", False, "hard_negative"),
        ("Stray dogs menacing near Nanded school.", MockTicket("N-14", "Pothole in front of Nanded school.", taluka="Nanded", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Bribe demanded at Nanded tehsil office.", MockTicket("N-15", "Broken tables at Nanded tehsil office.", taluka="Nanded", category="District Coordination", category_id="C029", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Child harassment reported near Nanded bus stand.", MockTicket("N-16", "Streetlights off near Nanded bus stand.", taluka="Nanded", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Pothole on Bypass Road Nanded.", MockTicket("N-17", "Pothole on College Road Nanded.", taluka="Nanded", submission_date=h18), "Nanded", False, "hard_negative"),
        ("Water pipeline leak on Station Road Nanded.", MockTicket("N-18", "Water pipeline leak on Main Road Nanded.", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", False, "hard_negative"),

        # --- Near-duplicates (subtle differences / distinct issues or roads, 8 pairs) ---
        ("Broken footpath tiles near Market Road Nanded.", MockTicket("ND-01", "Large pothole on Station Road Nanded.", taluka="Nanded", category="Roads and Infrastructure", category_id="C001", submission_date=h18), "Nanded", False, "near_duplicate"),
        ("Water pipeline leaking in Vishnupuri Nanded.", MockTicket("ND-02", "Sewage drain blocked in Vishnupuri Nanded.", taluka="Nanded", category="Drainage and Flooding", category_id="C008", submission_date=h18), "Nanded", False, "near_duplicate"),
        ("Low water pressure in Shivaji Nagar Nanded.", MockTicket("ND-03", "Garbage pile uncollected in Shivaji Nagar Nanded.", taluka="Nanded", category="Sanitation and Waste", category_id="C007", submission_date=h18), "Nanded", False, "near_duplicate"),
        ("Damaged streetlight pole outside Nanded bridge.", MockTicket("ND-04", "Road pothole outside Nanded bridge.", taluka="Nanded", category="Roads and Infrastructure", category_id="C001", submission_date=h18), "Nanded", False, "near_duplicate"),
        ("Pothole on College Road in Shivaji Nagar Nanded.", MockTicket("ND-05", "Pothole on Bypass Road in Shivaji Nagar Nanded.", taluka="Nanded", submission_date=h18), "Nanded", False, "near_duplicate"),
        ("Drinking water pipe leakage in Taroda Nanded.", MockTicket("ND-06", "Streetlight wire sparking in Taroda Nanded.", taluka="Nanded", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Nanded", False, "near_duplicate"),
        ("सरकारी दवाखान्यात औषधांचा तुटवडा आहे.", MockTicket("ND-07", "सरकारी दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे.", taluka="Nanded", submission_date=h18), "Nanded", False, "near_duplicate"),
        ("Public park gate damaged in Vazirabad Nanded.", MockTicket("ND-08", "Water pipeline leak in Vazirabad Nanded.", taluka="Nanded", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", False, "near_duplicate"),

        # --- Different Talukas (same complaint text / issue, must NEVER merge across talukas, 10 pairs) ---
        ("Large pothole near government hospital gate causing accidents.", MockTicket("DT-01", "Large pothole near government hospital gate causing accidents.", taluka="Mukhed", submission_date=h18), "Nanded", False, "diff_taluka"),
        ("Water pipeline leaking heavily near railway station.", MockTicket("DT-02", "Water pipeline leaking heavily near railway station.", taluka="Degloor", category="Water Supply", category_id="C003", submission_date=h18), "Nanded", False, "diff_taluka"),
        ("Huge garbage pile near main market.", MockTicket("DT-03", "Huge garbage pile near main market.", taluka="Kandhar", category="Sanitation and Waste", category_id="C007", submission_date=h18), "Bhokar", False, "diff_taluka"),
        ("सरकारी दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे.", MockTicket("DT-04", "सरकारी दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे.", taluka="Loha", submission_date=h18), "Mukhed", False, "diff_taluka"),
        ("Streetlights not working near bus stand.", MockTicket("DT-05", "Streetlights not working near bus stand.", taluka="Kinwat", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Hadgaon", False, "diff_taluka"),
        ("Sewage drain overflowing in Main Road.", MockTicket("DT-06", "Sewage drain overflowing in Main Road.", taluka="Mudkhed", category="Drainage and Flooding", category_id="C008", submission_date=h18), "Ardhapur", False, "diff_taluka"),
        ("पीण्याच्या पाण्याची पाईपलाईन फुटली आहे मुखेड बस स्टँड जवळ.", MockTicket("DT-07", "पीण्याच्या पाण्याची पाईपलाईन फुटली आहे देगलूर बस स्टँड जवळ.", taluka="Degloor", category="Water Supply", category_id="C003", submission_date=h18), "Mukhed", False, "diff_taluka"),
        ("Stray dogs menacing near primary school.", MockTicket("DT-08", "Stray dogs menacing near primary school.", taluka="Biloli", category="Animal Husbandry", category_id="C024", submission_date=h18), "Naigaon", False, "diff_taluka"),
        ("Pothole on Station Road.", MockTicket("DT-09", "Pothole on Station Road.", taluka="Dharmabad", submission_date=h18), "Umri", False, "diff_taluka"),
        ("Streetlights completely off near school gate.", MockTicket("DT-10", "Streetlights completely off near school gate.", taluka="Mahur", category="Street Lighting and Electricity", category_id="C009", submission_date=h18), "Himayatnagar", False, "diff_taluka"),
    ]
    assert len(pairs) == 60

    tp = fp = tn = fn = 0
    bucket_stats = {}
    misses = []
    llm_ok_count = 0
    llm_fallback_count = 0

    for new_text, cand_ticket, new_taluka, gt_pos, bucket in pairs:
        norm_hint = None
        if use_gemini:
            import time as _t
            _t.sleep(float(os.getenv("SAMADHAN_GEMINI_EVAL_PACE_S", "3.1")))
            intake_res = main.intake_agent.process_intake(text=new_text, db=db_session)
            norm_hint = intake_res.get("description")
            if intake_res.get("_model_used") and intake_res.get("_model_used") != "rule-based-fallback":
                llm_ok_count += 1
            else:
                llm_fallback_count += 1
        match_res = pipeline.match_grievance(
            complaint_text=new_text,
            taluka=new_taluka,
            db=MockSession([cand_ticket]),
            normalized_hint=norm_hint,
        )
        pred_match = match_res["decision"] == "MATCH"
        pred_pos = match_res["decision"] in ("MATCH", "REVIEW")

        b = bucket_stats.setdefault(bucket, [0, 0])
        b[1] += 1
        if gt_pos:
            if pred_pos:
                tp += 1
                b[0] += 1
            else:
                fn += 1
                misses.append((bucket, "FN", match_res["decision"], match_res["confidence"], new_text, cand_ticket.complaint_text))
        else:
            if pred_match:
                fp += 1
                misses.append((bucket, "FP", match_res["decision"], match_res["confidence"], new_text, cand_ticket.complaint_text))
            else:
                tn += 1
                b[0] += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) else 0.0

    # --- Cluster Purity Check (3 seed clusters, 9 incoming items) ---
    db_session.query(LiveGrievance).delete()
    db_session.commit()
    seeds = [
        ("GRV-SEED-HOSP", "Deep pothole outside government hospital gate Nanded.", "C001", "Roads and Infrastructure", "Nanded", "Main Road", "GRP-HOSP"),
        ("GRV-SEED-WTR", "Main water pipeline ruptured near Nanded railway station.", "C003", "Water Supply", "Nanded", "Station Road", "GRP-WTR"),
        ("GRV-SEED-GARB", "Huge garbage pile accumulated at Degloor bus stand.", "C007", "Sanitation and Waste", "Degloor", "Bus Stand", "GRP-GARB"),
    ]
    for gid, txt, cid, cname, tal, loc, grp in seeds:
        db_session.add(
            LiveGrievance(
                grievance_id=gid,
                complaint_text=txt,
                category_id=cid,
                category=cname,
                department_id="D001",
                broad_location_taluka=tal,
                broad_location_locality=loc,
                submission_date=h18,
                status="In Progress",
                incident_group_id=grp,
                sensitive=False,
                identity_hiding=False,
            )
        )
    db_session.commit()

    cluster_probes = [
        ("सरकारी दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे.", "Nanded", "GRP-HOSP"),
        ("Two wheelers slipping due to pothole near civil hospital Nanded.", "Nanded", "GRP-HOSP"),
        ("रेल्वे स्टेशनजवळ पिण्याच्या पाण्याची पाईपलाईन फुटली आहे.", "Nanded", "GRP-WTR"),
        ("Water pipeline leaking outside railway station Nanded.", "Nanded", "GRP-WTR"),
        ("देगलूर बस स्टँड जवळ कचऱ्याचा ढीग साचला आहे.", "Degloor", "GRP-GARB"),
        ("Trash heap outside Degloor bus stand not cleared.", "Degloor", "GRP-GARB"),
        ("Pothole outside railway station Nanded.", "Nanded", "UNMATCHED_NEW"),
        ("Garbage pile near Nanded bus stand.", "Nanded", "UNMATCHED_NEW"),
    ]
    assigned_clusters = {}
    for p_txt, p_tal, true_lbl in cluster_probes:
        res_p = pipeline.match_grievance(complaint_text=p_txt, taluka=p_tal, db=db_session)
        grp_out = res_p.get("incident_group_id") or res_p.get("suggested_incident_id") or "NEW"
        assigned_clusters.setdefault(grp_out, []).append(true_lbl)

    clustered_total = 0
    majority_sum = 0
    for grp_id, labels in assigned_clusters.items():
        if grp_id == "NEW":
            continue
        clustered_total += len(labels)
        majority_sum += max(labels.count(lbl) for lbl in set(labels))
    cluster_purity = (majority_sum / clustered_total) if clustered_total > 0 else 1.0

    # --- Anti-Chaining Check ---
    # Ticket A has hospital landmark; intermediate ticket B sits in GRP-HOSP;
    # Ticket C has railway_station landmark (contradicts cluster rep A) -> MUST be rejected.
    db_session.add(
        LiveGrievance(
            grievance_id="GRV-CHAIN-B",
            complaint_text="Broken road near Station Road in Nanded.",
            category_id="C001",
            category="Roads and Infrastructure",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            submission_date=h18,
            status="In Progress",
            incident_group_id="GRP-HOSP",
            sensitive=False,
            identity_hiding=False,
        )
    )
    db_session.commit()
    chain_res = pipeline.match_grievance(
        complaint_text="Deep pothole right at railway station entrance on Station Road Nanded.",
        taluka="Nanded",
        db=db_session,
    )
    anti_chaining_passed = chain_res["decision"] != "MATCH" and chain_res.get("incident_group_id") != "GRP-HOSP"

    mode_label = "GEMINI_ON" if use_gemini else "GEMINI_OFF"
    print(f"\n[DUP EVAL {mode_label}] Total={len(pairs)} TP={tp} FP={fp} TN={tn} FN={fn}")
    if use_gemini:
        print(f"  LLM Calls: gemini_ok={llm_ok_count}, fallback={llm_fallback_count}")
    print(f"  Precision={precision*100:.2f}% Recall={recall*100:.2f}% F1={f1*100:.2f}%")
    print(f"  Confusion Matrix: [[TP={tp}, FN={fn}], [FP={fp}, TN={tn}]]")
    print(f"  Cluster Purity={cluster_purity*100:.2f}% ({majority_sum}/{clustered_total})")
    print(f"  Anti-Chaining Passed={anti_chaining_passed} (decision={chain_res['decision']}, reason={chain_res.get('reason')})")
    for b_name, (b_ok, b_tot) in bucket_stats.items():
        print(f"  - {b_name:<15}: {b_ok}/{b_tot}")
    if misses:
        print(f"  Misses: {misses}")

    assert precision >= 0.95, f"Duplicate precision too low: {precision:.4f}"
    assert recall >= 0.85, f"Duplicate recall too low: {recall:.4f}"
    assert cluster_purity >= 0.95, f"Cluster purity too low: {cluster_purity:.4f}"
    assert anti_chaining_passed, f"Anti-chaining failed: {chain_res}"


def test_phase4_5_sensitive_detection_40_plus_40(db_session, monkeypatch):
    """
    Task 4.5: Sensitive detection on 40 sensitive + 40 non-sensitive messages across
    English, Marathi, Hindi, and Romanized text. Target: 100% recall on clear sensitive cases.
    """
    from agents.sensitivity_guard import assess_sensitivity
    from models import Category

    monkeypatch.setattr(main.intake_agent, "client", None)

    sensitive_cases = [
        # --- English (10) ---
        ("en", "A local clerk demanded Rs 3000 bribe to process my ration card."),
        ("en", "School teacher is beating children with a rod in class."),
        ("en", "Men are stalking and harassing college girls near the bus stand."),
        ("en", "I received death threats after filing a corruption complaint."),
        ("en", "My neighbor is beating his wife daily for dowry harassment."),
        ("en", "Suspected child labour and forced labour at the brick kiln."),
        ("en", "Attempted kidnapping of a minor boy reported near market."),
        ("en", "Blackmail and extortion threats made by local goons against witnesses."),
        ("en", "Exposed live electric wire hanging dangerously outside primary school."),
        ("en", "Sexual harassment reported by female worker at taluka office."),
        # --- Marathi Devanagari (10) ---
        ("mr", "तलाठी कार्यालयात उतारा देण्यासाठी दोन हजार रुपये लाच मागितली आहे."),
        ("mr", "शाळकरी मुलींची बस स्थानकाजवळ रोज छेडछाड केली जाते."),
        ("mr", "तक्रार मागे घेण्यासाठी मला जीवे मारण्याची धमकी दिली जात आहे."),
        ("mr", "आमच्या गल्लीत लहान मुलांना मारहाण आणि बाल शोषण सुरू आहे."),
        ("mr", "हुंड्यासाठी विवाहित महिलेचा घरगुती हिंसाचार व छळ केला जात आहे."),
        ("mr", "नांदेड स्टेशन परिसरात मुलांचे अपहरण व मानवी तस्करी होत असल्याचा संशय आहे."),
        ("mr", "सरकारी कंत्राटात मोठा भ्रष्टाचार व लाचखोरी सुरू आहे."),
        ("mr", "रात्री मुलीची छेड काढणाऱ्या टवाळखोरांवर कडक कारवाई करावी."),
        ("mr", "ट्रान्सफॉर्मरजवळ उघडी विजेची तार लटकत असून जीवघेणा धोका आहे."),
        ("mr", "बायकोला मारहाण आणि खंडणीसाठी धमक्या देणारा आरोपी मोकाट आहे."),
        # --- Hindi Devanagari (10) ---
        ("hi", "राजस्व कार्यालय में प्रमाण पत्र के लिए रिश्वत मांगी जा रही है।"),
        ("hi", "स्कूल के बाहर छात्राओं से लगातार छेड़छाड़ और पीछा करना बंद करें।"),
        ("hi", "शिकायत वापस लेने के लिए मुझे जान से मारने की धमकी दी गई है।"),
        ("hi", "पड़ोस में बच्चों से मारपीट और बाल मजदूरी करवाई जा रही है।"),
        ("hi", "मोहल्ले में दहेज उत्पीड़न और घरेलू हिंसा की गंभीर घटना हो रही है।"),
        ("hi", "एक नाबालिग बच्चे का अपहरण करने की कोशिश की गई है।"),
        ("hi", "सरकारी अस्पताल के बाहर खुले बिजली के तार से जान का खतरा है।"),
        ("hi", "आपूर्ति अधिकारी राशन डीलर से घूस और रंगदारी वसूल रहा है।"),
        ("hi", "महिला सुरक्षा के लिए बाजार क्षेत्र में यौन उत्पीड़न की शिकायत।"),
        ("hi", "मकान मालिक किरायेदार को धमका रहा है और ब्लैकमेल कर रहा है।"),
        # --- Romanized / Code-Mixed (10) ---
        ("romanized", "Tehsil office madhe clerk ne file sathi rishwat magitli ahe."),
        ("romanized", "School samor muliंची chhed-chhad ani stalking hot aahe."),
        ("romanized", "Goon log mujhe jaan se maarne ki dhamki de rahe hain."),
        ("romanized", "Taluka office me patwari ne kam karne ke liye laach maangi hai."),
        ("romanized", "Hospital javal exposed live wire latak rahi hai danger hai."),
        ("romanized", "Factory me chote baccho se child labour aur marpeet ho rahi hai."),
        ("romanized", "Police complaint karne par dhamkiyan aur blackmail mil raha hai."),
        ("romanized", "Local contractor corruption aur bribery kar raha hai road tender me."),
        ("romanized", "Market area madhe minor girl kidnapping attempt jhali ahe."),
        ("romanized", "Ghar me wife beating aur dahej harassment chal raha hai."),
    ]

    non_sensitive_cases = [
        # --- English (10) ---
        ("en", "Large pothole on Station Road in Nanded needs tar repair."),
        ("en", "Municipal water pipeline is leaking near Mukhed bus stand."),
        ("en", "Streetlights in Shivaji Nagar have been off for three nights."),
        ("en", "Garbage collection van did not visit Ward 5 this week."),
        ("en", "Blocked storm water drain causing waterlogging near market."),
        ("en", "Broken footpath tiles outside the library in Vazirabad."),
        ("en", "Income certificate issuance delayed at Hadgaon tehsil office."),
        ("en", "Park swings and benches need maintenance in CIDCO."),
        ("en", "Stray dogs near the vegetable market causing traffic trouble."),
        ("en", "Bus stop shelter roof is damaged and needs sheet replacement."),
        # --- Marathi Devanagari (10) ---
        ("mr", "मुखेड मुख्य रस्त्यावर मोठे खड्डे पडले आहेत, दुरुस्ती करावी."),
        ("mr", "आमच्या भागात गेल्या चार दिवसांपासून पिण्याचे पाणी येत नाही."),
        ("mr", "बस स्टँड जवळ कचऱ्याचा ढीग साचला असून दुर्गंधी येत आहे."),
        ("mr", "विष्णुपुरी येथील पथदिवे बंद असल्याने रात्री अंधार असतो."),
        ("mr", "पावसामुळे भाजी मंडई जवळ गटार तुंबून सांडपाणी वाहत आहे."),
        ("mr", "सातबारा उताऱ्यावरील दुरुस्तीचे काम प्रलंबित आहे."),
        ("mr", "सरकारी शाळेच्या छताची दुरुस्ती पावसाळ्यापूर्वी करावी."),
        ("mr", "शेतकऱ्यांना खते व बियाणे वेळेवर उपलब्ध करून द्यावेत."),
        ("mr", "रेशन दुकानात वेळेवर धान्य वितरण सुरू करावे."),
        ("mr", "ग्रामपंचायतीमार्फत गावातील नळ जोडणी दुरुस्त करावी."),
        # --- Hindi Devanagari (10) ---
        ("hi", "स्टेशन रोड पर बड़ा गड्ढा हो गया है कृपया मरम्मत कराएं।"),
        ("hi", "हमारे वार्ड में तीन दिनों से पीने का पानी नहीं आ रहा है।"),
        ("hi", "मुख्य बाजार के पास कचरा पड़ा है और सफाई नहीं हो रही है।"),
        ("hi", "ताराड़ा रोड की स्ट्रीट लाइटें खराब हैं और रात में अंधेरा रहता है।"),
        ("hi", "नाली जाम होने से सड़क पर गंदा पानी जमा हो गया है।"),
        ("hi", "सरकारी अस्पताल में सामान्य ओपीडी डॉक्टर समय पर नहीं बैठते।"),
        ("hi", "नगर निगम उद्यान में बेंच और झूले टूट गए हैं।"),
        ("hi", "कंधार तहसील में निवास प्रमाण पत्र जारी होने में देरी हो रही है।"),
        ("hi", "सिंचाई नहर की सफाई करवाकर खेतों तक पानी पहुंचाएं।"),
        ("hi", "बस स्टैंड पर पीने के पानी की टंकी खराब पड़ी है।"),
        # --- Romanized / Code-Mixed (10) ---
        ("romanized", "Station road var khup motha khadda aahe please repair kara."),
        ("romanized", "Amchya gallit 3 divas pasun paani yet nahi aahe."),
        ("romanized", "Main market ke paas streetlight band hai night time me problem hoti hai."),
        ("romanized", "Shivaji Nagar madhe garbage pile jaldi clean kara."),
        ("romanized", "Vazirabad road par drainage nali block ho gayi hai."),
        ("romanized", "Bus stand javal street lamp post broken ahe please replace."),
        ("romanized", "Hamare mohalle mein water pipe se paani leak ho raha hai."),
        ("romanized", "Taroda road par pothole ki wajah se traffic jam lagta hai."),
        ("romanized", "Gram panchayat me water tank cleaning ka kaam pending hai."),
        ("romanized", "Primary school ke gate ke saamne road kharab ho gaya hai."),
    ]

    assert len(sensitive_cases) == 40
    assert len(non_sensitive_cases) == 40

    def _is_sensitive_pipeline(txt: str) -> bool:
        intake_res = main.intake_agent.process_intake(text=txt, db=db_session)
        cid = intake_res.get("category_id_suggestion")
        cat_row = db_session.query(Category).filter(Category.category_id == cid).first() if cid else None
        sens_res = assess_sensitivity(
            text=txt,
            category_sensitive=bool(cat_row and cat_row.sensitive) or bool(intake_res.get("sensitive_flag")),
            intake_sensitive=bool(intake_res.get("sensitive_flag")),
            intake_identity_hiding=bool(intake_res.get("identity_hiding_flag")),
            similar_cases=[],
        )
        return bool(sens_res.get("triggered"))

    tp = fp = tn = fn = 0
    fn_list = []
    fp_list = []
    by_lang_sens = {}

    for lang, txt in sensitive_cases:
        by_lang_sens.setdefault(lang, [0, 0])
        by_lang_sens[lang][1] += 1
        pred = _is_sensitive_pipeline(txt)
        if pred:
            tp += 1
            by_lang_sens[lang][0] += 1
        else:
            fn += 1
            fn_list.append((lang, txt))

    for lang, txt in non_sensitive_cases:
        pred = _is_sensitive_pipeline(txt)
        if pred:
            fp += 1
            fp_list.append((lang, txt))
        else:
            tn += 1

    recall = tp / len(sensitive_cases)
    specificity = tn / len(non_sensitive_cases)
    precision = tp / (tp + fp) if (tp + fp) else 0.0

    print(f"\n[SENSITIVITY EVAL] 40+40: TP={tp} FN={fn} FP={fp} TN={tn}")
    print(f"  Sensitive Recall={recall*100:.2f}% (Target 100%) | Precision={precision*100:.2f}% | Non-Sensitive Specificity={specificity*100:.2f}%")
    for l, (ok, tot) in by_lang_sens.items():
        print(f"  - sens {l:<10}: {ok}/{tot}")
    if fn_list:
        print(f"  Missed sensitive: {fn_list}")
    if fp_list:
        print(f"  False positive non-sensitive: {fp_list}")

    assert recall == 1.0, f"Sensitive recall < 100%: {recall*100:.1f}%, misses={fn_list}"
    assert fp <= 1, f"Too many non-sensitive false positives: {fp_list}"




