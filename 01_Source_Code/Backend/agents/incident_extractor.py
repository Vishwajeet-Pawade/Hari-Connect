"""
Structured Incident Extractor for Multilingual Grievances (Marathi, Hindi, English).
Extracts canonical problem types, sub-types, location entities (Taluka, Locality, Landmark, Street),
and incident attributes to enable precise duplicate detection and prevent false merges.
"""

import re
from typing import Optional, List
from pydantic import BaseModel, Field

# ── Canonical Talukas in Nanded District ──────────────────────────────────────
TALUKA_MAPPINGS = {
    "nanded": "Nanded", "ardhapur": "Ardhapur", "mudkhed": "Mudkhed",
    "bhokar": "Bhokar", "biloli": "Biloli", "degloor": "Degloor",
    "kandhar": "Kandhar", "loha": "Loha", "naigaon": "Naigaon",
    "hadgaon": "Hadgaon", "kinwat": "Kinwat", "mahur": "Mahur",
    "dharmabad": "Dharmabad", "umri": "Umri", "himayatnagar": "Himayatnagar",
    "mukhed": "Mukhed",
    # Major Maharashtra Districts & Talukas
    "nashik": "Nashik", "nasik": "Nashik", "pune": "Pune", "mumbai": "Mumbai",
    "thane": "Thane", "nagpur": "Nagpur", "aurangabad": "Chhatrapati Sambhajinagar",
    "chhatrapati sambhajinagar": "Chhatrapati Sambhajinagar", "sambhajinagar": "Chhatrapati Sambhajinagar",
    "latur": "Latur", "parbhani": "Parbhani", "hingoli": "Hingoli", "jalna": "Jalna",
    "beed": "Beed", "solapur": "Solapur", "kolhapur": "Kolhapur", "amravati": "Amravati",
    "satara": "Satara", "sangli": "Sangli", "ahmednagar": "Ahilyanagar",
    # Devanagari
    "नांदेड": "Nanded", "नांदेड़": "Nanded", "भोकर": "Bhokar", "कंधार": "Kandhar",
    "मुखेड": "Mukhed", "लोहा": "Loha", "देगलूर": "Degloor", "बिलोली": "Biloli",
    "मुदखेड": "Mudkhed", "किनवट": "Kinwat", "माहूर": "Mahur", "हदगाव": "Hadgaon",
    "अर्धापूर": "Ardhapur", "नायगाव": "Naigaon", "धर्माबाद": "Dharmabad",
    "उमरी": "Umri", "हिमायतनगर": "Himayatnagar",
    "नाशिक": "Nashik", "पुणे": "Pune", "मुंबई": "Mumbai", "ठाणे": "Thane",
    "नागपूर": "Nagpur", "लातूर": "Latur", "परभणी": "Parbhani", "हिंगोली": "Hingoli",
    "जालना": "Jalna", "बीड": "Beed", "सोलापूर": "Solapur", "कोल्हापूर": "Kolhapur",
    "औरंगाबाद": "Chhatrapati Sambhajinagar", "संभाजीनगर": "Chhatrapati Sambhajinagar"
}

# ── Canonical Localities in Nanded ───────────────────────────────────────────
LOCALITY_MAPPINGS = {
    "vishnupuri": "Vishnupuri", "विष्णुपुरी": "Vishnupuri",
    "bahadarpura": "Bahadarpura", "बहादरपुरा": "Bahadarpura", "बहादुरपुरा": "Bahadarpura",
    "shivaji nagar": "Shivaji Nagar", "shivajinagar": "Shivaji Nagar", "शिवाजी नगर": "Shivaji Nagar",
    "vazirabad": "Vazirabad", "wazirabad": "Vazirabad", "वजीराबाद": "Vazirabad",
    "degloor naka": "Degloor Naka", "देगलूर नाका": "Degloor Naka",
    "workshop": "Workshop", "वर्कशॉप": "Workshop",
    "taroda": "Taroda", "taroda naka": "Taroda", "तरोडा": "Taroda", "तरौड़ा": "Taroda",
    "gautam nagar": "Gautam Nagar", "गौतम नगर": "Gautam Nagar",
    "khadkpura": "Khadkpura", "खडकपुरा": "Khadkpura",
    "cidco": "CIDCO", "सिडको": "CIDCO"
}

