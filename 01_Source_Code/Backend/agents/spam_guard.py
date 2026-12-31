"""
Layered, Deterministic Spam and Abuse Detection Guard (Phase 3).

Runs BEFORE any Gemini LLM call so spam never wastes API quota and is never deleted.
Order of checks:
  0. Sensitivity Safety Net FIRST: Harassment, threats, bribery, or child safety
     are NEVER marked spam, even if short, all-caps, or exclamation-heavy.
  1. Empty, whitespace-only, or fewer than 3 meaningful words.
  2. Promotional / scam patterns (prize, crypto, loan, click, unknown-domain URLs,
     repeated phone numbers) across English, Marathi, Hindi, and romanized text.
  3. Gibberish: repeated single character, keyboard mash, very low dictionary ratio.
  4. Non-civic content: no civic or campus entity (place, service, problem, department).
  5. Per-user flood limit (configurable max/hour) & identical-text resubmission.
  6. Abusive language aimed at officers (FLAG ONLY — never blocks the complaint).
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from agents.sensitivity_guard import assess_sensitivity, has_bribery_signal

# ── Safe / Civic URL Allowlist (photo evidence, maps, gov portals) ────────────
SAFE_URL_DOMAINS: Set[str] = {
    "drive.google.com",
    "docs.google.com",
    "photos.google.com",
    "photos.app.goo.gl",
    "maps.google.com",
    "maps.app.goo.gl",
    "goo.gl",
    "imgur.com",
    "i.imgur.com",
    "ibb.co",
    "i.ibb.co",
    "postimg.cc",
    "i.postimg.cc",
    "dropbox.com",
    "www.dropbox.com",
    "onedrive.live.com",
    "1drv.ms",
    "cloudinary.com",
    "res.cloudinary.com",
    "nanded.gov.in",
    "maharashtra.gov.in",
    "india.gov.in",
    "localhost",
    "127.0.0.1",
}

SAFE_MEDIA_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf", ".mp4", ".webm")

URL_PATTERN = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
SHORT_DOMAIN_PATTERN = re.compile(
    r"\b[a-z0-9-]+\.(?:xyz|top|tk|click|win|shop|loan|club|bid|buzz|vip|bit\.ly|tinyurl\.com)\b",
    re.IGNORECASE,
)
SHORTENER_PATTERN = re.compile(r"\b(?:bit\.ly|tinyurl\.com|t\.co|rb\.gy|shorturl\.at|is\.gd)/\S+", re.IGNORECASE)

PHONE_LATIN_PATTERN = re.compile(r"(?<!\d)(?:\+91[-\s]?)?([6-9]\d{9})(?!\d)")
PHONE_DEV_PATTERN = re.compile(r"(?<![०-९])([६-९][०-९]{9})(?![०-९])")

# ── Layer 2: Promotional / Scam Patterns (EN, MR, HI, Romanized) ──────────────
PROMO_SCAM_PATTERNS = [
    # English
    re.compile(r"\b(lottery|jackpot|you\s+won|won\s+a?\s*prize|claim\s+your\s+prize|claim\s+now|free\s+gift|gift\s+voucher)\b", re.I),
    re.compile(r"\b(crypto(?:currency)?|bitcoin|btc|usdt|ethereum|forex|trading\s+signal|binary\s+option|airdrop|nft\s+mint)\b", re.I),
    re.compile(r"\b(guaranteed\s+return|double\s+your\s+money|100%\s+profit|passive\s+income|earn\s+(?:rs|₹|\$)?\s*\d+\s*(?:daily|per\s+day))\b", re.I),
    re.compile(r"\b(instant\s+loan|personal\s+loan|approved\s+loan|zero\s+interest\s+loan|credit\s+card\s+offer|loan\s+approval)\b", re.I),
    re.compile(r"\b(click\s+here|click\s+this\s+link|click\s+below|visit\s+now|buy\s+now|order\s+now|limited\s+time\s+offer|promo\s+code|discount\s+code|\d+%\s+off)\b", re.I),
    re.compile(r"\b(work\s+from\s+home|part\s+time\s+job\s+offer|telegram\s+channel|join\s+(?:our\s+)?whatsapp\s+group|subscribe\s+to\s+my)\b", re.I),
    re.compile(r"\b(online\s+casino|rummy\s+bonus|betting\s+app|fantasy\s+cash|seo\s+services?|buy\s+followers|viagra|weight\s+loss\s+pill)\b", re.I),
    # Romanized MR / HI
    re.compile(r"\b(paisa\s+double|paise\s+duppat|ghar\s+baslya\s+kamva|ghar\s+baithe\s+kamao|free\s+recharge|muft\s+recharge)\b", re.I),
    re.compile(r"\b(turant\s+loan|sasta\s+loan|inaam\s+jeeto|baksis\s+jinkle|lottery\s+lagli|lottery\s+lagi|link\s+par\s+click|link\s+var\s+click)\b", re.I),
    re.compile(r"\b(offer\s+chalu|kamao\s+roz|roz\s+kamva|kharido\s+abhi|sasta\s+maal|dhamaka\s+offer)\b", re.I),
    # Devanagari Marathi / Hindi
    re.compile(r"(लॉटरी|बक्षीस\s*जिंकले|इनाम\s*जीता|मोफत\s*गिफ्ट|फ्री\s*रिचार्ज|मोफत\s*रिचार्ज)"),
    re.compile(r"(त्वरित\s*कर्ज|झटपट\s*कर्ज|पर्सनल\s*लोन|मुफ्त\s*लोन|क्रेडिट\s*कार्ड\s*ऑफर)"),
    re.compile(r"(क्रिप्टो|बिटकॉइन|पैसे\s*दुप्पट|पैसा\s*डबल|घर\s*बसल्या\s*कमवा|घर\s*बैठे\s*कमाएं)"),
    re.compile(r"(लिंकवर\s*क्लिक|लिंक\s*पर\s*क्लिक|क्लिक\s*करा|अभी\s*खरीदें|आताच\s*खरेदी|सट्टा|जुगार|कॅसिनो)"),
]

# ── Layer 3: Gibberish & Dictionary Helpers ───────────────────────────────────
KEYBOARD_MASH_RE = re.compile(
    r"(asdf|sdfg|dfgh|fghj|ghjk|hjkl|qwer|wert|erty|rtyu|tyui|yuio|uiop|zxcv|xcvb|cvbn|vbnm|qazw|wsxe|edcr)",
    re.IGNORECASE,
)
REPEATED_CHAR_RE = re.compile(r"([A-Za-z\u0900-\u097F])\1{5,}")
FIVE_CONSONANTS_RE = re.compile(r"[bcdfghjklmnpqrstvwxyz]{5,}", re.IGNORECASE)

# Common English + Romanized MR/HI + District vocabulary for dictionary-ratio check
_COMMON_VOCAB: Set[str] = {
    # Pronouns, prepositions, verbs, connectors (EN)
    "the", "and", "for", "are", "but", "not", "you", "all", "can", "had", "her", "was", "one", "our", "out",
    "day", "get", "has", "him", "his", "how", "man", "new", "now", "old", "see", "two", "way", "who", "boy",
    "did", "its", "let", "put", "say", "she", "too", "use", "from", "have", "here", "into", "just", "like",
    "long", "make", "many", "more", "most", "much", "must", "name", "near", "need", "next", "only", "over",
    "part", "some", "such", "take", "than", "that", "them", "then", "there", "these", "they", "this", "time",
    "very", "want", "well", "were", "what", "when", "where", "which", "while", "will", "with", "work", "year",
    "your", "about", "after", "again", "against", "also", "another", "area", "around", "away", "back", "bad",
    "because", "been", "before", "being", "below", "between", "big", "broken", "by", "call", "came", "come",
    "could", "dark", "days", "deep", "dirty", "does", "done", "down", "during", "each", "eight", "even", "every",
    "facing", "fall", "falling", "fast", "few", "filled", "fix", "fixed", "five", "for", "four", "full",
    "getting", "give", "going", "good", "got", "great", "happened", "hard", "having", "help", "high", "home",
    "hour", "hours", "house", "huge", "immediately", "in", "is", "issue", "issues", "it", "keep", "kids",
    "large", "last", "late", "left", "less", "life", "line", "lines", "little", "live", "local", "long",
    "look", "lot", "low", "made", "main", "major", "making", "many", "may", "mean", "men", "might", "minutes",
    "missing", "month", "months", "morning", "most", "move", "my", "night", "nine", "no", "none", "not",
    "nothing", "number", "off", "often", "old", "on", "once", "open", "or", "order", "other", "outside",
    "own", "past", "people", "per", "person", "place", "please", "pls", "plz", "poor", "possible", "problem",
    "problems", "public", "quite", "rain", "really", "report", "reported", "request", "requested", "right",
    "risk", "running", "said", "same", "saw", "say", "says", "second", "see", "seem", "seems", "seen",
    "send", "sent", "serious", "seven", "several", "severe", "shall", "short", "should", "show", "side",
    "since", "six", "small", "so", "someone", "something", "soon", "still", "stop", "stopped", "street",
    "strong", "stuck", "suddenly", "suffering", "take", "taking", "tell", "ten", "terrible", "than", "thank",
    "thanks", "their", "them", "then", "there", "these", "they", "thing", "things", "think", "third",
    "this", "those", "though", "three", "through", "today", "together", "told", "tomorrow", "too", "took",
    "total", "totally", "towards", "tried", "trying", "turn", "turned", "two", "unable", "under", "until",
    "up", "upon", "urgent", "urgently", "us", "use", "used", "using", "usually", "very", "wait", "waiting",
    "walk", "walking", "want", "wanted", "was", "way", "we", "week", "weeks", "well", "went", "were",
    "what", "when", "where", "whether", "which", "while", "who", "whole", "whose", "why", "wide", "will",
    "without", "won", "word", "work", "working", "works", "worse", "worst", "would", "wrong", "year",
    "years", "yesterday", "yet", "you", "your", "zero", "ate", "cow", "rocket", "photo", "image", "pic",
    "link", "sir", "madam", "kindly", "asap", "check", "solve", "resolve", "action", "complaint", "grievance",
    # Civic / Campus / Places / Services (EN)
    "road", "roads", "pothole", "potholes", "crater", "bridge", "footpath", "highway", "lane", "chowk",
    "water", "pipe", "pipeline", "leak", "leaking", "leakage", "burst", "rupture", "supply", "tap", "tank",
    "borewell", "handpump", "drain", "drainage", "sewer", "sewage", "gutter", "overflow", "overflowing",
    "choked", "blocked", "flood", "flooding", "waterlogging", "garbage", "waste", "trash", "dump", "dumping",
    "sanitation", "cleaning", "sweep", "sweeping", "dustbin", "smell", "stench", "mosquito", "mosquitoes",
    "light", "lights", "streetlight", "streetlights", "lamp", "bulb", "pole", "wire", "wires", "cable",
    "electricity", "power", "outage", "blackout", "transformer", "spark", "sparking", "shock", "voltage",
    "hospital", "clinic", "dispensary", "doctor", "medicine", "ambulance", "health", "patient", "patients",
    "school", "college", "university", "campus", "hostel", "classroom", "library", "lab", "canteen", "bus",
    "station", "railway", "depot", "stand", "auto", "traffic", "signal", "parking", "market", "bazaar",
    "mandi", "shop", "shops", "ward", "sector", "colony", "nagar", "village", "gaon", "gram", "panchayat",
    "taluka", "district", "tehsil", "collector", "municipal", "municipality", "corporation", "office",
    "officer", "officers", "staff", "clerk", "engineer", "police", "constable", "inspector", "guard",
    "certificate", "ration", "pension", "aadhaar", "tax", "bill", "meter", "connection", "encroachment",
    "stray", "dog", "dogs", "cattle", "animal", "tree", "fallen", "park", "garden", "playground", "toilet",
    "toilets", "washroom", "unsafe", "accident", "accidents", "injury", "injured", "fire", "danger",
    "dangerous", "hazard", "hazardous", "threat", "bribe", "bribery", "corrupt", "corruption", "harassment",
    "abuse", "child", "children", "women", "girl", "girls", "safety", "protection", "theft", "noise",
    "nanded", "mukhed", "degloor", "biloli", "kandhar", "bhokar", "loha", "hadgaon", "kinwat", "mudkhed",
    "ardhapur", "dharmabad", "himayatnagar", "naigaon", "umri", "mahur", "vishnupuri", "vazirabad",
    "bahadarpura", "shivaji", "taroda", "cidco", "gandhi", "phule", "ambedkar", "maharashtra",
    # Romanized Marathi & Hindi common + civic words
    "ahe", "aahe", "aahet", "ahet", "hai", "hain", "ho", "hota", "hoti", "hote", "hot", "nahi", "naahi",
    "nako", "nhi", "kya", "kyu", "kyun", "kab", "kahan", "kaha", "kaise", "kaun", "mera", "meri", "mere",
    "hamara", "hamare", "aapka", "apne", "amchya", "aamchya", "majhya", "mazya", "tumchya", "tyanchya",
    "madhe", "madhye", "mधे", "mein", "me", "par", "pe", "var", "war", "samor", "saamne", "samne", "javal",
    "zaval", "paas", "pas", "baher", "andar", "aaj", "kal", "parva", "din", "divas", "diwas", "raat",
    "ratri", "sakali", "subah", "shaam", "mahine", "hafte", "saal", "varsha", "khup", "khoop", "bahut",
    "zyada", "jyada", "kam", "thoda", "pura", "poora", "sarva", "sab", "sabhi", "kuch", "kaahi", "kahi",
    "kara", "karo", "karave", "karavi", "kijiye", "dya", "de", "do", "gya", "gaya", "gayi", "gaye",
    "zala", "zhala", "zali", "zhali", "zale", "padla", "padli", "padle", "tutla", "tutli", "tuta", "tuti",
    "phoot", "futt", "phutli", "band", "bandh", "chalu", "kharab", "kharaab", "ganda", "gandi", "ghaan",
    "ghan", "dub", "saachle", "sachle", "bhar", "bhara", "bah", "behta", "vahta", "aat", "yet", "yete",
    "aata", "aa", "raha", "rahi", "rahe", "rasta", "raste", "rastyavar", "sadak", "marg", "khadda",
    "khadde", "khaddya", "gaddha", "gaddhe", "paani", "pani", "jal", "nal", "nala", "naala", "gatar",
    "gutter", "naali", "sandpani", "kachra", "kachara", "kuda", "safai", "swachh", "durgandhi", "badbu",
    "bijli", "bijali", "veej", "vij", "light", "lite", "diva", "dive", "pathdive", "khamba", "taar",
    "tar", "karenge", "karta", "karti", "karte", "mang", "maagat", "magat", "magitli", "deun", "dila",
    "dili", "bol", "bola", "bolto", "dhamki", "rishwat", "rishvat", "laach", "lach", "ghoos", "ghus",
    "adhikari", "karmachari", "saheb", "sahab", "babu", "babu", "clerk", "mantri", "nagar", "sevak",
    "dava", "davakhana", "dawakhana", "aspatal", "rugna", "rugnalaya", "shala", "shale", "vidyalaya",
    "madad", "madat", "kripaya", "krupaya", "tatkal", "tatkaal", "tatdine", "turant", "abhi", "ata",
    "aata", "lavkar", "laukarch", "jaldi", "samasya", "takrar", "shikayat", "arji", "arj", "pramanpatra",
    "dakhla", "gaon", "gav", "shahar", "kheda", "vasti", "mohalla", "galli", "chauk", "chowk", "naka",
    "bajar", "bazar", "mandir", "masjid", "talav", "kua", "kui", "kundi", "tanki", "pul", "pool",
    "gaadi", "gadi", "bike", "duchaki", "ghasarli", "phisal", "gira", "gir", "apghat", "durghatna",
    "hadse", "hadsa", "khatra", "dhoka", "suraksha", "bachav", "mul", "mule", "muli", "bacche", "bacha",
    "mahila", "bai", "stri", "aurat", "ghar", "makaan", "dukan", "dukandar", "khet", "sheti", "kisan",
    "shetkari", "kutte", "kutta", "janwar", "gay", "bail", "bhais", "macchar", "machhar", "keede",
    # Common non-civic words (so non-civic messages fail Layer 4 instead of Layer 3)
    "pizza", "burger", "coffee", "tea", "dinner", "lunch", "breakfast", "food", "recipe", "cooking",
    "movie", "film", "song", "music", "video", "channel", "youtube", "instagram", "facebook", "game",
    "gaming", "cricket", "football", "match", "score", "player", "team", "hello", "friends", "happy",
    "birthday", "wedding", "party", "holiday", "vacation", "travel", "hotel", "flight", "ticket",
    "shopping", "shirt", "shoes", "phone", "laptop", "mobile", "camera", "watch", "price", "sell",
    "buy", "buying", "selling", "joke", "funny", "meme", "weather", "rainy", "sunny", "exam", "study",
    "test", "testing", "sample", "random", "nothing", "bored", "tired", "sleep", "dream", "love",
    "khabar", "khel", "khana", "chai", "paise", "paisa", "dost", "bhai", "yaar", "namaste", "namaskar",
}

# ── Layer 4: Civic / Campus Entity Vocabulary ─────────────────────────────────
_CIVIC_LATIN_WORDS: Set[str] = {
    # Infrastructure & Utilities
    "road", "roads", "pothole", "potholes", "crater", "bridge", "flyover", "culvert", "footpath", "pavement",
    "tar", "asphalt", "speedbreaker", "bump", "highway", "street", "streets", "lane", "galli", "roadway",
    "rasta", "raste", "rastyavar", "sadak", "sadakpar", "marg", "khadda", "khadde", "khaddya", "gaddha", "gaddhe",
    "water", "pipeline", "pipe", "pipes", "leak", "leaking", "leakage", "burst", "rupture", "ruptured",
    "tap", "taps", "borewell", "handpump", "tank", "tanker", "tanki", "supply", "shortage", "pressure",
    "contaminated", "muddy", "paani", "pani", "jal", "nal", "sandpani",
    "drain", "drains", "drainage", "sewer", "sewage", "gutter", "gatar", "naali", "nala", "naala",
    "manhole", "flood", "flooding", "waterlogging", "overflow", "overflowing", "choked", "blocked", "clogged",
    "garbage", "waste", "trash", "rubbish", "litter", "dump", "dumping", "sanitation", "hygiene", "cleaning",
    "sweep", "sweeping", "sweeper", "dustbin", "bin", "kachra", "kachara", "kuda", "safai", "swachh",
    "durgandhi", "badbu", "smell", "stench", "mosquito", "mosquitoes", "dengue", "malaria",
    "light", "lights", "streetlight", "streetlights", "lamp", "bulb", "pole", "poles", "electricity",
    "power", "outage", "blackout", "wire", "wires", "cable", "transformer", "spark", "sparking", "shock",
    "voltage", "current", "meter", "bijli", "bijali", "veej", "vij", "pathdive", "dive", "khamba", "taar",
    # Public Health, Education, Campus, Civic Services & Safety
    "hospital", "clinic", "dispensary", "phc", "doctor", "doctors", "nurse", "medicine", "medicines",
    "ambulance", "health", "patient", "davakhana", "dawakhana", "aspatal", "rugnalaya",
    "school", "schools", "college", "university", "campus", "hostel", "classroom", "library", "laboratory",
    "lab", "canteen", "mess", "midday", "teacher", "teachers", "principal", "student", "students",
    "scholarship", "exam", "admission", "shala", "shale", "vidyalaya", "shikshan",
    "bus", "buses", "depot", "stand", "station", "railway", "train", "auto", "traffic", "signal",
    "parking", "transport", "bridge", "accident", "accidents", "apghat", "durghatna", "skid", "skidding",
    "ration", "pds", "certificate", "birth", "death", "income", "caste", "domicile", "pension", "scheme",
    "aadhaar", "property", "tax", "bill", "license", "permit", "record", "records", "land", "mutation",
    "dakhla", "pramanpatra", "arji", "rationcard",
    "encroachment", "illegal", "construction", "demolition", "noise", "pollution", "smoke", "tree", "fallen",
    "stray", "dog", "dogs", "cattle", "cow", "animals", "animal", "veterinary", "park", "garden", "toilet",
    "toilets", "washroom", "urinal", "fire", "hazard", "danger", "unsafe", "emergency", "help", "madad", "madat",
    # Government Bodies / Roles / Places
    "municipality", "municipal", "corporation", "gram", "panchayat", "zilla", "parishad", "taluka",
    "tehsil", "tahsil", "district", "collector", "collectorate", "commissioner", "department", "dept",
    "pwd", "msedcl", "mseb", "rto", "police", "thana", "chowki", "constable", "inspector", "officer",
    "officers", "adhikari", "karmachari", "clerk", "engineer", "lineman", "warden", "sarpanch", "gramsevak",
    "ward", "sector", "colony", "nagar", "village", "gaon", "gav", "town", "city", "area", "locality",
    "chowk", "chauk", "naka", "market", "bazaar", "bazar", "mandi", "office", "grievance", "complaint",
    "takrar", "shikayat", "samasya", "issue", "problem", "repair", "repaired", "fix", "fixed",
    # District & Locality names
    "nanded", "mukhed", "degloor", "biloli", "kandhar", "bhokar", "loha", "hadgaon", "kinwat", "mudkhed",
    "ardhapur", "dharmabad", "himayatnagar", "naigaon", "umri", "mahur", "vishnupuri", "vazirabad",
    "bahadarpura", "taroda", "cidco", "shivaji", "gandhi", "phule", "ambedkar",
}

_CIVIC_DEVANAGARI_TERMS: Tuple[str, ...] = (
    "रस्ता", "रस्त्या", "खड्डा", "खड्डे", "सड़क", "सडक", "गड्ढा", "गड्ढे", "पूल", "पुल", "फुटपाथ",
    "पाणी", "पानी", "नल", "पाईप", "पाइप", "गळती", "लीकेज", "रिसाव", "टाकी", "टंकी", "पुरवठा", "आपूर्ति",
    "गटार", "नाली", "नाला", "सांडपाणी", "गंदा पानी", "जलभराव", "पूर", "तुंबले", "चोक",
    "कचरा", "कूड़ा", "घाण", "गंदगी", "दुर्गंधी", "बदबू", "सफाई", "स्वच्छता", "डास", "मच्छर",
    "वीज", "बिजली", "लाईट", "लाइट", "पथदिवा", "पथदिवे", "खांब", "खंभा", "तार", "ट्रान्सफॉर्मर", "शॉक",
    "दवाखाना", "रुग्णालय", "अस्पताल", "हॉस्पिटल", "डॉक्टर", "औषध", "दवाई", "आरोग्य", "रुग्णवाहिका",
    "शाळा", "स्कूल", "कॉलेज", "महाविद्यालय", "विद्यापीठ", "वसतिगृह", "हॉस्टेल", "शिक्षक", "शिष्यवृत्ती",
    "बस", "स्टँड", "स्टेशन", "रेल्वे", "रेलवे", "वाहतूक", "ट्रॅफिक", "अपघात", "दुर्घटना",
    "रेशन", "दाखला", "प्रमाणपत्र", "पेन्शन", "पेंशन", "कर", "बिल", "नोंदणी", "अतिक्रमण",
    "कुत्रा", "कुत्ते", "जनावरे", "गाय", "झाड", "आग", "धोका", "खतरा", "मदत", "तक्रार", "शिकायत",
    "समस्या", "अधिकारी", "कर्मचारी", "कार्यालय", "विभाग", "महानगरपालिका", "नगरपालिका", "ग्रामपंचायत",
    "जिल्हा", "जिला", "तालुका", "तहसील", "वार्ड", "प्रभाग", "कॉलनी", "नगर", "गाव", "गाँव", "बाजार", "चौक",
    "नांदेड", "नांदेड़", "मुखेड", "देगलूर", "बिलोली", "कंधार", "भोकर", "लोहा", "हदगाव", "किनवट",
    "मुदखेड", "अर्धापूर", "धर्माबाद", "हिमायतनगर", "नायगाव", "उमरी", "माहूर", "विष्णुपुरी", "वजीराबाद", "बहादरपुरा",
    "निवृत्तीवेतन", "योजना", "योजने", "अर्ज", "शेतकरी", "शेतकऱ्या", "कृषी", "बियाणे", "खते", "सिंचन", "कालवा",
    "सातबारा", "उताऱ्या", "तलाठी", "फेरफार", "उद्यान", "खेळणी", "वर्गखोली", "स्वच्छतागृह", "शौचालय",
    "अस्वच्छता", "उपचार", "वैद्यकीय", "गोपनीय", "छेडछाड", "मारहाण", "शोषण", "अपहरण", "लाच", "रिश्वत",
    "धमकी", "भ्रष्टाचार", "महिला", "सुरक्षा", "गस्त", "वादळ", "आपत्ती", "नुकसान", "दुरुस्ती", "विलंब",
)

# ── Layer 6: Abusive Language Aimed at Officers (Flag Only, Do Not Block) ─────
OFFICER_ABUSE_PATTERNS = [
    re.compile(r"\b(idiot|idiots|moron|morons|stupid|fool|fools|bastard|bastards|asshole|shithead|bullshit|fuck(?:ing|ers?)?|bitch(?:es)?|bloody\s+(?:fools?|officers?|idiots?|scoundrels?)|useless\s+(?:officers?|staff|department|idiots?)|incompetent\s+(?:fools?|idiots?|officers?)|scoundrel|rascal|crooks?|thieves|dogs\s+sitting\s+in\s+office)\b", re.I),
    re.compile(r"\b(harami|haramkhor|kamine|kamina|kameene|bewakoof|bewkoof|gadha|gadhe|ullu|chutiya|madarchod|bhenchod|bhosdike|ghatiya|nalayak|nikamme|besharam|kamchor|chor\s+officers?|lutera|lutere|badmash|saale)\b", re.I),
    re.compile(r"(हरामखोर|हरामी|नालायक|निकम्मे|निकम्मा|निकम्मी|बेशरम|बेशर्म|मूर्ख|बेवकूफ|गधा|गधे|कमीने|कमीना|घटिया|कामचोर|बदमाश|चोर\s*अधिकारी|लुटारू|लुटेरे|भिकारचोट)"),
]


def _extract_meaningful_words(text: str) -> List[str]:
    cleaned = URL_PATTERN.sub(" ", text or "")
    cleaned = PHONE_LATIN_PATTERN.sub(" ", cleaned)
    cleaned = PHONE_DEV_PATTERN.sub(" ", cleaned)
    return re.findall(r"[A-Za-z\u0900-\u097F]{2,}", cleaned)


def _is_unknown_url(url: str) -> bool:
    try:
        candidate = url if url.lower().startswith(("http://", "https://")) else f"https://{url}"
        parsed = urlparse(candidate)
        host = (parsed.hostname or "").lower().strip(".")
        if not host:
            return True
        if host in SAFE_URL_DOMAINS:
            return False
        if any(host.endswith(f".{safe}") for safe in SAFE_URL_DOMAINS):
            return False
        if host.endswith(".gov.in") or host.endswith(".nic.in") or host.endswith(".edu.in"):
            return False
        path_lower = (parsed.path or "").lower()
        if any(path_lower.endswith(ext) for ext in SAFE_MEDIA_EXTENSIONS):
            return False
        return True
    except Exception:
        return True


def _is_gibberish_latin_token(token: str) -> bool:
    t = token.lower()
    if len(t) <= 2:
        return False
    if t in _COMMON_VOCAB or t in _CIVIC_LATIN_WORDS:
        return False
    if REPEATED_CHAR_RE.search(t):
        return True
    if KEYBOARD_MASH_RE.search(t):
        return True
    if FIVE_CONSONANTS_RE.search(t):
        return True
    vowels = sum(1 for ch in t if ch in "aeiouy")
    if len(t) >= 4 and vowels == 0:
        return True
    if len(t) >= 6 and (vowels / len(t)) < 0.15:
        return True
    return False


def _has_civic_entity(text: str, extra_civic_terms: Optional[Set[str]] = None) -> bool:
    lowered = (text or "").lower()
    if any(term in text for term in _CIVIC_DEVANAGARI_TERMS):
        return True
    words = set(re.findall(r"[a-z]{2,}", lowered))
    if words & _CIVIC_LATIN_WORDS:
        return True
    if extra_civic_terms and (words & extra_civic_terms):
        return True
    # Check multi-word civic phrases
    for phrase in ("drinking water", "street light", "bus stand", "railway station", "police station", "water supply", "power cut", "garbage dump", "road broken"):
        if phrase in lowered:
            return True
    # Check Devanagari generic action/problem cues paired with context
    if any(term in text for term in ("तुटला", "तुटली", "बंद आहे", "बंद है", "नाहीये", "नहीं आ रहा", "खराब आहे", "खराब है", "दुरुस्त", "मरम्मत")):
        return True
    return False


def _detect_officer_abuse(text: str) -> List[str]:
    matched: List[str] = []
    for pat in OFFICER_ABUSE_PATTERNS:
        m = pat.search(text or "")
        if m:
            matched.append(m.group(0))
    return matched


def _normalize_for_exact_dup(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _parse_dt(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(dt_str).split(".")[0].strip(), fmt)
        except ValueError:
            pass
    return None


def _is_sla_passed_for_ticket(ticket: Any) -> bool:
    if os.getenv("DEMO_ALLOW_PAST_SLA", "false").strip().lower() in ("1", "true", "yes", "on"):
        return True
    due_dt = _parse_dt(getattr(ticket, "sla_due_date", None))
    if not due_dt:
        return False
    return datetime.now() > due_dt


def _check_sensitivity_first(text: str, category_sensitive: bool = False) -> Dict[str, Any]:
    """
    Layer 0: Runs sensitivity check FIRST.
    Also protects short/shouting/punctuation-heavy sensitivity messages.
    """
    res = assess_sensitivity(
        text=text,
        category_sensitive=category_sensitive,
        intake_sensitive=False,
        intake_identity_hiding=False,
        similar_cases=[],
    )
    if res.get("triggered"):
        return res

    lowered = (text or "").lower()
    extra_sens_patterns = [
        r"\b(threat(?:en|ening|s)?|kill\s+me|kill\s+us|harass(?:ing|ed|ment)?|molest|assault|blackmail|extort|bribe|bribery|rishwat|laach|child\s+abuse|child\s+safety|beating\s+(?:my|the)?\s*(?:child|kid|wife))\b",
        r"(धमकी|जीवे\s*मार|लाच|रिश्वत|घूस|छेडछाड|छेड़छाड़|अत्याचार|मारहाण|शोषण)",
    ]
    for pat in extra_sens_patterns:
        if re.search(pat, text or "", re.IGNORECASE):
            return {
                "triggered": True,
                "signals": ["sensitivity_first_guard"],
                "by_precedent": False,
                "by_keywords": True,
                "matched_terms": ["sensitivity_pattern"],
            }
    return res


def evaluate_spam_and_abuse(
    complaint_text: Optional[str],
    *,
    db: Optional[Session] = None,
    citizen_user_id: Optional[str] = None,
    citizen_contact_hash: Optional[str] = None,
    category_sensitive: bool = False,
    extra_civic_terms: Optional[Set[str]] = None,
    max_per_hour: Optional[int] = None,
    check_flood: bool = True,
) -> Dict[str, Any]:
    """
    Deterministic 6-layer spam & abuse evaluator running BEFORE Gemini.

    Returns dict:
      - is_spam: bool (True => create with status="Flagged - Spam Review", never delete)
      - rules_fired: List[str]
      - reason: str
      - abusive_flag: bool (Layer 6: flag only, never blocks)
      - abusive_terms: List[str]
      - sensitivity_protected: bool
    """
    raw = str(complaint_text or "").strip()
    rules_fired: List[str] = []
    reasons: List[str] = []

    # Layer 6 check runs for awareness regardless (flag only, never blocks)
    abusive_terms = _detect_officer_abuse(raw)
    abusive_flag = bool(abusive_terms)
    if abusive_flag:
        rules_fired.append("SPAM_RULE_6_OFFICER_ABUSE_FLAG_ONLY")

    # Layer 0: Sensitivity check FIRST — never mark sensitive complaints as spam
    sens_res = _check_sensitivity_first(raw, category_sensitive=category_sensitive)
    if sens_res.get("triggered") or has_bribery_signal(raw):
        return {
            "is_spam": False,
            "rules_fired": rules_fired,
            "reason": "Protected sensitive complaint; exempt from spam blocking.",
            "abusive_flag": abusive_flag,
            "abusive_terms": abusive_terms,
            "sensitivity_protected": True,
        }

    # Layer 1: Empty, whitespace-only, or fewer than 3 meaningful words
    meaningful_words = _extract_meaningful_words(raw)
    if not raw or len(meaningful_words) < 3:
        rules_fired.append("SPAM_RULE_1_TOO_SHORT")
        reasons.append("Submission is empty or contains fewer than 3 meaningful words.")
        return {
            "is_spam": True,
            "rules_fired": rules_fired,
            "reason": " ".join(reasons),
            "abusive_flag": abusive_flag,
            "abusive_terms": abusive_terms,
            "sensitivity_protected": False,
        }

    # Layer 2: Promotional or scam patterns (keywords, unknown URLs, repeated phone numbers)
    promo_hits = [p.pattern for p in PROMO_SCAM_PATTERNS if p.search(raw)]
    urls = URL_PATTERN.findall(raw)
    unknown_urls = [u for u in urls if _is_unknown_url(u)]
    has_shortener = bool(SHORTENER_PATTERN.search(raw) or SHORT_DOMAIN_PATTERN.search(raw))

    phones_latin = PHONE_LATIN_PATTERN.findall(raw)
    phones_dev = PHONE_DEV_PATTERN.findall(raw)
    all_phones = phones_latin + phones_dev
    repeated_same_phone = len(all_phones) >= 2 and len(set(all_phones)) < len(all_phones)
    excessive_phones = len(all_phones) >= 3

    has_civic = _has_civic_entity(raw, extra_civic_terms=extra_civic_terms)

    if promo_hits or unknown_urls or has_shortener or repeated_same_phone or excessive_phones:
        # Extra caution: if it's ONLY an unknown URL or phones, wait:
        # - Unknown URLs (not in photo/gov allowlist) or promo phrases or repeated phones -> spam!
        # - What if a real complaint has 1 contact phone number? len(all_phones) == 1 -> NOT flagged!
        # - What if a real complaint has 1 Google Drive/Imgur photo link? unknown_urls == [] -> NOT flagged!
        detail_parts = []
        if promo_hits:
            detail_parts.append("promotional or scam keywords detected")
        if unknown_urls or has_shortener:
            detail_parts.append("unverified external/shortener URL detected")
        if repeated_same_phone or excessive_phones:
            detail_parts.append("repeated or excessive phone numbers detected")
        rules_fired.append("SPAM_RULE_2_PROMO_SCAM")
        reasons.append(f"Promotional/scam pattern ({'; '.join(detail_parts)}).")

    # Layer 3: Gibberish detection (repeated single char, keyboard mash, low dictionary ratio)
    non_space = re.sub(r"\s+", "", raw)
    alpha_chars = [c for c in non_space if c.isalpha()]
    single_char_dominance = False
    if len(alpha_chars) >= 8:
        max_freq = max(alpha_chars.count(c) for c in set(alpha_chars))
        if (max_freq / len(alpha_chars)) > 0.55:
            single_char_dominance = True

    has_repeated_run = bool(REPEATED_CHAR_RE.search(raw))
    latin_tokens = [w.lower() for w in meaningful_words if w.isascii() and w.isalpha()]
    devanagari_tokens = [w for w in meaningful_words if not w.isascii()]

    gibberish_tokens = [w for w in latin_tokens if _is_gibberish_latin_token(w)]
    known_latin = [w for w in latin_tokens if w in _COMMON_VOCAB or w in _CIVIC_LATIN_WORDS]
    latin_dict_ratio = (len(known_latin) / len(latin_tokens)) if latin_tokens else 1.0
    gibberish_ratio = (len(gibberish_tokens) / len(latin_tokens)) if latin_tokens else 0.0

    # Low dictionary ratio triggers when there are >=3 Latin tokens, <25% known words, and no Devanagari civic terms
    low_dict = bool(len(latin_tokens) >= 3 and latin_dict_ratio < 0.25 and not has_civic and not devanagari_tokens)
    high_gib_tokens = bool(len(latin_tokens) >= 2 and gibberish_ratio >= 0.50 and not has_civic)

    if has_repeated_run or single_char_dominance or low_dict or high_gib_tokens:
        rules_fired.append("SPAM_RULE_3_GIBBERISH")
        reasons.append("Text appears to be gibberish, repeated characters, or non-meaningful tokens.")

    # Layer 4: Non-civic content (no civic/campus place, service, problem, or department word)
    if not has_civic and "SPAM_RULE_3_GIBBERISH" not in rules_fired:
        rules_fired.append("SPAM_RULE_4_NON_CIVIC")
        reasons.append("No civic or campus issue, location, service, or department entity detected.")

    # Layer 5: Per-user flood limit & identical-text resubmission
    if check_flood and db is not None and (citizen_user_id or citizen_contact_hash):
        try:
            from models import LiveGrievance
            if max_per_hour is None:
                try:
                    max_per_hour = max(1, int(os.getenv("SPAM_MAX_TICKETS_PER_HOUR", "10")))
                except (ValueError, TypeError):
                    max_per_hour = 10

            one_hour_ago_str = (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
            if citizen_user_id:
                q = db.query(LiveGrievance).filter(
                    LiveGrievance.citizen_user_id == citizen_user_id,
                    LiveGrievance.submission_date >= one_hour_ago_str,
                )
            else:
                q = db.query(LiveGrievance).filter(
                    LiveGrievance.citizen_contact_hash == citizen_contact_hash,
                    LiveGrievance.submission_date >= one_hour_ago_str,
                )
            recent_rows = q.all()

            if len(recent_rows) >= max_per_hour:
                rules_fired.append("SPAM_RULE_5_FLOOD_LIMIT")
                reasons.append(f"Account exceeded maximum {max_per_hour} submissions per hour.")
            else:
                norm_now = _normalize_for_exact_dup(raw)
                for prev in recent_rows:
                    prev_orig = _normalize_for_exact_dup(getattr(prev, "original_text", None) or getattr(prev, "original_complaint_text", None) or getattr(prev, "complaint_text", None) or "")
                    if norm_now and prev_orig and norm_now == prev_orig:
                        # Allow legitimate post-SLA reminders to be handled by repeat-star flow
                        if not _is_sla_passed_for_ticket(prev):
                            rules_fired.append("SPAM_RULE_5_IDENTICAL_RESUBMISSION")
                            reasons.append(f"Identical text already submitted recently ({prev.grievance_id}).")
                            break
        except Exception:
            pass

    is_spam = any(
        r in rules_fired
        for r in (
            "SPAM_RULE_1_TOO_SHORT",
            "SPAM_RULE_2_PROMO_SCAM",
            "SPAM_RULE_3_GIBBERISH",
            "SPAM_RULE_4_NON_CIVIC",
            "SPAM_RULE_5_FLOOD_LIMIT",
            "SPAM_RULE_5_IDENTICAL_RESUBMISSION",
        )
    )

    if is_spam:
        reason_str = " ".join(reasons)
    elif abusive_flag:
        reason_str = "Abusive language aimed at officers flagged for supervisory awareness (complaint kept active)."
    else:
        reason_str = "Passed all spam checks."

    return {
        "is_spam": is_spam,
        "rules_fired": rules_fired,
        "reason": reason_str,
        "abusive_flag": abusive_flag,
        "abusive_terms": abusive_terms,
        "sensitivity_protected": False,
    }


def is_non_civic_message(text: str, extra_civic_terms: Optional[Set[str]] = None) -> bool:
    """
    Checks via spam_guard rules whether a chatbot message is off-topic / non-civic
    before calling any LLM. Sensitive safety complaints are never treated as off-topic.
    """
    raw = (text or "").strip()
    if not raw:
        return True
    if _check_sensitivity_first(raw)["triggered"] or has_bribery_signal(raw):
        return False
    if _has_civic_entity(raw, extra_civic_terms=extra_civic_terms):
        return False
    spam_res = evaluate_spam_and_abuse(
        complaint_text=raw,
        extra_civic_terms=extra_civic_terms,
    )
    rules = set(spam_res.get("rules_fired") or [])
    return bool(
        rules & {
            "SPAM_RULE_1_TOO_SHORT",
            "SPAM_RULE_2_PROMO_SCAM",
            "SPAM_RULE_3_GIBBERISH",
            "SPAM_RULE_4_NON_CIVIC",
        }
    )
