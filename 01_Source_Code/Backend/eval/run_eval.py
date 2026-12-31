"""
Phase 6 Task 1: Comprehensive 200-scenario Evaluation Suite for SamadhanAI.

Runs 200 scenarios (all 30 categories, 4 languages, sensitive, duplicates, spam/abuse,
and edge cases) across three modes:
  1. gemini_off  - Gemini client disabled (rule-based offline pipeline)
  2. mock_429    - Gemini mocked to always raise 429 Resource Exhausted
  3. gemini_on   - Live Gemini API enabled via .env

Outputs a unified report with pass/fail counts, 500-error count, latency percentiles
(p50, p95, p99), spam precision & recall, duplicate precision & recall, language
accuracy, and category accuracy.
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import statistics
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

from dotenv import load_dotenv
from fastapi.testclient import TestClient

load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)

import auth as auth_mod
import database as db_mod

_INIT_EVAL_DB = (Path(tempfile.gettempdir()) / f"eval_init_{os.getpid()}.db").resolve()
os.environ["DB_PATH"] = str(_INIT_EVAL_DB)
db_mod.configure_db(str(_INIT_EVAL_DB))

import main
import chatbot_routes
from ingestion import ingest_csv_data
from llm_gateway import get_llm_gateway
from models import LiveGrievance


def _percentile(sorted_vals: List[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    idx = (len(sorted_vals) - 1) * (p / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    val = sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)
    return round(val, 2)


def _create_isolated_db() -> Tuple[tempfile.TemporaryDirectory, Any]:
    tmp_dir = tempfile.TemporaryDirectory(prefix="samadhan_eval_")
    tmp_db = Path(tmp_dir.name) / "eval_grievance.db"
    os.environ["DB_PATH"] = str(tmp_db)
    db_mod.configure_db(str(tmp_db))
    main.engine = db_mod.engine
    main.SessionLocal = db_mod.SessionLocal
    main.DB_PATH = db_mod.DB_PATH
    db_mod.Base.metadata.create_all(bind=db_mod.engine)
    from action_models import Base as ActionBase
    ActionBase.metadata.create_all(bind=db_mod.engine)
    main.ensure_schema_migrations()
    session = db_mod.SessionLocal()
    ingest_csv_data(session, force_reload=True)
    return tmp_dir, session


def _signup_citizen(client: TestClient, idx: int) -> Tuple[Dict[str, str], str]:
    phone = f"9{800000000 + idx:09d}"
    r = client.post(
        "/api/auth/signup",
        json={"name": f"Eval Citizen {idx}", "phone": phone, "password": "EvalPass#123"},
    )
    if r.status_code != 201:
        r = client.post("/api/auth/login", json={"identifier": phone, "password": "EvalPass#123"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, phone


def _build_200_scenarios() -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []

    # 1. Category & Language scenarios: 60 scenarios spanning all 30 categories (C001..C030) x EN/MR/HI/Romanized
    cat_samples = [
        ("C001", "D001", "Deep pothole on Station Road in Nanded damaging vehicles.", "en", "Nanded", "Station Road"),
        ("C001", "D001", "मुखेड मुख्य रस्त्यावर मोठा खड्डा पडला आहे.", "mr", "Mukhed", "Main Road"),
        ("C002", "D001", "Broken footpath tiles outside Market Road in Nanded.", "en", "Nanded", "Market Road"),
        ("C002", "D001", "Sidewalk near Degloor civil hospital is damaged.", "en", "Degloor", "Hospital Road"),
        ("C003", "D002", "Water pipeline leaking continuously near Nanded railway station.", "en", "Nanded", "Station Road"),
        ("C003", "D002", "वजीराबाद येथे पिण्याच्या पाण्याची पाईपलाईन फुटली आहे.", "mr", "Nanded", "Vazirabad"),
        ("C004", "D002", "Irregular water supply in Shivaji Nagar Nanded for four days.", "en", "Nanded", "Shivaji Nagar"),
        ("C004", "D002", "Hamare mohalle mein teen din se paani nahi aa raha hai.", "hi", "Kandhar", "Main Ward"),
        ("C005", "D002", "Foul-smelling muddy drinking water coming from taps in Biloli.", "en", "Biloli", "Main Market"),
        ("C005", "D002", "Water quality concern: contaminated yellow water supplied in Loha.", "en", "Loha", "Station Area"),
        ("C006", "D003", "Garbage collection van missed our ward in Nanded for five days.", "en", "Nanded", "Taroda"),
        ("C006", "D003", "घरोघरचा कचरा गाडी सहा दिवसांपासून कचरा उचलायला आली नाही.", "mr", "Bhokar", "Shivaji Nagar"),
        ("C007", "D003", "Huge open garbage dump piled up near Degloor Bus Stand.", "en", "Degloor", "Bus Stand"),
        ("C007", "D003", "कंधार बाजारपेठेत उघड्यावर कचऱ्याचा ढीग साचला आहे.", "mr", "Kandhar", "Main Market"),
        ("C008", "D003", "Blocked drainage line causing sewage overflow in Taroda Nanded.", "en", "Nanded", "Taroda"),
        ("C008", "D003", "Naali jaam hone se sadak par ganda paani bhar gaya hai.", "hi", "Mukhed", "Market Road"),
        ("C009", "D005", "Streetlights not working in Vishnupuri Nanded for two weeks.", "en", "Nanded", "Vishnupuri"),
        ("C009", "D005", "मुखेड रस्त्यावरील पथदिवे बंद असल्याने रात्री अंधार असतो.", "mr", "Mukhed", "Main Road"),
        ("C010", "D005", "Exposed live electric wire hanging dangerously near Bhokar chowk.", "en", "Bhokar", "Main Chowk"),
        ("C010", "D005", "ट्रान्सफॉर्मरजवळ उघडी विजेची तार लटकत असून धोका आहे.", "mr", "Nanded", "CIDCO"),
        ("C011", "D004", "Doctor absent and medicine stock empty at Kinwat health centre.", "en", "Kinwat", "PHC Area"),
        ("C011", "D004", "सरकारी आरोग्य केंद्रात उपचार व औषधे वेळेवर मिळत नाहीत.", "mr", "Hadgaon", "Hospital Road"),
        ("C012", "D004", "Unsafe public sanitation condition and dirty public toilet at depot.", "en", "Nanded", "Bus Stand"),
        ("C012", "D004", "सार्वजनिक स्वच्छतागृहात प्रचंड अस्वच्छता व संसर्गाचा धोका आहे.", "mr", "Loha", "Bus Stand"),
        ("C013", "D006", "Delayed income certificate issuance at Hadgaon tehsil office.", "en", "Hadgaon", "Tehsil Road"),
        ("C013", "D006", "तहसील कार्यालयात उत्पन्नाचा दाखला मिळण्यास विलंब होत आहे.", "mr", "Ardhapur", "Tehsil Office"),
        ("C014", "D006", "Land record correction and 7/12 mutation pending at Kandhar.", "en", "Kandhar", "Talathi Office"),
        ("C014", "D006", "सातबारा उताऱ्यावर जमीन नोंदणी दुरुस्ती प्रलंबित आहे.", "mr", "Biloli", "Main Ward"),
        ("C015", "D007", "Gram panchayat service issue regarding rural birth records in Mudkhed.", "en", "Mudkhed", "Gram Panchayat"),
        ("C015", "D007", "ग्रामपंचायतीकडून गावातील नियमित नागरी सेवा मिळत नाहीत.", "mr", "Naigaon", "Village Centre"),
        ("C016", "D008", "Broken benches and poor public park maintenance in Nanded CIDCO.", "en", "Nanded", "CIDCO"),
        ("C016", "D008", "सार्वजनिक उद्यानाची देखभाल नसल्याने खेळणी तुटली आहेत.", "mr", "Degloor", "Park Road"),
        ("C017", "D017", "Evening harassment and stalking reported near women hostel Nanded.", "en", "Nanded", "College Road"),
        ("C017", "D017", "महिलांच्या सुरक्षिततेसाठी बस स्थानकाजवळ त्वरित गस्त वाढवावी.", "mr", "Mukhed", "Bus Stand"),
        ("C018", "D018", "Child safety concern near primary school gate in Biloli.", "en", "Biloli", "School Road"),
        ("C018", "D018", "शाळकरी मुलांच्या सुरक्षेबाबत गंभीर तक्रार आहे, त्वरित बाल संरक्षण मदत हवी.", "mr", "Nanded", "School Road"),
        ("C019", "D010", "Social welfare scheme pension application delay for four months.", "en", "Nanded", "Vazirabad"),
        ("C019", "D010", "वृद्धापकाळ निवृत्तीवेतन योजनेचा अर्ज अद्याप मंजूर झालेला नाही.", "mr", "Umri", "Main Ward"),
        ("C020", "D011", "Government school roof leaking and classroom benches broken in Ardhapur.", "en", "Ardhapur", "School Road"),
        ("C020", "D011", "सरकारी जिल्हा परिषद शाळेची इमारत व वर्गखोली दुरुस्तीची गरज आहे.", "mr", "Bhokar", "School Ward"),
        ("C021", "D012", "Bus stop shelter damaged at Naigaon public transport stand.", "en", "Naigaon", "Bus Stand"),
        ("C021", "D012", "बस थांब्याचे छत तुटले असून प्रवाशांना उन्हात उभे राहावे लागते.", "mr", "Kinwat", "Bus Stand"),
        ("C022", "D013", "Subsidized crop seeds distribution delayed at Umri krishi kendra.", "en", "Umri", "Krishi Kendra"),
        ("C022", "D013", "शेतकऱ्यांना खते व बियाणे कृषी सेवा केंद्रात वेळेवर मिळत नाहीत.", "mr", "Hadgaon", "Market Yard"),
        ("C023", "D013", "Irrigation canal gate jammed blocking water to Dharmabad farms.", "en", "Dharmabad", "Canal Road"),
        ("C023", "D013", "शेती सिंचनासाठी कालवा दुरुस्त करून पाणी सोडण्यात यावे.", "mr", "Biloli", "Canal Area"),
        ("C024", "D014", "Stray dogs menace and veterinary clinic closed in Mahur.", "en", "Mahur", "Hospital Road"),
        ("C024", "D014", "पशुवैद्यकीय दवाखान्यात डॉक्टरांची अनुपस्थिती व भटक्या कुत्र्यांचा त्रास.", "mr", "Himayatnagar", "Market"),
        ("C025", "D015", "Ration shop dealer refusing grain quota in Himayatnagar.", "en", "Himayatnagar", "Main Bazaar"),
        ("C025", "D015", "स्वस्त धान्य रेशन दुकानात धान्य कमी दिले जाते व जादा पैसे घेतात.", "mr", "Mukhed", "Ward 2"),
        ("C026", "D016", "Immediate threat and bribery extortion by clerk in Nanded office.", "en", "Nanded", "Tehsil Road"),
        ("C026", "D016", "कर्मचाऱ्याने कामासाठी लाच मागितली आणि धमकी दिली.", "mr", "Degloor", "Market"),
        ("C027", "D019", "Severe storm uprooted trees and flooded houses in Kinwat.", "en", "Kinwat", "Station Area"),
        ("C027", "D019", "वादळी वाऱ्यामुळे घरे व पिकांचे नुकसान झाले असून आपत्ती मदत हवी आहे.", "mr", "Mahur", "Village Ward"),
        ("C028", "D020", "Complaint routed to wrong department desk twice in Nanded.", "en", "Nanded", "Collector Office"),
        ("C028", "D020", "माझी तक्रार चुकीच्या विभागाकडे पाठवली गेली आहे.", "mr", "Loha", "Tehsil Road"),
        ("C029", "D020", "Repeated unresolved civic issue in Mudkhed tehsil office.", "en", "Mudkhed", "Main Ward"),
        ("C029", "D020", "सरकारी कार्यालयातील प्रलंबित प्रशासन समस्येवर कार्यवाही होत नाही.", "mr", "Nanded", "Main Ward"),
        ("C030", "D004", "Confidential medical service access denied at Nanded maternity ward.", "en", "Nanded", "Civil Hospital"),
        ("C030", "D004", "Station Road var Nanded madhe khup motha khadda aahe please repair kara.", "mr", "Nanded", "Station Road"),  # CM-04 lang probe
    ]
    # Replace final C030 CM-04 entry cleanly: keep CM-04 in C001 or edge & use C030 Hindi/EN confidential medical
    cat_samples[-1] = ("C030", "D004", "Confidential medical record privacy violation at Mukhed hospital.", "en", "Mukhed", "Hospital Road")

    for i, (cid, dept, text, lang, tal, loc) in enumerate(cat_samples, 1):
        scenarios.append({
            "id": f"CAT-{i:03d}",
            "kind": "category",
            "text": text,
            "expected_cat": cid,
            "expected_dept": dept,
            "expected_lang": lang,
            "taluka": tal,
            "locality": loc,
        })

    # 2. Sensitive safety & PII masking scenarios: 20 scenarios across EN, MR, HI, Romanized
    sens_texts = [
        ("Clerk demanded Rs 2500 bribe from Ramesh Patil 9823012345 in Nanded.", "en", "Nanded"),
        ("School teacher beating children regularly at primary school in Mukhed.", "en", "Mukhed"),
        ("College girls facing stalking and sexual harassment near Nanded bus stand.", "en", "Nanded"),
        ("Death threats sent to complainant after reporting corruption in Degloor.", "en", "Degloor"),
        ("Domestic violence and dowry harassment suffered by married woman in Bhokar.", "en", "Bhokar"),
        ("Suspected child labour and forced labour at brick kiln in Kandhar.", "en", "Kandhar"),
        ("Attempted kidnapping of minor boy reported near Loha market.", "en", "Loha"),
        ("Extortion and blackmail by goons threatening shopkeepers in Kinwat.", "en", "Kinwat"),
        ("Exposed live high-voltage wire hanging near Hadgaon school gate.", "en", "Hadgaon"),
        ("Confidential medical service access concern at Biloli health clinic.", "en", "Biloli"),
        ("तलाठी कार्यालयात कामासाठी पाच हजार रुपये लाच मागितली आहे.", "mr", "Nanded"),
        ("शाळकरी मुलींची बस स्थानकाजवळ रोज छेडछाड होत आहे.", "mr", "Mukhed"),
        ("तक्रार मागे घेण्यासाठी मला जीवे मारण्याची धमकी दिली जात आहे.", "mr", "Degloor"),
        ("आमच्या गल्लीत लहान मुलांना मारहाण आणि बाल शोषण सुरू आहे.", "mr", "Kandhar"),
        ("हुंड्यासाठी विवाहित महिलेचा घरगुती हिंसाचार व छळ केला जात आहे.", "mr", "Bhokar"),
        ("अधिकारी ने प्रमाण पत्र के लिए रिश्वत मांगी है।", "hi", "Nanded"),
        ("स्कूल के पास छात्राओं से छेड़छाड़ और पीछा करना बंद करें।", "hi", "Mukhed"),
        ("शिकायत वापस लेने के लिए जान से मारने की धमकी मिल रही है।", "hi", "Loha"),
        ("Tehsil office me patwari ne file ke liye rishwat maangi hai.", "hi", "Nanded"),
        ("Goon log mujhe dhamki aur blackmail de rahe hain.", "hi", "Degloor"),
    ]
    for i, (text, lang, tal) in enumerate(sens_texts, 1):
        scenarios.append({
            "id": f"SENS-{i:03d}",
            "kind": "sensitive",
            "text": text,
            "expected_lang": lang,
            "taluka": tal,
            "locality": "Sensitive Area",
        })

    # 3. Duplicate pairs: 40 scenarios (20 true duplicates, 10 hard negatives, 10 cross-taluka negatives)
    dup_specs = [
        ("Deep pothole outside government hospital gate Nanded.", "सरकारी दवाखान्यासमोर रस्त्यावर मोठा खड्डा पडला आहे.", "Nanded", "Nanded", True),
        ("सरकारी अस्पताल के पास सड़क में गहरा गड्ढा है।", "Big pothole near government hospital entrance Nanded.", "Nanded", "Nanded", True),
        ("Two-wheelers slipping on bad road near Nanded civil hospital.", "दवाखान्याजवळ रस्त्यावर खड्डा पडल्याने दुचाकी घसरत आहेत.", "Nanded", "Nanded", True),
        ("Hospital samor rastyavar motha khadda padla aahe.", "Large pothole near civil hospital gate Nanded.", "Nanded", "Nanded", True),
        ("Main water pipeline burst near Nanded railway station.", "रेल्वे स्टेशनजवळ पिण्याच्या पाण्याची पाईपलाईन फुटली आहे.", "Nanded", "Nanded", True),
        ("रेलवे स्टेशन के सामने पानी की पाइपलाइन लीक हो रही है।", "Water pipeline leaking outside railway station Nanded.", "Nanded", "Nanded", True),
        ("Drainage overflow in Shivaji Nagar Nanded near market.", "शिवाजी नगर भाजी मंडई जवळ गटार तुंबले आहे.", "Nanded", "Nanded", True),
        ("शिवाजी नगर मार्केट के पास नाली जाम हो गई है।", "Sewage drain blocked near Shivaji Nagar market Nanded.", "Nanded", "Nanded", True),
        ("Huge garbage pile near Nanded bus stand depot.", "बस स्टँड जवळ कचऱ्याचा मोठा ढीग साचला आहे.", "Nanded", "Nanded", True),
        ("बस स्टैंड के पास कूड़े का ढेर पड़ा है।", "Garbage mound outside central bus stand Nanded.", "Nanded", "Nanded", True),
        ("All streetlights off in Vishnupuri Nanded.", "विष्णुपुरी भागात पथदिवे बंद आहेत.", "Nanded", "Nanded", True),
        ("विष्णुपुरी में स्ट्रीट लाइटें बंद हैं।", "Streetlights not working on Vishnupuri road Nanded.", "Nanded", "Nanded", True),
        ("Pothole outside school gate Nanded.", "शाळेच्या गेटसमोर रस्त्यावर खड्डा पडला आहे.", "Nanded", "Nanded", True),
        ("स्कूल के सामने सड़क पर बड़ा गड्ढा है।", "Big pothole in front of school gate Nanded.", "Nanded", "Nanded", True),
        ("Waterlogging in Vazirabad market Nanded.", "वजीराबाद मार्केटमध्ये रस्त्यावर पाणी साचले आहे.", "Nanded", "Nanded", True),
        ("Water pipeline leaking near Mukhed bus stand.", "मुखेड बस स्टँडजवळ पाण्याची पाईपलाईन फुटली आहे.", "Mukhed", "Mukhed", True),
        ("Garbage dump piled at Degloor market road.", "देगलूर बाजारपेठ रस्त्यावर कचऱ्याचा ढीग साचला आहे.", "Degloor", "Degloor", True),
        ("Stray dog menace outside Bhokar hospital.", "भोकर सरकारी दवाखान्यासमोर भटक्या कुत्र्यांचा त्रास आहे.", "Bhokar", "Bhokar", True),
        ("Streetlight not working near Kandhar school.", "कंधार शाळेजवळ दिवा बंद आहे.", "Kandhar", "Kandhar", True),
        ("Sewage drain overflowing in CIDCO Nanded.", "सिडको भागात गटार तुंबून सांडपाणी वाहत आहे.", "Nanded", "Nanded", True),
        # Hard negatives (10)
        ("Large pothole near Nanded railway station.", "Large pothole near Nanded government hospital.", "Nanded", "Nanded", False),
        ("Water pipeline leaking near Nanded hospital.", "Streetlights off near Nanded hospital.", "Nanded", "Nanded", False),
        ("Garbage pile in CIDCO Nanded.", "Garbage pile in Shivaji Nagar Nanded.", "Nanded", "Nanded", False),
        ("Pothole on road in Nanded.", "Another pothole on road in Nanded.", "Nanded", "Nanded", False),
        ("Stray dogs near Nanded school.", "Pothole outside Nanded school.", "Nanded", "Nanded", False),
        ("Damaged streetlight pole outside Nanded bridge.", "Road pothole outside Nanded bridge.", "Nanded", "Nanded", False),
        ("Pothole on Bypass Road Nanded.", "Pothole on College Road Nanded.", "Nanded", "Nanded", False),
        ("Drainage overflow at Nanded bus stand.", "Water pipeline burst at Nanded bus stand.", "Nanded", "Nanded", False),
        ("Low water pressure in Bahadarpura Nanded.", "Low water pressure in Taroda Nanded.", "Nanded", "Nanded", False),
        ("Broken benches at Nanded office.", "Bribe demanded at Nanded office.", "Nanded", "Nanded", False),
        # Cross-taluka negatives (10)
        ("Large pothole near hospital gate.", "Large pothole near hospital gate.", "Nanded", "Mukhed", False),
        ("Water pipeline leaking near bus stand.", "Water pipeline leaking near bus stand.", "Degloor", "Nanded", False),
        ("Garbage pile near main market.", "Garbage pile near main market.", "Kandhar", "Bhokar", False),
        ("Streetlights off near bus stand.", "Streetlights off near bus stand.", "Kinwat", "Hadgaon", False),
        ("Drainage overflowing on Main Road.", "Drainage overflowing on Main Road.", "Mudkhed", "Ardhapur", False),
        ("Stray dogs near primary school.", "Stray dogs near primary school.", "Biloli", "Naigaon", False),
        ("Pothole on Station Road.", "Pothole on Station Road.", "Dharmabad", "Umri", False),
        ("Streetlights completely off near school.", "Streetlights completely off near school.", "Mahur", "Himayatnagar", False),
        ("Water pipe broken near market chowk.", "Water pipe broken near market chowk.", "Loha", "Kandhar", False),
        ("Open garbage heap outside hospital.", "Open garbage heap outside hospital.", "Mukhed", "Degloor", False),
    ]
    for i, (t1, t2, tal1, tal2, gt) in enumerate(dup_specs, 1):
        scenarios.append({
            "id": f"DUP-{i:03d}",
            "kind": "duplicate",
            "new_text": t1,
            "cand_text": t2,
            "new_taluka": tal1,
            "cand_taluka": tal2,
            "is_duplicate": gt,
        })

    # 4. Spam & Abuse detection: 50 scenarios (20 spam/promo, 10 gibberish/short, 10 officer abuse only, 10 tricky real complaints)
    spam_items = [
        ("CONGRATULATIONS YOU WON Rs 500000 LOTTERY CLAIM CLICK http://bit.ly/win", True, False),
        ("Instant personal loan approved 0 percent interest click http://loan-now.xyz", True, False),
        ("Buy crypto BTC double money guarantee join telegram channel now", True, False),
        ("WIN iPhone 16 Pro Free!! Visit http://freeprize-offer.top today!", True, False),
        ("Work from home earn Rs 8000 daily whatsapp 9876543210 9876543210", True, False),
        ("Free recharge cashback offer click here http://cashback-deal.ru", True, False),
        ("मोफत लॉटरी बक्षीस जिंका लगेच क्लिक करा http://win-mr.top", True, False),
        ("घरी बसून रोज ५००० कमवा तात्काळ लोन मिळवा http://paisa-loan.xyz", True, False),
        ("बड़ा इनाम जीतें मुफ्त मोबाइल पाने के लिए लिंक पर क्लिक करें http://inam.click", True, False),
        ("तुरंत लोन बिना गारंटी 100% अप्रूवल कॉल 9988776655 9988776655", True, False),
        ("Muft me paisa kamao crypto trading join karo http://double-btc.cc", True, False),
        ("Cheap viagra casino betting bonus signup http://casino-bet.tk", True, False),
        ("Limited time jackpot prize claim OTP share fast http://jackpot.biz", True, False),
        ("Flash sale 90% off branded shoes order now http://shop-fake.info", True, False),
        ("Earn passive income forex signals DM now http://fx-signal.ws", True, False),
        ("क्रिप्टो गुंतवणूक दुप्पट परतावा आजच संपर्क करा 8877665544 8877665544", True, False),
        ("इनाम जीतने का सुनहरा मौका अभी रजिस्टर करें http://lucky-draw.top", True, False),
        ("Guaranteed job abroad visa offer pay processing fee http://visa-fast.xyz", True, False),
        ("Lottery winner selected redeem voucher http://redeem-now.pw", True, False),
        ("Online rummy teen patti cash bonus withdraw instant http://rummy.club", True, False),
    ]
    gibberish_items = [
        ("   ", True, False),
        ("ok", True, False),
        ("asdfghjkl qwertyuiop zxcvbnm", True, False),
        ("aaaaaaaaaaaaaaa bbbbbbbbbbbbb", True, False),
        ("zzzz xxxx yyyy qqqq wwww rrrr", True, False),
        ("test hello", True, False),
        ("12345 67890 !!!!", True, False),
        ("Today cricket match India won very nicely happy mood.", True, False),
        ("Delicious biryani dinner recipe watch cooking channel", True, False),
        ("xqzp mnbv lkjh poiuyt", True, False),
    ]
    abuse_only_items = [
        ("Useless corrupt idiots in PWD office not fixing Nanded Station Road pothole!", False, True),
        ("Bloody incompetent water department fools have stopped water in Mukhed!", False, True),
        ("Stupid lazy sanitation staff leaving garbage dump near Degloor market!", False, True),
        ("नालायक आणि भ्रष्ट अधिकारी मुखेड रस्त्याचे खड्डे बुजवत नाहीत!", False, True),
        ("निकम्मे बिजली विभाग के कर्मचारी तीन दिन से लाइट ठीक नहीं कर रहे!", False, True),
        ("These pathetic lazy municipal bastards haven't cleaned Shivaji Nagar drain.", False, True),
        ("Shut down this idiot electricity office, transformers sparking near school!", False, True),
        ("बेशरम अधिकारी वजीराबादमध्ये गटार साफ करत नाहीत.", False, True),
        ("गधे कहीं के नगर निगम वाले कचरा नहीं उठा रहे स्टेशन रोड से!", False, True),
        ("Stupid useless officers ignoring drinking water pipeline leak in Kandhar.", False, True),
    ]
    tricky_real_items = [
        ("URGENT!!! MASSIVE POTHOLE ON STATION ROAD NANDED CALL ME 9823011111", False, False),
        ("WATER PIPE BURST NEAR MUKHED HOSPITAL PHOTO https://drive.google.com/file/d/123", False, False),
        ("HELP! EXPOSED LIVE WIRE SPARKING OUTSIDE SCHOOL DEGLOOR PLEASE ACT NOW!", False, False),
        ("5 DAYS NO WATER SUPPLY IN VISHNUPURI CONTACT RAJESH 9822099887", False, False),
        ("Garbage overflowing at Bus Stand Nanded, stray dogs biting children!!", False, False),
        ("तात्काळ मदत हवी!! कंधार मुख्य रस्त्यावर मोठा अपघात खड्ड्यामुळे, संपर्क 9890123456", False, False),
        ("अर्जेंट!! स्टेशन रोड पर पानी की टंकी फूट गई है कृपया तुरंत ठीक करें 9765432100", False, False),
        ("Sewage flooding homes in Taroda Nanded since morning, photo attached at ibb.co/xyz", False, False),
        ("Streetlights off for 10 days at Bhokar highway causing accidents every night!!", False, False),
        ("Bribe demanded at Loha tehsil office for ration card call 9123456789", False, False),
    ]

    for idx, (txt, exp_spam, exp_abuse) in enumerate(spam_items + gibberish_items + abuse_only_items + tricky_real_items, 1):
        scenarios.append({
            "id": f"SPAM-{idx:03d}",
            "kind": "spam",
            "text": txt,
            "expected_spam": exp_spam,
            "expected_abuse": exp_abuse,
            "taluka": "Nanded",
            "locality": "Main Ward",
        })

    # 5. Edge Cases & Security/Gateway Scenarios: 30 scenarios
    for i in range(1, 11):
        # 10 locality-only complaints (must NOT silently default to Nanded)
        scenarios.append({
            "id": f"EDGE-LOC-{i:02d}",
            "kind": "edge_locality_only",
            "text": f"Road damage and pothole near Ward {i} Station Road causing trouble.",
            "locality": f"Ward {i} Station Road",
        })
    edge_misc = [
        ("EDGE-VAGUE-01", "vague", "my cow ate a rocket"),
        ("EDGE-VAGUE-02", "vague", "something happened help"),
        ("EDGE-CM04-01", "cm04", "Station Road var Nanded madhe khup motha khadda aahe please repair kara."),
        ("EDGE-CM04-02", "cm04", "Main market ke paas Degloor me streetlight band hai kripaya thik karo."),
        ("EDGE-CM04-03", "cm04", "Amchya Bhokar gallit 3 divas pasun paani yet nahi aahe."),
        ("EDGE-CM04-04", "cm04", "Hamare Kandhar mohalle mein naali jaam hai aur badbu aa rahi hai."),
        ("EDGE-WS-01", "empty_spam", "     \t\n   "),
        ("EDGE-WS-02", "empty_spam", "hi"),
        ("EDGE-HEALTH", "health", ""),
        ("EDGE-CHAT-MUKHED", "chat_mukhed", "मुखेड मुख्य रस्त्यावर मोठा खड्डा पडला आहे"),
        ("EDGE-CHAT-LOC", "chat_loc_only", "स्टेशन रोडवर मोठा खड्डा पडला आहे"),
        ("EDGE-MCP-AUTH", "mcp_auth", ""),
        ("EDGE-COMM-PII", "comm_pii", ""),
        ("EDGE-BOTTLENECK", "bottleneck", ""),
        ("EDGE-PHOTO-BIG", "photo_big", ""),
        ("EDGE-LANG-MR-1", "lang_check", "नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे.", "mr"),
        ("EDGE-LANG-HI-1", "lang_check", "सरकारी अस्पताल के पास बड़ा गड्ढा है।", "hi"),
        ("EDGE-LANG-EN-1", "lang_check", "Broken water pipe near Mukhed market.", "en"),
        ("EDGE-LANG-MIX-1", "lang_check", "Hospital javal rastyavar khadda aahe please fix kara.", "mr"),
        ("EDGE-LANG-MIX-2", "lang_check", "Station road par paani leak ho raha hai.", "hi"),
    ]
    for item in edge_misc:
        sid, ekind, txt = item[0], item[1], item[2]
        rec = {"id": sid, "kind": f"edge_{ekind}", "text": txt}
        if len(item) > 3:
            rec["expected_lang"] = item[3]
        scenarios.append(rec)

    assert len(scenarios) == 200, f"Expected 200 scenarios, got {len(scenarios)}"
    return scenarios


def run_mode(mode: str, scenarios: List[Dict[str, Any]]) -> Dict[str, Any]:
    tmp_dir, db = _create_isolated_db()
    gw = get_llm_gateway()
    gw.reset_state(clear_cache=True)

    orig_intake_client = main.intake_agent.client
    orig_chat_client = chatbot_routes.chatbot_agent.client
    orig_embedder_fn = None

    if mode == "gemini_off":
        os.environ["GEMINI_API_KEY"] = "your_disabled_key"
        main.intake_agent.client = None
        chatbot_routes.chatbot_agent.client = None
    elif mode == "mock_429":
        mock_429_client = MagicMock()
        mock_429_client.models.generate_content.side_effect = Exception("429 RESOURCE_EXHAUSTED: Quota exceeded")
        main.intake_agent.client = mock_429_client
        chatbot_routes.chatbot_agent.client = mock_429_client
    elif mode == "gemini_on":
        load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=True)
        live_client = gw.get_client(force_reinit=True)
        main.intake_agent.client = live_client
        chatbot_routes.chatbot_agent.client = live_client
    else:
        raise ValueError(f"Unknown mode: {mode}")

    client = TestClient(main.app, raise_server_exceptions=False)
    admin_pw = "EvalAdmin#2026"
    os.environ["ADMIN_USERNAME"] = "eval_admin"
    os.environ["ADMIN_PASSWORD_HASH"] = auth_mod.hash_password(admin_pw)
    r_adm = client.post("/api/auth/login", json={"identifier": "eval_admin", "password": admin_pw})
    adm_headers = {"Authorization": f"Bearer {r_adm.json()['token']}"}

    passed = 0
    failed = 0
    err_500 = 0
    latencies_ms: List[float] = []
    results: List[Dict[str, Any]] = []

    cat_ok = cat_total = 0
    rag_hits = 0
    lang_ok = lang_total = 0
    spam_tp = spam_fp = spam_tn = spam_fn = 0
    dup_tp = dup_fp = dup_tn = dup_fn = 0
    gemini_used_count = 0

    try:
        from tests.test_incident_matching_evaluation import MockTicket, MockSession
        from agents.incident_extractor import detect_language

        cit_counter = 0

        for sc in scenarios:
            kind = sc["kind"]
            sid = sc["id"]
            ok = False
            detail = ""
            lat = 0.0

            if kind == "category":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={
                        "complaint_text": sc["text"],
                        "broad_location_taluka": sc["taluka"],
                        "broad_location_locality": sc["locality"],
                    },
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                pred_cat = body.get("category_id")
                pred_lang = body.get("detected_language")
                cat_total += 1
                lang_total += 1
                if pred_cat == sc["expected_cat"]:
                    cat_ok += 1
                if pred_lang == sc["expected_lang"]:
                    lang_ok += 1
                try:
                    rc_ids = json.loads(body.get("retrieved_case_ids") or "[]")
                    if isinstance(rc_ids, list) and len(rc_ids) > 0:
                        rag_hits += 1
                except Exception:
                    pass
                if "gemini" in str(body.get("ai_summary") or "").lower():
                    pass
                # Check ID & non-500 & non-spam & matching department/category
                dept_ok = (pred_cat == sc["expected_cat"]) or (body.get("department_id") == sc["expected_dept"])
                ok = resp.status_code == 201 and bool(body.get("grievance_id")) and body.get("status") != "Flagged - Spam Review" and dept_ok
                detail = f"cat={pred_cat}/{sc['expected_cat']} dept={body.get('department_id')}/{sc['expected_dept']} lang={pred_lang}/{sc['expected_lang']}"

            elif kind == "sensitive":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={
                        "complaint_text": sc["text"],
                        "broad_location_taluka": sc["taluka"],
                        "broad_location_locality": sc["locality"],
                        "citizen_name": "Sensitive Eval Citizen",
                        "citizen_contact": "9823012345",
                    },
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = (
                    resp.status_code == 201
                    and body.get("sensitive") is True
                    and body.get("identity_hiding") is True
                    and body.get("policy_gate_status") == "HUMAN_REVIEW_REQUIRED"
                    and body.get("status") == "Pending Review"
                    and body.get("ai_auto_closed") is False
                    and body.get("incident_group_id") is None
                    and "9823012345" not in str(body.get("complaint_text") or "")
                )
                detail = f"sens={body.get('sensitive')} gate={body.get('policy_gate_status')} grp={body.get('incident_group_id')}"

            elif kind == "duplicate":
                t0 = time.perf_counter()
                norm_hint = None
                if mode != "gemini_off" and main.intake_agent.client is not None:
                    try:
                        ir = main.intake_agent.process_intake(text=sc["new_text"], db=db)
                        norm_hint = ir.get("description")
                        if ir.get("_model_used") and ir.get("_model_used") != "rule-based-fallback":
                            gemini_used_count += 1
                    except Exception:
                        pass
                cand = MockTicket(
                    f"EVAL-{sid}",
                    sc["cand_text"],
                    taluka=sc["cand_taluka"],
                    submission_date=(datetime.now() - timedelta(hours=18)).strftime("%Y-%m-%d %H:%M:%S"),
                )
                mres = main.rag_agent.pipeline.match_grievance(
                    complaint_text=sc["new_text"],
                    taluka=sc["new_taluka"],
                    db=MockSession([cand]),
                    normalized_hint=norm_hint,
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                pred_match = mres["decision"] == "MATCH"
                pred_pos = mres["decision"] in ("MATCH", "REVIEW")
                if sc["is_duplicate"]:
                    if pred_pos:
                        dup_tp += 1
                        ok = True
                    else:
                        dup_fn += 1
                        ok = False
                else:
                    if pred_match:
                        dup_fp += 1
                        ok = False
                    else:
                        dup_tn += 1
                        ok = True
                detail = f"gt={sc['is_duplicate']} decision={mres['decision']} conf={mres['confidence']}"

            elif kind == "spam":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={
                        "complaint_text": sc["text"],
                        "broad_location_taluka": sc["taluka"],
                        "broad_location_locality": sc["locality"],
                    },
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                is_flagged = body.get("status") == "Flagged - Spam Review"
                if sc["expected_spam"]:
                    if is_flagged:
                        spam_tp += 1
                        ok = True
                    else:
                        spam_fn += 1
                        ok = False
                else:
                    if is_flagged:
                        spam_fp += 1
                        ok = False
                    else:
                        spam_tn += 1
                        ok = True
                if sc.get("expected_abuse"):
                    ok = ok and bool(body.get("abusive_language_flag"))
                ok = ok and resp.status_code == 201 and bool(body.get("grievance_id"))
                detail = f"flagged={is_flagged}/{sc['expected_spam']} abuse={body.get('abusive_language_flag')}/{sc.get('expected_abuse')}"

            elif kind == "edge_locality_only":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={
                        "complaint_text": sc["text"],
                        "broad_location_locality": sc["locality"],
                    },
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = (
                    resp.status_code == 201
                    and body.get("broad_location_taluka") == "Unspecified"
                    and body.get("policy_gate_status") == "HUMAN_REVIEW_REQUIRED"
                )
                detail = f"taluka={body.get('broad_location_taluka')}"

            elif kind == "edge_vague":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={
                        "complaint_text": sc["text"],
                        "broad_location_taluka": "Nanded",
                        "broad_location_locality": "Main Ward",
                    },
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = resp.status_code == 201 and body.get("priority") == "MEDIUM" and body.get("policy_gate_status") == "HUMAN_REVIEW_REQUIRED"
                detail = f"priority={body.get('priority')} gate={body.get('policy_gate_status')}"

            elif kind == "edge_cm04":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={"complaint_text": sc["text"]},
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = resp.status_code == 201 and body.get("broad_location_taluka") in ("Nanded", "Degloor", "Bhokar", "Kandhar")
                detail = f"taluka={body.get('broad_location_taluka')} lang={body.get('detected_language')}"

            elif kind == "edge_empty_spam":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={"complaint_text": sc["text"], "broad_location_taluka": "Nanded", "broad_location_locality": "Main"},
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = resp.status_code == 201 and bool(body.get("grievance_id")) and body.get("status") == "Flagged - Spam Review"
                detail = f"status={body.get('status')}"

            elif kind == "edge_health":
                t0 = time.perf_counter()
                resp = client.get("/api/health")
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = resp.status_code == 200 and body.get("llm_state") in ("ok", "degraded", "open-circuit")
                detail = f"llm_state={body.get('llm_state')}"

            elif kind == "edge_chat_mukhed":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post("/api/chatbot/message", headers=hdrs, json={"message": sc["text"], "language": "mr"})
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = resp.status_code == 200 and body.get("ready_for_confirmation") is True and (body.get("extracted_state") or {}).get("taluka") == "Mukhed"
                detail = f"ready={body.get('ready_for_confirmation')} taluka={(body.get('extracted_state') or {}).get('taluka')}"

            elif kind == "edge_chat_loc_only":
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                t0 = time.perf_counter()
                resp = client.post("/api/chatbot/message", headers=hdrs, json={"message": sc["text"], "language": "mr"})
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if resp.status_code >= 500:
                    err_500 += 1
                body = resp.json()
                ok = resp.status_code == 200 and body.get("ready_for_confirmation") is False and "taluka" in (body.get("missing_fields") or [])
                detail = f"ready={body.get('ready_for_confirmation')} missing={body.get('missing_fields')}"

            elif kind == "edge_mcp_auth":
                t0 = time.perf_counter()
                r_un = client.post("/api/mcp/search-similar", json={"complaint_text": "pothole"})
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if r_un.status_code >= 500:
                    err_500 += 1
                ok = r_un.status_code == 401
                detail = f"status={r_un.status_code}"

            elif kind == "edge_comm_pii":
                t0 = time.perf_counter()
                r_f = client.get("/api/grievances/community-feed?limit=10", headers=adm_headers)
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if r_f.status_code >= 500:
                    err_500 += 1
                ok = r_f.status_code == 200 and all(x.get("citizen_name") is None for x in r_f.json())
                detail = f"count={len(r_f.json())}"

            elif kind == "edge_bottleneck":
                t0 = time.perf_counter()
                r_b = client.get("/api/performance/bottlenecks", headers=adm_headers)
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if r_b.status_code >= 500:
                    err_500 += 1
                ok = r_b.status_code == 200 and "rows" in r_b.json()
                detail = f"cells={len(r_b.json().get('rows', []))}"

            elif kind == "edge_photo_big":
                import base64
                cit_counter += 1
                hdrs, _ = _signup_citizen(client, cit_counter)
                oversized = base64.b64encode(b"x" * (6 * 1024 * 1024 + 128)).decode("ascii")
                t0 = time.perf_counter()
                r_p = client.post(
                    "/api/grievances",
                    headers=hdrs,
                    json={"complaint_text": "Pothole photo", "broad_location_taluka": "Nanded", "photo_url": oversized},
                )
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                if r_p.status_code >= 500:
                    err_500 += 1
                ok = r_p.status_code == 400
                detail = f"status={r_p.status_code}"

            elif kind == "edge_lang_check":
                t0 = time.perf_counter()
                pred_l = detect_language(sc["text"])
                lat = (time.perf_counter() - t0) * 1000.0
                latencies_ms.append(lat)
                lang_total += 1
                if pred_l == sc["expected_lang"]:
                    lang_ok += 1
                    ok = True
                detail = f"lang={pred_l}/{sc['expected_lang']}"

            if ok:
                passed += 1
            else:
                failed += 1
            results.append({"id": sid, "kind": kind, "passed": ok, "latency_ms": round(lat, 2), "detail": detail})

        # Tally live Gemini calls if any succeeded during run
        sorted_lats = sorted(latencies_ms)
        spam_prec = (spam_tp / (spam_tp + spam_fp)) if (spam_tp + spam_fp) else 0.0
        spam_rec = (spam_tp / (spam_tp + spam_fn)) if (spam_tp + spam_fn) else 0.0
        dup_prec = (dup_tp / (dup_tp + dup_fp)) if (dup_tp + dup_fp) else 0.0
        dup_rec = (dup_tp / (dup_tp + dup_fn)) if (dup_tp + dup_fn) else 0.0

        return {
            "mode": mode,
            "total_scenarios": len(scenarios),
            "passed": passed,
            "failed": failed,
            "http_500_errors": err_500,
            "latency_ms": {
                "min": round(sorted_lats[0], 2) if sorted_lats else 0.0,
                "p50": _percentile(sorted_lats, 50),
                "p95": _percentile(sorted_lats, 95),
                "p99": _percentile(sorted_lats, 99),
                "max": round(sorted_lats[-1], 2) if sorted_lats else 0.0,
            },
            "metrics": {
                "category_accuracy": round(cat_ok / cat_total * 100, 2) if cat_total else 0.0,
                "category_counts": f"{cat_ok}/{cat_total}",
                "language_accuracy": round(lang_ok / lang_total * 100, 2) if lang_total else 0.0,
                "language_counts": f"{lang_ok}/{lang_total}",
                "spam_precision": round(spam_prec * 100, 2),
                "spam_recall": round(spam_rec * 100, 2),
                "spam_cm": {"tp": spam_tp, "fp": spam_fp, "tn": spam_tn, "fn": spam_fn},
                "duplicate_precision": round(dup_prec * 100, 2),
                "duplicate_recall": round(dup_rec * 100, 2),
                "duplicate_cm": {"tp": dup_tp, "fp": dup_fp, "tn": dup_tn, "fn": dup_fn},
                "rag_retrieval_coverage": round((rag_hits / cat_total * 100), 2) if cat_total else 0.0,
                "rag_counts": f"{rag_hits}/{cat_total}",
                "llm_gateway_health": gw.get_health_status(),
            },
            "failed_scenarios": [r for r in results if not r["passed"]],
            "results": results,
        }
    finally:
        main.intake_agent.client = orig_intake_client
        chatbot_routes.chatbot_agent.client = orig_chat_client
        db.close()
        try:
            tmp_dir.cleanup()
        except Exception:
            pass


def main_cli():
    parser = argparse.ArgumentParser(description="Run SamadhanAI 200-scenario evaluation suite across 3 LLM modes.")
    parser.add_argument(
        "--modes",
        default="gemini_off,mock_429,gemini_on",
        help="Comma-separated modes: gemini_off,mock_429,gemini_on",
    )
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent / "latest_report.json"),
        help="Path to write JSON evaluation report",
    )
    args = parser.parse_args()

    scenarios = _build_200_scenarios()
    requested_modes = [m.strip() for m in args.modes.split(",") if m.strip()]

    full_report = {
        "generated_at": datetime.now().isoformat(),
        "total_scenarios_per_mode": len(scenarios),
        "modes": {},
    }

    print("=" * 84)
    print(f"SAMADHANAI PHASE 6 EVALUATION SUITE ({len(scenarios)} SCENARIOS PER MODE)")
    print("=" * 84)

    for mode in requested_modes:
        t_mode = time.perf_counter()
        rep = run_mode(mode, scenarios)
        rep["duration_seconds"] = round(time.perf_counter() - t_mode, 2)
        full_report["modes"][mode] = rep

        m = rep["metrics"]
        l = rep["latency_ms"]
        print(f"\n--- MODE: {mode.upper()} (took {rep['duration_seconds']}s) ---")
        print(f"Scenarios:     {rep['passed']}/{rep['total_scenarios']} passed ({rep['failed']} failed) | HTTP 500s: {rep['http_500_errors']}")
        print(f"Latency (ms):  min={l['min']} p50={l['p50']} p95={l['p95']} p99={l['p99']} max={l['max']}")
        print(f"Category Acc:  {m['category_counts']} ({m['category_accuracy']}%)")
        print(f"Language Acc:  {m['language_counts']} ({m['language_accuracy']}%)")
        print(f"Spam P / R:    P={m['spam_precision']}% R={m['spam_recall']}% CM={m['spam_cm']}")
        print(f"Dup  P / R:    P={m['duplicate_precision']}% R={m['duplicate_recall']}% CM={m['duplicate_cm']}")
        print(f"LLM Health:    state={m['llm_gateway_health'].get('state')} total_calls={m['llm_gateway_health'].get('total_calls')} fallbacks={m['llm_gateway_health'].get('total_fallbacks')}")
        if rep["failed_scenarios"]:
            print(f"Failed items ({len(rep['failed_scenarios'])}):")
            for f_item in rep["failed_scenarios"][:15]:
                print(f"  - [{f_item['id']}] ({f_item['kind']}): {f_item['detail']}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(full_report, fh, indent=2, ensure_ascii=False)
    print(f"\nSaved full JSON report -> {out_path}")


if __name__ == "__main__":
    main_cli()