# ── Canonical Streets / Roads ─────────────────────────────────────────────────
ROAD_PATTERNS = {
    "Station Road": [
        "station road", "स्टेशन रोड", "स्टेशन रोडवर", "स्टेशन रोड पर", "station road par"
    ],
    "Main Road": [
        "main road", "मुख्य रस्ता", "मेन रोड", "मुख्य सड़क", "main street",
        "मुख्य रस्त्यावर", "मुख्य रस्त्या", "मुख्य सड़क पर"
    ],
    "Highway": [
        "highway", "हायवे", "महामार्ग", "national highway"
    ],
    "Bypass Road": [
        "bypass", "बायपास", "ring road", "रिंग रोड"
    ],
    "College Road": [
        "college road", "कॉलेज रोड", "कॉलेज रस्ता"
    ]
}

# ── Canonical Landmarks (Distinct physical buildings/infrastructure) ──────────
LANDMARK_SYNONYMS = {
    "hospital": [
        "civil hospital", "gov hospital", "government hospital", "dispensary", "clinic", "hospital",
        "दवाखाना", "रुग्णालय", "सरकारी दवाखाना", "सरकारी रुग्णालय", "हॉस्पिटल", "सरकारी हॉस्पिटल",
        "अस्पताल", "सरकारी अस्पताल", "इस्पताल", "प्राथमिक आरोग्य केंद्र", "phc",
        "दवाखान्या", "रुग्णालया"
    ],
    "railway_station": [
        "railway station", "train station", "railway junction",
        "रेल्वे स्टेशन", "रेलवे स्टेशन", "रेल्वे स्थानक", "रेलवे जंक्शन", "स्टेशन परिसर",
        "स्टेशन चौक", "स्टेशन समोर", "स्टेशन के सामने", "स्थानका", "स्थानक"
    ],
    "bus_stand": [
        "bus stand", "bus stop", "bus depot", "st stand",
        "बस स्टँड", "बस स्टैंड", "बस स्थानक", "बस थांबा", "बस अड्डा", "एसटी स्टँड", "डेपो", "आगार",
        "स्थानक", "स्टँड"
    ],
    "school": [
        "primary school", "high school", "school", "college", "vidyalaya",
        "शाळा", "प्राथमिक शाळा", "हायस्कूल", "कॉलेज", "महाविद्यालय", "स्कूल", "विद्यालय",
        "शाळे"
    ],
    "police_station": [
        "police station", "police chowki", "police thana",
        "पोलीस स्टेशन", "पोलीस ठाणे", "पोलीस चौकी", "थाना", "कोतवाली"
    ],
    "market": [
        "bazaar", "bazar", "mandi", "market", "chowk",
        "बाजार", "मार्केट", "मंडी", "चौक", "गांधी चौक", "मंडई", "भाजी मंडई"
    ],
    "bridge": [
        "flyover", "overbridge", "bridge", "culvert",
        "उड्डाणपूल", "पूल", "पुल", "कल्व्हर्ट"
    ]
}

