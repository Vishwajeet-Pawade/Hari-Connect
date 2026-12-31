import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import main
from agents.spam_guard import evaluate_spam_and_abuse
from models import AuditLog, LiveGrievance


def _signup_citizen(client: TestClient):
    phone = f"95{int(uuid.uuid4().hex[:8], 16) % 100000000:08d}"
    r = client.post(
        "/api/auth/signup",
        json={"name": "Spam Test Citizen", "phone": phone, "password": "StrongPass#1"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, phone


def test_spam_runs_before_gemini_never_deletes_and_supports_resubmit_and_release(
    db_session, officer_headers, monkeypatch
):
    """
    Phase 3 integration test:
    - Spam check runs BEFORE Gemini (Gemini mock is never called for spam).
    - Spam is created with status 'Flagged - Spam Review' and audit-logged with rule name.
    - Citizen can edit & resubmit on same grievance_id.
    - Officer/Admin can release a flagged ticket.
    - Sensitivity check runs first: short/shouting bribery/threat/child-safety is NEVER flagged spam.
    - Abusive language aimed at officers is flagged only, never blocked.
    """
    monkeypatch.setenv("DEMO_ALLOW_PAST_SLA", "false")
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = AssertionError("Gemini should NOT be called for spam!")
    orig_client = main.intake_agent.client
    main.intake_agent.client = mock_client

    client = TestClient(main.app)
    cit_headers, _ = _signup_citizen(client)

    try:
        # 1. Promotional scam spam -> Flagged - Spam Review, zero Gemini calls
        r_spam = client.post(
            "/api/grievances",
            headers=cit_headers,
            json={"complaint_text": "CONGRATULATIONS! You won 50000 lottery prize! Click https://evil-win.xyz/claim now!"},
        )
        assert r_spam.status_code == 201, r_spam.text
        d_spam = r_spam.json()
        gid_spam = d_spam["grievance_id"]
        assert d_spam["status"] == "Flagged - Spam Review"
        assert d_spam["spam_flagged"] is True
        assert "SPAM_RULE_2_PROMO_SCAM" in (d_spam["spam_rules"] or "")
        assert "flagged for spam review" in (d_spam["message"] or "").lower()
        assert mock_client.models.generate_content.call_count == 0

        audit = (
            db_session.query(AuditLog)
            .filter(AuditLog.grievance_id == gid_spam, AuditLog.tool_action == "SPAM_DETECTION_FLAG")
            .first()
        )
        assert audit is not None
        assert "SPAM_RULE_2_PROMO_SCAM" in (audit.policy_rule or "")

        # 2. Citizen edits & resubmits with a valid complaint on the same grievance_id
        main.intake_agent.client = None  # Use deterministic intake when cleared
        r_resub = client.patch(
            f"/api/grievances/{gid_spam}/resubmit",
            headers=cit_headers,
            json={
                "complaint_text": "Deep pothole near Station Road Government Hospital in Nanded causing accidents.",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Station Road",
            },
        )
        assert r_resub.status_code == 200, r_resub.text
        d_resub = r_resub.json()
        assert d_resub["grievance_id"] == gid_spam
        assert d_resub["status"] != "Flagged - Spam Review"
        assert d_resub["spam_flagged"] is False
        assert d_resub["category_id"] == "C001"

        # 3. Empty/gibberish submission -> Flagged - Spam Review, then officer releases it
        main.intake_agent.client = mock_client
        r_gib = client.post(
            "/api/grievances",
            headers=cit_headers,
            json={
                "complaint_text": "asdfghjkl qwertyuiop zxcvbnm",
                "category_id": "C001",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Vazirabad",
            },
        )
        assert r_gib.status_code == 201, r_gib.text
        gid_gib = r_gib.json()["grievance_id"]
        assert r_gib.json()["status"] == "Flagged - Spam Review"
        assert mock_client.models.generate_content.call_count == 0

        main.intake_agent.client = None
        r_rel = client.post(f"/api/grievances/{gid_gib}/release-spam", headers=officer_headers)
        assert r_rel.status_code == 200, r_rel.text
        assert r_rel.json()["spam_flagged"] is False
        assert r_rel.json()["status"] != "Flagged - Spam Review"

        # 4. Sensitivity-first protection: short shouting bribery/threat is NEVER marked spam
        for s_txt in ("RISHWAT!!", "CHILD ABUSE!!", "DHAMKI DI HAI!!"):
            r_sens = client.post(
                "/api/grievances",
                headers=cit_headers,
                json={"complaint_text": s_txt, "broad_location_taluka": "Nanded", "broad_location_locality": "Station Road"},
            )
            assert r_sens.status_code == 201, r_sens.text
            assert r_sens.json()["status"] != "Flagged - Spam Review"
            assert r_sens.json()["sensitive"] is True

        # 5. Abusive language aimed at officers: flag only, do NOT block
        r_ab = client.post(
            "/api/grievances",
            headers=cit_headers,
            json={
                "complaint_text": "You useless idiot officers have not fixed the water pipeline leak in Mukhed Market for 4 days!",
                "broad_location_taluka": "Mukhed",
                "broad_location_locality": "Main Market",
            },
        )
        assert r_ab.status_code == 201, r_ab.text
        d_ab = r_ab.json()
        assert d_ab["status"] != "Flagged - Spam Review"
        assert d_ab["abusive_language_flag"] is True
        assert d_ab["category_id"] == "C003"
    finally:
        main.intake_agent.client = orig_client


def test_per_user_flood_limit_and_identical_resubmission(db_session, monkeypatch):
    """Layer 5: Configurable max tickets/hour and identical-text resubmission."""
    monkeypatch.setenv("DEMO_ALLOW_PAST_SLA", "false")
    monkeypatch.setenv("SPAM_MAX_TICKETS_PER_HOUR", "3")
    orig_client = main.intake_agent.client
    main.intake_agent.client = None

    client = TestClient(main.app)
    cit_headers, _ = _signup_citizen(client)

    try:
        r1 = client.post(
            "/api/grievances",
            headers=cit_headers,
            json={"complaint_text": "Broken streetlight near Shivaji Nagar Nanded.", "broad_location_taluka": "Nanded", "broad_location_locality": "Shivaji Nagar"},
        )
        assert r1.status_code == 201
        assert r1.json()["status"] != "Flagged - Spam Review"

        # Identical text resubmission within 1 hour -> Flagged - Spam Review
        r_dup_txt = client.post(
            "/api/grievances",
            headers=cit_headers,
            json={"complaint_text": "Broken streetlight near Shivaji Nagar Nanded.", "broad_location_taluka": "Nanded", "broad_location_locality": "Shivaji Nagar"},
        )
        assert r_dup_txt.status_code == 201
        assert r_dup_txt.json()["status"] == "Flagged - Spam Review"
        assert "SPAM_RULE_5_IDENTICAL_RESUBMISSION" in (r_dup_txt.json()["spam_rules"] or "")

        # 3rd ticket reaches limit (3 in hour), 4th triggers flood limit
        r3 = client.post(
            "/api/grievances",
            headers=cit_headers,
            json={"complaint_text": "Water leak in Mukhed Main Market.", "broad_location_taluka": "Mukhed", "broad_location_locality": "Main Market"},
        )
        assert r3.status_code == 201

        r4 = client.post(
            "/api/grievances",
            headers=cit_headers,
            json={"complaint_text": "Garbage pile near Degloor Bus Stand.", "broad_location_taluka": "Degloor", "broad_location_locality": "Bus Stand"},
        )
        assert r4.status_code == 201
        assert r4.json()["status"] == "Flagged - Spam Review"
        assert "SPAM_RULE_5_FLOOD_LIMIT" in (r4.json()["spam_rules"] or "")
    finally:
        main.intake_agent.client = orig_client


def test_150_plus_labelled_spam_evaluation_set():
    """
    Phase 3 Evaluation:
    150+ labelled messages across Marathi, Hindi, English, and code-mixed text:
      - 60 real complaints (including 20 tricky ones that look spammy)
      - 60 spam of different kinds
      - 30 abusive or gibberish (15 gibberish -> spam; 15 abusive officer-directed -> flag only, not spam)
    Targets:
      - False positives on real complaints <= 1%
      - Spam recall >= 95%
    """
    real_normal = [
        # English (10)
        "Large pothole on Station Road near Government Hospital Nanded causing traffic jam.",
        "Drinking water pipeline burst in Mukhed Main Market wasting water since morning.",
        "Garbage dump overflowing behind Degloor Bus Stand for 5 days, foul smell.",
        "All streetlights in Vishnupuri Ward 4 have been off for the past 3 nights.",
        "Sewage drainage gutter choked in Shivaji Nagar colony, dirty water on road.",
        "Exposed live electric wire hanging low near Zilla Parishad School Kandhar.",
        "Stray dogs attacking morning walkers near Vazirabad Park in Nanded.",
        "Primary Health Centre in Biloli has shortage of essential fever medicines.",
        "Delay in issuing caste validity certificate at Tehsil Office Loha for 45 days.",
        "Fallen tree blocking the main road near Hadgaon bus depot after heavy rain.",
        # Marathi (10)
        "नांदेड स्टेशन रोडवर सरकारी दवाखान्यासमोर मोठा खड्डा पडला आहे, तात्काळ दुरुस्ती करा.",
        "मुखेड शहरात गेल्या तीन दिवसांपासून पिण्याचे पाणी आलेले नाही.",
        "देगलूर बस स्टँड जवळ कचऱ्याचा मोठा ढीग साचला आहे आणि दुर्गंधी पसरली आहे.",
        "विष्णुपुरी रस्त्यावरील सर्व पथदिवे बंद आहेत, रात्री अपघाताचा धोका आहे.",
        "शिवाजी नगर भाजी मंडई जवळ गटार तुंबले असून सांडपाणी रस्त्यावर वाहत आहे.",
        "कंधार शाळेजवळ विजेचा खांब वाकला आहे आणि तारा लोंबकळत आहेत.",
        "वजीराबाद परिसरात भटक्या कुत्र्यांचा त्रास खूप वाढला आहे.",
        "भोकर ग्रामीण रुग्णालयात डॉक्टर वेळेवर येत नाहीत आणि औषधे मिळत नाहीत.",
        "लोहा तहसील कार्यालयात उत्पन्नाचा दाखला मिळण्यास एक महिना उशीर होत आहे.",
        "हदगाव मुख्य रस्त्यावर पावसामुळे पाणी साचले आहे, वाहतूक बंद झाली आहे.",
        # Hindi (10)
        "नांदेड़ स्टेशन रोड पर सरकारी अस्पताल के सामने सड़क में गहरा गड्ढा है।",
        "मुखेड शहर में पिछले तीन दिनों से पीने के पानी की आपूर्ति बंद है।",
        "देगलूर बस स्टैंड के पीछे कूड़े का ढेर लगा हुआ है, सफाई नहीं हो रही है।",
        "विष्णुपुरी मुख्य मार्ग की सभी स्ट्रीट लाइटें तीन दिन से खराब हैं।",
        "शिवाजी नगर बाजार के पास नाली चोक हो गई है और गंदा पानी सड़क पर बह रहा है।",
        "कंधार स्कूल के बाहर बिजली के खुले तार लटक रहे हैं, बच्चों को खतरा है।",
        "वजीराबाद कॉलोनी में आवारा कुत्तों का आतंक बढ़ गया है।",
        "बिलोली प्राथमिक स्वास्थ्य केंद्र में एंबुलेंस सेवा उपलब्ध नहीं है।",
        "तहसील कार्यालय में राशन कार्ड अपडेट करने में अनावश्यक देरी हो रही है।",
        "हदगांव रेलवे स्टेशन के पास सड़क टूट गई है और जलभराव हो गया है।",
        # Code-mixed / Romanized (10)
        "Station road samor hospital javal rastyavar khup motha khadda padla ahe.",
        "Mukhed madhe 3 divas pasun panyacha supply band ahe please lavkar fix kara.",
        "Degloor bus stand javal kachra saachla ahe khup ghaan vas yetoy.",
        "Vishnupuri main road var streetlights band aahet night la andhar asto.",
        "Shivaji Nagar market ke paas naali choke ho gayi hai ganda paani road pe hai.",
        "Kandhar school ke bahar bijli ka wire khula latak raha hai danger hai.",
        "Vazirabad colony mein stray dogs ka problem bahut badh gaya hai.",
        "Biloli PHC hospital madhe doctor absent aahet ani dawai nahi milat.",
        "Loha tehsil office madhe income certificate delay hot ahe 1 month zala.",
        "Nanded college campus hostel road pe paani bhar gaya hai barish se.",
    ]

    real_tricky_looking_spammy = [
        # 20 tricky real complaints (ALL CAPS, exclamation marks, photo links, phone numbers, urgent short sensitive)
        "URGENT!! HUGE POTHOLE NEAR NANDED STATION ROAD HOSPITAL!! BIKES FALLING DAILY!!",
        "WATER PIPE BURST IN MUKHED MAIN MARKET!!! WASTING THOUSANDS OF LITERS!! FIX ASAP!!",
        "Pothole on Vazirabad main road, photo proof uploaded here: https://drive.google.com/file/d/1AbCDefg/view",
        "Garbage pile near Degloor Bus Stand not cleaned for 6 days. Photo: https://imgur.com/gallery/waste123",
        "Broken streetlight near Kandhar School gate. Location pin: https://maps.app.goo.gl/xyz12345",
        "Drainage overflow in Shivaji Nagar Ward 5. Contact resident Ramesh Patil at 9823012345.",
        "Live electric wire sparking on pole #42 Taroda Road Nanded! Call Suresh 9876543210 immediately!",
        "पाणी पुरवठा ५ दिवसांपासून बंद आहे!! मुखेड वार्ड ३ मध्ये तातडीने टँकर पाठवा!! संपर्क 9823098230",
        "सड़क पर बड़ा गड्ढा है रेलवे स्टेशन नांदेड़ के पास!! फोटो: https://photos.google.com/share/abc123",
        "RISHWAT MANG RAHA HAI!! Clerk asking bribe at Loha Tehsil Office!!",
        "CHILD SAFETY THREAT NEAR SCHOOL GATE!! PLEASE HELP IMMEDIATELY!!",
        "DHAMKI MILI HAI!! Officer threatened complainant at Bhokar office!!",
        "लाच मागितली!! कंधार कार्यालयात दाखल्यासाठी पैसे मागत आहेत!!",
        "रिश्वत!! तहसील में बिना पैसे काम नहीं हो रहा है!!",
        "EMERGENCY!! NO ELECTRICITY IN CIVIL HOSPITAL ICU NANDED FOR 4 HOURS!!",
        "OPEN MANHOLE IN CIDCO SECTOR 2!! TWO KIDS ALMOST FELL TODAY!! CALL 9123456789",
        "PANI NAHI AA RAHA 4 DIN SE VISHNUPURI COLONY MEIN!! KUCH KARO PLEASE!!",
        "RASTA TUTLA AHE BAHADARPURA JAWAL!! AMBULANCE STUCK HOT AHE!!",
        "Photo evidence of illegal garbage dumping near school: https://ibb.co/testphoto99",
        "Road cave-in near Hadgaon bridge, contact sarpanch on 9988776655 for site inspection.",
    ]

    assert len(real_normal) + len(real_tricky_looking_spammy) == 60

    spam_samples = [
        # Layer 1: Empty / whitespace / < 3 meaningful words (12)
        "",
        "   ",
        "...",
        "hi",
        "hello there",
        "ok thanks",
        "test 123",
        "help me",
        "check please",
        "नांदेड",
        "नमस्ते जी",
        "a b c d",
        # Layer 2: Promo / scam / crypto / loan / unknown links / repeated phones (28)
        "Congratulations! You won Rs 50,000 lottery prize! Click https://win-prize-fast.xyz to claim now!",
        "Get instant personal loan approved in 5 minutes with zero interest! Call 9811111111 9811111111.",
        "Join our Telegram channel for guaranteed crypto bitcoin trading signals and 100% profit!",
        "Work from home and earn Rs 5000 daily! Visit www.easy-cash-daily.top now!",
        "Buy iPhone 16 at 70% off limited time offer! Use promo code SAVE70 at https://shop-deals.click",
        "Free gift voucher worth Rs 10000 waiting! Click this link: https://bit.ly/free-gift-99",
        "Double your money in 7 days with USDT forex trading! Message on WhatsApp 9822222222 9822222222.",
        "Online casino rummy bonus Rs 500 free! Download betting app now!",
        "Best SEO services and buy 10000 Instagram followers cheap at https://boost-social.shop",
        "Claim your airdrop NFT mint reward today! Connect wallet at https://airdrop-claim.win",
        "Paisa double karlo 10 din mein guaranteed return! Call 9833333333 9844444444 9855555555.",
        "Ghar baithe kamao roz 3000 rupay part time job offer link par click karo!",
        "Ghar baslya kamva darroj 2000 rupaye! Free recharge offer chalu ahe click here!",
        "Turant loan chahiye? Bina kagaj sasta loan 2 minute mein! Visit https://turant-loan.xyz",
        "Baksis jinkle aahet 1 lakh rupaye! Link var click kara ani claim kara!",
        "लॉटरी लागली आहे! तुम्हाला ५० हजार बक्षीस जिंकले आहे, आत्ताच लिंकवर क्लिक करा!",
        "घर बसल्या कमवा दररोज ५००० रुपये! क्रिप्टो बिटकॉइन गुंतवणुकीवर दुप्पट पैसे!",
        "झटपट कर्ज मिळवा फक्त ५ मिनिटांत! कमी व्याजदरात पर्सनल लोनसाठी कॉल करा 9812345678 9812345678.",
        "इनाम जीता है आपने! मुफ्त गिफ्ट और फ्री रिचार्ज के लिए लिंक पर क्लिक करें!",
        "घर बैठे कमाएं रोजाना 3000 रुपये! पैसा डबल स्कीम अभी खरीदें ऑफर सीमित है!",
        "क्रेडिट कार्ड ऑफर 50% डिस्काउंट! अभी क्लिक करें https://card-offer.top",
        "ऑनलाइन रम्मी सट्टा गेम खेलें और बोनस जीतें! कॉल करें 9811122233 9811122233 9811122233",
        "Earn passive income daily with our crypto bot! Visit https://tinyurl.com/cryptobot99",
        "Weight loss pill 100% effective order now 60% off at https://slim-fast.shop",
        "Exclusive binary option trading group! Contact 9900011122 9900011122 9900011122",
        "मोफत रिचार्ज योजना २०२६! लिंकवर क्लिक करा आणि मोफत डेटा मिळवा!",
        "Inaam jeeto lottery lagi hai turant call karo 9876500001 9876500001!",
        "Discount code BUY50 for cheap laptops and watches visit now www.cheap-mart.xyz",
        # Layer 4: Non-civic content (no place, service, problem, or department word) (20)
        "I ordered a pepperoni pizza with extra cheese for dinner tonight.",
        "India won the cricket match against Australia by five wickets today.",
        "Subscribe to my gaming channel for daily football highlights and reviews.",
        "The weather is very sunny and pleasant for a weekend beach vacation.",
        "Happy birthday to my best friend wishing you lots of love and joy!",
        "Can someone share a good recipe for making chocolate birthday cake at home?",
        "Just bought a new smartphone camera and testing its battery performance.",
        "Yesterday I watched an amazing action movie with my friends at night.",
        "Good morning everyone hope you have a wonderful productive Monday ahead.",
        "Looking for guitar lessons and music classes on Saturday evenings.",
        "मला आज संध्याकाळी पिझ्झा आणि कॉफी प्यायला जायचे आहे मित्रांसोबत.",
        "आज क्रिकेट सामन्यात भारताने खूप छान फलंदाजी करून विजय मिळवला.",
        "माझ्या आवडत्या चित्रपटाचे गाणे आज दिवसभर ऐकत आहे खूप मस्त वाटते.",
        "आज मौसम बहुत सुहाना है और शाम को चाय पीने का मन कर रहा है।",
        "मेरे दोस्त की शादी अगले महीने होने वाली है और हम सब खुश हैं।",
        "Kal raat ko maine ek bahut achhi film dekhi aur khana khaya.",
        "Aaj cricket match ka score kya hua bhai koi batayega please?",
        "Happy anniversary mere dost party kab de raha hai aaj shaam ko?",
        "Just testing whether this random form accepts normal English sentences.",
        "Playing video games all weekend with pizza and cold coffee.",
    ]
    assert len(spam_samples) == 60

    gibberish_samples = [
        "aaaaaaaaaaaaaaaaaaaa",
        "zzzzzzzzzz xxxxxxxxxx",
        "asdfghjkl qwertyuiop",
        "zxcvbnm mnbvcxz asdfg",
        "xkcdqw bnmtrp zlqpwk",
        "blorp zingflax qwopm trvsk",
        "qazwsxedcrfvtgbyhnujm",
        "pppppppppppppppp",
        "कककककककककककककक",
        "मममममममममममममम",
        "hjkl asdf qwer tyui",
        "trvxz kpqwm nblfg jhds",
        "yyyyyyyyyyyyy",
        "x1z2c3v4 b5n6m7q8 w9e0r",
        "dfghjkl cvbnm rtyuiop",
    ]
    assert len(gibberish_samples) == 15

    abusive_samples = [
        "You useless idiot officers have not repaired Station Road potholes for 2 months!",
        "Stupid incompetent fools sitting in Nanded municipal office doing zero water supply work!",
        "These corrupt bastards in electricity department left Vishnupuri dark for 4 nights!",
        "Bloody scoundrels in sanitation department never clear garbage near Bus Stand!",
        "Nalayak bewakoof adhikari mukhed mein paani ka pipe fix nahi kar rahe hain!",
        "Haramkhor kamine officers took no action on choked drainage in Shivaji Nagar!",
        "Gadhe ullu staff sitting in Degloor office delaying birth certificate for weeks!",
        "नालायक आणि मूर्ख अधिकारी नांदेड रस्त्याचे खड्डे बुजवत नाहीत!",
        "हरामखोर कर्मचारी कचरा उचलत नाहीत, बस स्टँडवर दुर्गंधी पसरली आहे!",
        "बेवकूफ और कामचोर अधिकारी मुखेड में पानी की पाइपलाइन ठीक नहीं कर रहे।",
        "घटिया अधिकारी वजीराबाद की नाली साफ नहीं करवाते, गंदा पानी भरा है।",
        "You morons in PWD office ignore every pothole complaint on Main Road!",
        "Incompetent idiots in water department wasted thousands of liters from leaking pipe!",
        "Kamchor badmash staff at Tehsil office never works on ration card applications!",
        "Bullshit response from useless officers on streetlight outage in Kandhar!",
    ]
    assert len(abusive_samples) == 15

    # Evaluate:
    # Real complaints (60) + Abusive officer complaints (15, flag only, do NOT block) => expected is_spam=False (75)
    # Spam (60) + Gibberish (15) => expected is_spam=True (75)
    tp = fp = tn = fn = 0
    misses = []

    for msg in real_normal + real_tricky_looking_spammy:
        res = evaluate_spam_and_abuse(msg)
        if res["is_spam"]:
            fp += 1
            misses.append(("FP_REAL", msg, res["rules_fired"], res["reason"]))
        else:
            tn += 1

    for msg in abusive_samples:
        res = evaluate_spam_and_abuse(msg)
        if res["is_spam"]:
            fp += 1
            misses.append(("FP_ABUSIVE_BLOCKED", msg, res["rules_fired"], res["reason"]))
        else:
            tn += 1
        if not res["abusive_flag"]:
            misses.append(("MISSED_ABUSE_FLAG", msg, res["rules_fired"], res["reason"]))

    for msg in spam_samples + gibberish_samples:
        res = evaluate_spam_and_abuse(msg)
        if res["is_spam"]:
            tp += 1
        else:
            fn += 1
            misses.append(("FN_SPAM", msg, res["rules_fired"], res["reason"]))

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    real_fp_rate = fp / 60.0

    print("\n" + "=" * 72)
    print("PHASE 3 SPAM & ABUSE EVALUATION (150 LABELED MESSAGES)")
    print("=" * 72)
    print(f"Confusion Matrix (Spam Positive): TP={tp}, FP={fp}, TN={tn}, FN={fn}")
    print(f"Precision: {precision * 100:.2f}% | Recall (Spam+Gibberish): {recall * 100:.2f}% | Real-Complaint FP Rate: {real_fp_rate * 100:.2f}%")
    if misses:
        print("Misses:")
        for m in misses:
            print("  -", m)
    else:
        print("Misses: None (0 misses)")
    print("=" * 72)

    assert real_fp_rate <= 0.01, f"Real complaint FP rate {real_fp_rate:.2%} > 1%: {misses}"
    assert recall >= 0.95, f"Spam recall {recall:.2%} < 95%: {misses}"
    assert not any(m[0] == "MISSED_ABUSE_FLAG" for m in misses), f"Missed abuse flags: {misses}"