# ── Problem Types and Subtypes ───────────────────────────────────────────────
PROBLEM_DEFINITIONS = {
    "road_damage": {
        "category_id": "C001",
        "category": "Roads and Infrastructure",
        "problem_type": "Road Damage",
        "keywords": [
            "खड्डा", "खड्डे", "खड्ड्या", "गड्ढा", "गड्ढे", "गड्ढों", "pothole", "potholes",
            "रस्ता तुटला", "सड़क खराब", "सड़क टूटी", "broken road", "damaged road", "cave-in",
            "डामर", "तडे", "गिट्टी", "खड्ड्यांमुळे", "crater", "road surface", "bad road",
            "broken surface", "bad road", "khadda", "khadde", "khaddya", "gaddha", "gaddhe",
            "rasta", "rastyavar", "sadak", "रास्ते", "बाइक सवार गिर", "गिर रहे", "फिसल रहे",
            "घसरली", "दुचाकी घसरली", "skidding", "skid"
        ],
        "subtypes": {
            "pothole": ["खड्डा", "खड्डे", "गड्ढा", "गड्ढे", "pothole", "potholes", "crater", "khadda", "gaddha"],
            "cave_in": ["खचला", "धसला", "cave in", "sinkhole"],
            "broken_surface": ["उखडला", "तुटला", "खराब", "टूटी", "broken", "damaged"]
        }
    },
    "water_leakage": {
        "category_id": "C003",
        "category": "Water Supply",
        "problem_type": "Water Leakage",
        "keywords": [
            "पाणी गळती", "नल गळती", "पाईपलाईन", "पाइपलाइन", "पानी लीकेज", "जल रिसाव", "फूट गई", "गळती",
            "water leakage", "pipeline burst", "pipe burst", "pipe leak", "water waste", "leaking water",
            "water leaking", "drinking water", "pipeline ruptured", "ruptured", "rupture", "burst",
            "water wasting", "pipeline", "pipe leakage", "पिण्याचे पाणी", "फुटली", "पाईप",
            "water leackage", "leackage", "leakege", "water leak", "water pipe", "water problem", "पाणी समस्या"
        ],
        "subtypes": {
            "pipeline_burst": ["फूट", "burst", "तुटली पाइप", "पाइप टूट", "ruptured", "rupture"],
            "leakage": ["गळती", "लीकेज", "रिसाव", "leak", "wasting", "leackage", "leakege"]
        }
    },
    "water_shortage": {
        "category_id": "C004",
        "category": "Water Supply",
        "problem_type": "Water Supply Shortage",
        "keywords": [
            "पाणी येत नाही", "पाणीपुरवठा बंद", "पानी नहीं आ रहा", "पानी की किल्लत", "नल में पानी नहीं",
            "no water supply", "water shortage", "low water pressure", "dirty drinking water",
            "water pressure", "water supply"
        ],
        "subtypes": {
            "no_supply": ["पाणी येत नाही", "पानी नहीं", "no water"],
            "contaminated": ["घाण पाणी", "गंदा पानी", "contaminated water", "smelly water"]
        }
    },
    "sanitation_waste": {
        "category_id": "C007",
        "category": "Sanitation and Waste",
        "problem_type": "Garbage & Sanitation",
        "keywords": [
            "कचरा", "कचऱ्याचा ढीग", "घाण", "कूड़ा", "कूड़े", "कूड़े का ढेर", "कचरा पेटी", "गंदगी", "कचरे का ढेर", "सफाई",
            "garbage dump", "waste accumulation", "trash", "uncollected waste", "dustbin overflow",
            "garbage pile", "trash pile", "uncollected trash", "waste", "rubbish", "litter",
            "garbage mound", "dump", "garbage accumulated", "waste accumulated", "कचरा साचला",
            "कचरा जमा झाला", "कचरा जमा", "कूड़ा जमा", "garbage", "कचऱ्याची", "कचऱ्या", "ढीग", "साचला"
        ],
        "subtypes": {
            "garbage_dump": ["कचरा", "कूड़ा", "कूड़े", "ढेर", "कचरा ढीग", "garbage", "trash", "pile", "mound"],
            "dead_animal": ["मेलेले जनावर", "मरा हुआ जानवर", "dead animal"]
        }
    },
    "drainage_overflow": {
        "category_id": "C008",
        "category": "Drainage and Flooding",
        "problem_type": "Drainage Overflow",
        "keywords": [
            "सांडपाणी", "गटर", "गटार", "गटर तुंबले", "नाली जाम", "नाली ओवरफ्लो", "गंदा पानी सड़क पर",
            "drain overflow", "sewer blockage", "drainage choke", "gutter overflow", "sewage leak",
            "sewage gutter", "drainage overflow", "sewer", "drainage", "drain", "gutter", "नाली",
            "गटर", "गटार", "तुंबले", "चोक",
            "water accumulation", "waterlogging", "water logged", "पाणी साचले", "जलभराव", "पानी भर"
        ],
        "subtypes": {
            "open_drain": ["उघडी गटार", "खुली नाली", "open drain"],
            "drain_choke": ["तुंबले", "जाम", "चोक", "blockage", "overflow", "clog"],
            "waterlogging": ["water accumulation", "waterlogging", "पाणी साचले", "जलभराव", "पानी भर"]
        }
    },
    "electricity_outage": {
        "category_id": "C009",
        "category": "Street Lighting and Electricity",
        "problem_type": "Electricity Failure",
        "keywords": [
            "वीज पुरवठा खंडित", "लाईट गेली", "बिजली गुल", "बिजली नहीं है", "विद्युत बिघाड",
            "power outage", "electricity failure", "no power", "blackout", "load shedding",
            "वीज", "बिजली", "विद्युत"
        ],
        "subtypes": {
            "outage": ["power cut", "power outage", "लाईट गेली", "बिजली गुल"],
            "transformer": ["ट्रान्सफॉर्मर", "ट्रांसफॉर्मर", "transformer blown"]
        }
    },
    "streetlight_defect": {
        "category_id": "C009",
        "category": "Street Lighting and Electricity",
        "problem_type": "Streetlight Defect",
        "keywords": [
            "रस्त्यावरील दिवा", "स्ट्रीट लाईट", "स्ट्रीट लाइट", "अंधार", "स्ट्रीट लाइट बंद", "बिजली का खंभा",
            "streetlight not working", "street light out", "dark street", "broken lamp post",
            "streetlight", "streetlights", "street light", "street lights", "pitch dark", "dark",
            "पथदिवे", "पथदिवा", "लाइटें बंद", "दिवा बंद"
        ],
        "subtypes": {
            "light_out": ["दिवा बंद", "लाइट बंद", "light out", "not glowing", "dark", "अंधार"],
            "pole_damaged": ["पोल तुटला", "खंभा टूटा", "pole damaged", "hanging wire"]
        }
    },
    "animal_menace": {
        "category_id": "C024",
        "category": "Animal Husbandry",
        "problem_type": "Stray Animal Menace",
        "keywords": [
            "stray dog", "dog menace", "stray dogs", "stray animal", "dog bite", "dogs", "dog",
            "कुत्रा", "कुत्रे", "कुत्र्यांचा", "कुत्ता", "कुत्तों का आतंक", "आवारा कुत्ते", "आवारा कुत्तों", "कुत्तों", "भटक्या कुत्र्यांचा"
        ],
        "subtypes": {
            "stray_dogs": ["dog", "कुत्रा", "कुत्ता"]
        }
    },
    "bribery_corruption": {
        "category_id": "C026",
        "category": "Public Safety",
        "problem_type": "Bribery & Corruption Concern",
        "keywords": [
            "bribe", "bribery", "bribary", "corruption", "coruption", "kickback",
            "illegal gratification", "demanding bribe", "asking for bribe",
            "rishwat", "rishvat", "riswat", "rishwatkhor", "rishwatkhori",
            "laach", "lach", "laachkhor", "laachkhori", "lachkhori",
            "लाच", "लाचखोरी", "भ्रष्टाचार", "रिश्वत", "रिश्वतखोरी", "घूस"
        ],
        "subtypes": {
            "bribe_demand": ["bribe", "bribery", "rishwat", "rishvat", "laach", "लाच", "रिश्वत", "घूस", "corruption", "भ्रष्टाचार"]
        }
    },
    "administrative_issue": {
        "category_id": "C029",
        "category": "District Coordination",
        "problem_type": "Administrative Grievance",
        "keywords": [
            "officer absent", "broken benches", "table", "bureaucracy",
            "कार्यालय", "अधिकारी", "टेबल", "खुर्च्या", "benches"
        ],
        "subtypes": {
            "infrastructure": ["benches", "table", "खुर्ची", "बेंच"]
        }
    },
    "child_safety_sensitive": {
        "category_id": "C018",
        "category": "Women and Child Welfare",
        "problem_type": "Child Safety Concern",
        "keywords": [
            "child harassment", "child safety", "child abuse", "threat to child",
            "बाळ", "लहान मुल", "मुले", "शाळकरी मुले", "छेडछाड", "छेड़छाड़", "बाल शोषण",
            "शाळेजवळ गैरवर्तन", "सुरक्षा धोका", "harassment"
        ],
        "subtypes": {
            "harassment": ["harassment", "छेडछाड", "छेड़छाड़", "troubling students"],
            "safety_hazard": ["सुरक्षा", "protection", "school hazard"]
        }
    },
    "general_civic": {
        "category_id": "C029",
        "category": "District Coordination",
        "problem_type": "General Civic Issue",
        "keywords": [],
        "subtypes": {}
    }
}

# ── Incident Attributes (Consequences vs Causes) ──────────────────────────────
ATTRIBUTE_KEYWORDS = {
    "two_wheeler_slipping": ["slipping", "slip", "स्लिप", "घसरून", "फिसल", "गाड्या घसरतात", "बाइक गिर", "स्कूटर"],
    "accident_hazard": ["accident", "अपघात", "दुर्घटना", "हादसा", "धोकादायक", "खतरनाक", "hazard"],
    "waterlogging": ["waterlogging", "water accumulation", "पानी भर", "पाणी साचले", "जलभराव"],
    "vehicle_damage": ["vehicle damage", "वाहन नुकसान", "गाड़ी खराब", "टायर", "tyre puncture", "wheel"],
    "traffic_congestion": ["traffic jam", "वाहतूक कोंडी", "ट्रैफिक जाम", "जाम"],
    "foul_odor": ["bad smell", "stink", "दुर्गंधी", "बदबू", "सड़ांध", "foul smell", "foul odor"],
    "sparking_hazard": ["sparking", "sparks", "ठिणग्या", "चिंगारी", "current"],
    "school_zone": ["school zone", "near school", "शाळेजवळ", "स्कूल के पास"]
}


class StructuredIncident(BaseModel):
    category_id: str = "C001"
    category: str = "Roads and Infrastructure"
    problem_type: str = "General Grievance"
    problem_subtype: Optional[str] = None
    district: str = "Nanded"
    taluka: Optional[str] = None
    locality: Optional[str] = None
    landmark: Optional[str] = None
    street_road: Optional[str] = None
    incident_attributes: List[str] = Field(default_factory=list)
    severity: str = "MEDIUM"
    language: str = "en"
    raw_text: str = ""
    normalized_text: str = ""


_MR_DEVANAGARI_STRONG = {
    "आहे", "आहेत", "नाही", "नाहीत", "झाला", "झाली", "झाले", "पडला", "पडली", "पडले",
    "फुटली", "फुटला", "फुटले", "तुटली", "तुटला", "तुटले", "येत", "येतोय", "येतेय", "होत",
    "होतोय", "आमच्या", "माझ्या", "तुमच्या", "त्यांनी", "येथील", "येथे", "जवळ", "समोर", "मध्ये",
    "रस्त्यावर", "रस्ता", "खड्डा", "खड्डे", "दवाखाना", "रुग्णालय", "शाळा", "लाच", "मागितली",
    "तक्रार", "लवकर", "करा", "करावी", "करावे", "तात्काळ", "घसरून", "पथदिवे", "दिवा", "वीज",
    "कचरा", "दुर्गंधी", "गटार", "साचला", "साचले", "पाणी", "पाण्याची", "गळती",
}
_HI_DEVANAGARI_STRONG = {
    "है", "हैं", "था", "थी", "थे", "हुआ", "हुई", "हुए", "नहीं", "गया", "गई", "गए",
    "रहा", "रही", "रहे", "में", "पर", "से", "को", "का", "की", "के", "लिए", "वाला",
    "वाली", "वाले", "हमारा", "हमारे", "हमारी", "मेरा", "मेरे", "मेरी", "यहाँ", "वहाँ",
    "पास", "सामने", "सड़क", "गड्ढा", "गड्ढे", "बिजली", "खंभा", "अस्पताल", "स्कूल", "कूड़ा",
    "रिश्वत", "मांगी", "शिकायत", "तुरंत", "करें", "कीजिए", "करो", "चाहिए", "होता", "होती",
    "बड़ा", "बड़ी", "बहुत", "गिर", "खराब", "पानी", "टूटा", "टूटी", "फूटी", "नाली",
}

_MR_ROMAN_STRONG = {
    "aahe", "ahe", "aahet", "ahet", "naahi", "nahiye", "zala", "zhala", "zali", "zhali",
    "zale", "zhale", "padla", "padli", "padle", "futla", "futli", "futle", "tutla", "tutli",
    "tutle", "yetoy", "yetey", "yete", "hotoy", "hotey", "hote", "karava", "karave", "karavi",
    "kara", "kela", "keli", "kele", "dila", "dili", "magitli", "magitla", "sanga", "bagha",
    "lava", "amchya", "aamchya", "majhya", "tumchya", "tyanni", "tyancha", "yethil", "yethe",
    "ithe", "tithe", "javal", "jawal", "samor", "pashi", "madhe", "madhye", "pasun", "mhanun",
    "khup", "khoop", "motha", "mothi", "mothe", "khadda", "khadde", "rasta", "rastyavar",
    "rastyawar", "gallit", "durgandhi", "gatar", "pathdive", "pathdiva", "diwa", "veej",
    "laach", "lach", "davakhana", "dawakhan", "takrar", "krupaya", "tatkal", "lavkar",
    "apghat", "banda", "basla", "basli", "sachla", "sachli", "ghasrun", "vaahatuk", "vahatuk",
}
_HI_ROMAN_STRONG = {
    "hai", "hain", "tha", "thi", "hua", "hui", "nahin", "nhi", "gaya",
    "gayi", "gaye", "raha", "rahi", "rahe", "karo", "kijiye", "kariye", "karna", "karvao",
    "karwayein", "karwai", "pada", "padi", "tuta", "tuti", "toota", "tooti", "phuta", "phuti",
    "bahta", "behta", "beh", "gir", "gira", "aata", "aati", "aaya", "chahiye", "lagta",
    "maangi", "manga", "mang", "batao", "dekho", "mein", "humare", "hamare", "humara",
    "hamara", "mera", "mere", "meri", "unke", "unka", "yahan", "wahan", "paas", "saamne",
    "samne", "peeche", "upar", "neeche", "liye", "wala", "wali", "wale", "bahut", "zyada",
    "bada", "badi", "bade", "sadak", "gaddha", "gaddhe", "bijli", "khamba", "khambe",
    "naali", "nali", "mohalle", "mohalla", "gandagi", "badbu", "aspatal", "dawakhana",
    "rishwat", "shikayat", "turant", "kripaya", "kripya", "jaldi", "abhi", "kyun", "kya",
    "theek", "thik", "kharab", "bandh",
}
_SHARED_INDIC_ROMAN = {"nahi", "paani", "pani", "kachra", "gali", "paisa", "paise"}
_HI_ROMAN_LIGHT = {"ka", "ki", "ke", "ko", "se", "pe", "par", "me"}
_MR_ROMAN_LIGHT = {"var", "war", "la", "chya", "kade"}


def detect_language(text: str) -> str:
    """Accurately detects Marathi (mr), Hindi (hi), or English (en) across Devanagari, Romanized, and code-mixed text."""
    if not text:
        return "en"

    has_devanagari = any("\u0900" <= c <= "\u097F" for c in text)
    if has_devanagari:
        mr_score = 0.0
        hi_score = 0.0
        if "ळ" in text:
            mr_score += 3.0
        dev_tokens = re.findall(r"[\u0900-\u097F]+", text)
        for tok in dev_tokens:
            if tok in _MR_DEVANAGARI_STRONG:
                mr_score += 2.0
            if tok in _HI_DEVANAGARI_STRONG:
                hi_score += 2.0
            if tok.endswith(("वर", "मध्ये", "च्या", "ला", "तून", "कडे", "पासून")) and len(tok) > 3:
                mr_score += 1.0
        if hi_score == 0 and mr_score == 0:
            for w in _MR_DEVANAGARI_STRONG:
                if w in text:
                    mr_score += 1.0
            for w in _HI_DEVANAGARI_STRONG:
                if w in text:
                    hi_score += 1.0
        return "hi" if hi_score > mr_score else "mr"

    # Romanized / code-mixed (Latin script)
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return "en"

    mr_strong = 0.0
    hi_strong = 0.0
    mr_light = 0.0
    hi_light = 0.0
    shared = 0

    for tok in tokens:
        if tok in _MR_ROMAN_STRONG:
            mr_strong += 2.0
        if tok in _HI_ROMAN_STRONG:
            hi_strong += 2.0
        if tok in _SHARED_INDIC_ROMAN:
            shared += 1
        if tok in _MR_ROMAN_LIGHT:
            mr_light += 1.0
        if tok in _HI_ROMAN_LIGHT:
            hi_light += 1.0
        # Attached Marathi romanized postpositions (e.g., rastyavar, schoolmadhe, hospitaljaval)
        if len(tok) > 5 and tok.endswith(("var", "war", "madhe", "madhye", "javal", "chya")):
            mr_strong += 1.5

    # Only include light postpositions when corroborated by another Indic/postposition signal
    mr_total = mr_strong + shared + (mr_light if (mr_strong > 0 or shared > 0 or mr_light >= 2) else 0.0)
    hi_total = hi_strong + shared + (hi_light if (hi_strong > 0 or shared > 0 or hi_light >= 2) else 0.0)

    if max(mr_total, hi_total) < 2.0:
        return "en"
    if mr_total == hi_total:
        # Tie-breaker on light postpositions or strong markers
        if mr_strong + mr_light > hi_strong + hi_light:
            return "mr"
        if hi_strong + hi_light > mr_strong + mr_light:
            return "hi"
        return "mr"
    return "mr" if mr_total > hi_total else "hi"


def extract_structured_incident(
    raw_text: str,
    language_hint: Optional[str] = None,
    normalized_hint: Optional[str] = None,
    category_hint: Optional[str] = None
) -> StructuredIncident:
    """
    Parses a raw citizen complaint in Marathi, Hindi, or English into a
    structured incident representation with canonical entities.
    """
    text = (raw_text or "").strip()
    lowered = text.lower()
    lang = language_hint or detect_language(text)

    # 1. Detect Taluka (strictly no silent "Nanded" default when omitted)
    detected_taluka: Optional[str] = None
    for taluka_key, canonical_taluka in TALUKA_MAPPINGS.items():
        if any("\u0900" <= ch <= "\u097F" for ch in taluka_key):
            if taluka_key in lowered:
                detected_taluka = canonical_taluka
                break
        else:
            if re.search(rf"\b{re.escape(taluka_key)}\b", lowered):
                detected_taluka = canonical_taluka
                break

    # 2. Detect Locality
    detected_locality = None
    for loc_key, canonical_loc in LOCALITY_MAPPINGS.items():
        if loc_key in lowered:
            detected_locality = canonical_loc
            break

    # 3. Detect Street / Road FIRST (e.g. Station Road, Main Road)
    detected_road = None
    for canonical_road, road_variants in ROAD_PATTERNS.items():
        if any(v in lowered for v in road_variants):
            detected_road = canonical_road
            break

    # Mask out detected road in temporary text for landmark detection so "station road" doesn't trigger "railway_station"
    landmark_search_text = lowered
    if detected_road == "Station Road":
        landmark_search_text = re.sub(r'station\s+road|स्टेशन\s+रोड(?:वर|पर)?', ' ', landmark_search_text)

    # 4. Detect Landmark (Crucial for anti-false-merge)
    detected_landmark = None
    # Check most specific landmarks first
    for canonical_lm in ["hospital", "police_station", "bus_stand", "school", "bridge", "market", "railway_station"]:
        variants = LANDMARK_SYNONYMS[canonical_lm]
        if any(var in landmark_search_text for var in variants):
            detected_landmark = canonical_lm
            break

    # 5. Detect Problem Type and Subtype
    best_prob_key = None
    best_match_count = 0

    for prob_key, prob_info in PROBLEM_DEFINITIONS.items():
        count = sum(1 for kw in prob_info["keywords"] if kw in lowered)
        if count > best_match_count:
            best_match_count = count
            best_prob_key = prob_key

    # Sensitive bribery/corruption signals always take precedence over generic administrative_issue
    from agents.sensitivity_guard import has_bribery_signal
    if has_bribery_signal(text):
        best_prob_key = "bribery_corruption"
        best_match_count = max(1, best_match_count)

    # Fallback to category hint if keyword match is ambiguous
    if not best_prob_key or best_match_count == 0:
        if category_hint:
            hint_str = str(category_hint).lower()
            if "water" in hint_str or category_hint in ("C003", "C004", "C005"):
                best_prob_key = "water_leakage"
            elif "drain" in hint_str or "sewer" in hint_str or category_hint == "C008":
                best_prob_key = "drainage_overflow"
            elif "sanitat" in hint_str or "waste" in hint_str or "garbage" in hint_str or category_hint in ("C006", "C007"):
                best_prob_key = "sanitation_waste"
            elif "light" in hint_str or "electr" in hint_str or category_hint in ("C009", "C010"):
                best_prob_key = "streetlight_defect"
            elif "child" in hint_str or "women" in hint_str or category_hint in ("C017", "C018"):
                best_prob_key = "child_safety_sensitive"
            elif "animal" in hint_str or "dog" in hint_str or category_hint == "C024":
                best_prob_key = "animal_menace"
            elif "corrupt" in hint_str or "bribe" in hint_str or category_hint == "C026":
                best_prob_key = "bribery_corruption"
            elif "admin" in hint_str or category_hint in ("C013", "C028", "C029"):
                best_prob_key = "administrative_issue"
            elif "road" in hint_str or category_hint in ("C001", "C002"):
                best_prob_key = "road_damage"
            else:
                best_prob_key = "general_civic"
        else:
            best_prob_key = "general_civic"

    prob_def = PROBLEM_DEFINITIONS[best_prob_key]
    category_id = prob_def["category_id"]
    category_name = prob_def["category"]
    problem_type = prob_def["problem_type"]

    # Detect Subtype
    problem_subtype = None
    for sub_name, sub_kws in prob_def.get("subtypes", {}).items():
        if any(kw in lowered for kw in sub_kws):
            problem_subtype = sub_name
            break

    # 6. Extract Incident Attributes (Consequences & Identifiers)
    attributes: List[str] = []
    for attr_name, attr_kws in ATTRIBUTE_KEYWORDS.items():
        if any(kw in lowered for kw in attr_kws):
            attributes.append(attr_name)

    # 7. Severity Determination
    is_critical = any(w in lowered for w in ["harassment", "child", "threat", "danger", "death", "अपघात", "धोकादायक", "जीव"])
    is_urgent = any(w in lowered for w in ["urgent", "तातडीने", "त्वरित", "तुरंत", "emergency", "slipping"])
    severity = "CRITICAL" if is_critical else ("HIGH" if is_urgent else "MEDIUM")

    # 8. Normalized English Incident Description
    loc_part = []
    if detected_landmark:
        loc_part.append(f"near {detected_landmark.replace('_', ' ').title()}")
    if detected_road:
        loc_part.append(f"on {detected_road}")
    if detected_locality:
        loc_part.append(f"in {detected_locality}")
    if detected_taluka:
        loc_part.append(f"{detected_taluka} Taluka")
    loc_str = " ".join(loc_part) if loc_part else "location unspecified"

    attrs_str = ", ".join(attributes).replace("_", " ") if attributes else "incident reported"
    normalized_desc = f"{category_name}: {problem_type} ({problem_subtype or 'reported issue'}) located {loc_str}. Attributes: {attrs_str}."

    if normalized_hint and len(normalized_hint) > len(normalized_desc):
        normalized_desc = normalized_hint

    return StructuredIncident(
        category_id=category_id,
        category=category_name,
        problem_type=problem_type,
        problem_subtype=problem_subtype,
        district=detected_taluka if detected_taluka in ["Nashik", "Pune", "Mumbai", "Thane", "Nagpur", "Chhatrapati Sambhajinagar", "Latur", "Parbhani", "Hingoli", "Jalna", "Beed", "Solapur", "Kolhapur", "Amravati", "Satara", "Sangli", "Ahilyanagar"] else "Nanded",
        taluka=detected_taluka,
        locality=detected_locality,
        landmark=detected_landmark,
        street_road=detected_road,
        incident_attributes=attributes,
        severity=severity,
        language=lang,
        raw_text=text,
        normalized_text=normalized_desc
    )
