import os
import re
from typing import Dict, Any, List, Optional, Tuple


def _get_env_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    norm = str(val).strip().lower()
    if norm in ("1", "true", "yes", "on"):
        return True
    if norm in ("0", "false", "no", "off"):
        return False
    return default


def _get_env_int(name: str, default: int) -> int:
    val = os.getenv(name)
    if val is None:
        return default
    try:
        return max(1, int(str(val).strip()))
    except (ValueError, TypeError):
        return default


def _get_env_float(name: str, default: float) -> float:
    val = os.getenv(name)
    if val is None:
        return default
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


SENSITIVITY_GUARD_ENABLED: bool = _get_env_bool("SENSITIVITY_GUARD_ENABLED", True)
SENSITIVITY_PRECEDENT_VOTES: int = _get_env_int("SENSITIVITY_PRECEDENT_VOTES", 2)
SENSITIVITY_MIN_SIMILARITY: float = _get_env_float("SENSITIVITY_MIN_SIMILARITY", 0.60)

# Multilingual sensitivity safety-net lexicon grouped by domain and language (en, mr, hi).
# Matched using whole-word / whole-phrase token boundaries (not raw substrings).
SENSITIVITY_LEXICON: Dict[str, Dict[str, List[str]]] = {
    "child_safety_abuse": {
        "en": [
            "child abuse",
            "child safety",
            "child protection",
            "child labour",
            "child labor",
            "child marriage",
            "child exploitation",
            "minor girl",
            "minor boy",
            "minor child",
            "abused child",
            "missing child",
            "beating child",
            "beating children",
            "beating kids",
            "beating his kids",
        ],
        "mr": [
            "बाल अत्याचार",
            "बाल शोषण",
            "बाल सुरक्षा",
            "बाल कामगार",
            "बालविवाह",
            "अल्पवयीन",
            "मुलावर अत्याचार",
            "मुलीवर अत्याचार",
            "मुलांना मारहाण",
            "हरवलेले मूल",
            "मुलीची सुरक्षा",
            "मुलाची सुरक्षा",
        ],
        "hi": [
            "बाल शोषण",
            "बाल अत्याचार",
            "बाल सुरक्षा",
            "बाल श्रम",
            "बाल मजदूरी",
            "बाल विवाह",
            "नाबालिग",
            "बच्चों से मारपीट",
            "बच्चे से मारपीट",
            "बच्चों को पीटना",
            "बच्चे की सुरक्षा",
            "बच्ची की सुरक्षा",
            "लापता बच्चा",
        ],
    },
    "sexual_harassment_assault": {
        "en": [
            "sexual harassment",
            "sexual assault",
            "molestation",
            "molested",
            "rape",
            "raped",
            "eve teasing",
            "eve-teasing",
            "stalking",
            "stalked",
            "groping",
            "groped",
            "unwanted touching",
            "indecent behavior",
            "chhed-chhad",
            "chhedchhad",
            "chedchad",
            "ched-chad",
            "harrasment",
            "molestaton",
            "women safety",
            "harassing women",
            "harassing girls",
        ],
        "mr": [
            "लैंगिक छळ",
            "लैंगिक अत्याचार",
            "विनयभंग",
            "बलात्कार",
            "छेडछाड",
            "पाठलाग",
            "महिला सुरक्षा",
            "मुलीची छेड",
            "अश्लील वर्तन",
        ],
        "hi": [
            "यौन उत्पीड़न",
            "यौन शोषण",
            "यौन हमला",
            "छेड़छाड़",
            "छेड़खानी",
            "बलात्कार",
            "दुष्कर्म",
            "पीछा करना",
            "महिला सुरक्षा",
            "अश्लील हरकत",
        ],
    },
    "domestic_violence": {
        "en": [
            "domestic violence",
            "domestic abuse",
            "wife beating",
            "beating wife",
            "beating his wife",
            "beats his wife",
            "beating my wife",
            "husband beating",
            "dowry harassment",
            "dowry torture",
            "marital abuse",
        ],
        "mr": [
            "घरगुती हिंसाचार",
            "कौटुंबिक हिंसाचार",
            "हुंडाबळी",
            "हुंड्यासाठी छळ",
            "बायकोला मारहाण",
            "पत्नीला मारहाण",
            "पत्नीला मारतो",
            "बायकोला मारतो",
            "नवऱ्याकडून मारहाण",
        ],
        "hi": [
            "घरेलू हिंसा",
            "दहेज उत्पीड़न",
            "दहेज प्रताड़ना",
            "पत्नी के साथ मारपीट",
            "बीवी के साथ मारपीट",
            "पत्नी को मारता",
            "पत्नी को पीटना",
            "बीवी को पीटना",
            "पति द्वारा मारपीट",
        ],
    },
    "threats_intimidation": {
        "en": [
            "death threat",
            "death threats",
            "threatening",
            "threatened",
            "threatens",
            "threatning",
            "thret",
            "threat to kill",
            "threat to life",
            "life threat",
            "intimidation",
            "intimidating",
            "intimidated",
            "blackmail",
            "blackmailing",
            "extortion",
            "extorsion",
            "dhamki",
            "dhamkee",
            "dhamaki",
            "dhamkiyan",
            "dhamkiya",
            "dhamkaya",
            "dhamka",
        ],
        "mr": [
            "जीवे मारण्याची धमकी",
            "धमकी",
            "धमक्या",
            "धमकी दिली",
            "धमकावत",
            "धमकावले",
            "धमकावतो",
            "खंडणी",
            "ब्लॅकमेल",
            "दहशत",
        ],
        "hi": [
            "जान से मारने की धमकी",
            "धमकी",
            "धमकियां",
            "धमकी दी",
            "धमका रहा",
            "धमका रही",
            "धमकाया",
            "रंगदारी",
            "ब्लैकमेल",
            "गुंडागर्दी",
        ],
    },
    "bribery_corruption": {
        "en": [
            "bribe",
            "bribary",
            "bribery",
            "demanding bribe",
            "demanded bribe",
            "asking for bribe",
            "corruption",
            "coruption",
            "kickback",
            "illegal gratification",
            "under the table",
            "rishwat",
            "rishvat",
            "riswat",
            "rishwatkhor",
            "rishwatkhori",
            "laach",
            "lach",
            "laachkhor",
            "laachkhori",
            "lachkhori",
        ],
        "mr": [
            "लाच",
            "लाचखोरी",
            "लाच मागितली",
            "लाच मागत",
            "भ्रष्टाचार",
        ],
        "hi": [
            "रिश्वत",
            "रिश्वतखोरी",
            "घूस",
            "रिश्वत मांगी",
            "रिश्वत मांग",
            "भ्रष्टाचार",
        ],
    },
    "trafficking": {
        "en": [
            "human trafficking",
            "child trafficking",
            "trafficking",
            "trafficked",
            "traficking",
            "traffiking",
            "kidnapping",
            "kidnapped",
            "kidnaping",
            "abduction",
            "abducted",
            "bonded labor",
            "bonded labour",
            "forced labor",
            "forced labour",
            "selling child",
            "selling children",
            "tuskari",
            "taskari",
        ],
        "mr": [
            "मानवी तस्करी",
            "बाल तस्करी",
            "तस्करी",
            "अपहरण",
            "वेठबिगारी",
            "पळवून नेले",
            "मुलांची विक्री",
        ],
        "hi": [
            "मानव तस्करी",
            "बाल तस्करी",
            "तस्करी",
            "अपहरण",
            "बंधुआ मजदूरी",
            "अगवा",
            "बच्चों की बिक्री",
            "बच्चे की बिक्री",
        ],
    },
}

# Token characters include ASCII alphanumerics/underscore and Devanagari letters, digits, and combining marks
# (excluding Devanagari danda punctuation U+0964 / U+0965 so sentence punctuation acts as a token boundary).
_TOKEN_CHAR_CLASS = r"A-Za-z0-9_\u0900-\u0963\u0966-\u097F"


def _compile_lexicon_patterns() -> List[Tuple[str, str, re.Pattern]]:
    compiled: List[Tuple[str, str, re.Pattern]] = []
    for domain, lang_map in SENSITIVITY_LEXICON.items():
        for lang, terms in lang_map.items():
            for term in terms:
                clean_term = (term or "").strip()
                if not clean_term:
                    continue
                escaped = re.escape(clean_term)
                # Allow flexible whitespace inside multi-word phrases
                escaped = re.sub(r"(\\ )+", r"\\s+", escaped)
                pattern_str = f"(?<![{_TOKEN_CHAR_CLASS}]){escaped}(?![{_TOKEN_CHAR_CLASS}])"
                flags = re.IGNORECASE if clean_term.isascii() else 0
                compiled.append((domain, clean_term, re.compile(pattern_str, flags)))
    return compiled


_COMPILED_LEXICON = _compile_lexicon_patterns()


def has_bribery_signal(text: Optional[str]) -> bool:
    """Returns True if text matches any multilingual bribery/corruption term."""
    safe_text = str(text or "")
    if not safe_text.strip():
        return False
    for domain, _term, pattern in _COMPILED_LEXICON:
        if domain == "bribery_corruption" and pattern.search(safe_text):
            return True
    return False


def resolve_corruption_category(categories: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Dynamically selects the corruption/sensitive category from the Category master
    instead of falling back to D020 / general coordination.
    Works across swapped CSVs by preferring explicit corruption/bribery categories first,
    then sensitive public-safety/police categories, then any sensitive non-D020 category.
    """
    if not categories:
        return None

    def _is_true(val: Any) -> bool:
        return str(val).strip().lower() in ("true", "1", "yes") or bool(val is True)

    def _dept_id(c: Dict[str, Any]) -> str:
        return str(c.get("responsible_department_id") or c.get("department_id") or "").strip().upper()

    # 1. Explicit corruption / bribery / vigilance category in master CSV
    for c in categories:
        blob = f"{c.get('category', '')} {c.get('subcategory', '')}".lower()
        if any(k in blob for k in ("corrupt", "bribe", "vigilance", "anti-corruption")):
            return c

    # 2. Sensitive public safety / police category (e.g. C026 / D016 in default master)
    for c in categories:
        if _dept_id(c) == "D020":
            continue
        blob = f"{c.get('category', '')} {c.get('subcategory', '')} {c.get('responsible_department', '')} {c.get('department_name', '')}".lower()
        if _is_true(c.get("sensitive")) and any(k in blob for k in ("public safety", "police", "threat")):
            return c

    # 3. Any sensitive non-D020 category
    for c in categories:
        if _dept_id(c) != "D020" and _is_true(c.get("sensitive")):
            return c

    return None


def assess_sensitivity(
    text: Optional[str],
    category_sensitive: bool = False,
    intake_sensitive: bool = False,
    intake_identity_hiding: bool = False,
    similar_cases: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Safety-net classifier for detecting sensitive / high-harm grievances across:
      1. Category master sensitive flag
      2. Intake agent sensitive / identity_hiding flags
      3. Precedent vote among top-3 similar historical cases
      4. Multilingual token-bounded keyword lexicon (English, Marathi, Hindi)

    Pure Python, zero network, never raises. Can only ADD caution.
    """
    try:
        enabled = _get_env_bool("SENSITIVITY_GUARD_ENABLED", SENSITIVITY_GUARD_ENABLED)
        min_votes = _get_env_int("SENSITIVITY_PRECEDENT_VOTES", SENSITIVITY_PRECEDENT_VOTES)

        signals: List[str] = []
        matched_terms: List[str] = []
        by_precedent = False
        by_keywords = False

        if bool(category_sensitive):
            signals.append("category_flag")

        if bool(intake_sensitive) or bool(intake_identity_hiding):
            signals.append("intake_flag")

        if enabled:
            # Signal 3: Precedent vote among top-3 similar historical cases above similarity threshold
            min_sim = _get_env_float("SENSITIVITY_MIN_SIMILARITY", SENSITIVITY_MIN_SIMILARITY)
            top_cases = list(similar_cases or [])[:3]
            sensitive_votes = sum(
                1
                for c in top_cases
                if isinstance(c, dict)
                and bool(c.get("sensitive"))
                and float(c.get("similarity") or 0.0) >= min_sim
            )
            if sensitive_votes >= min_votes:
                by_precedent = True
                signals.append("precedent_vote")

            # Signal 4: Whole-word/phrase lexicon matching with script-aware token boundaries
            safe_text = str(text or "")
            if safe_text.strip():
                seen_terms = set()
                for _domain, term, pattern in _COMPILED_LEXICON:
                    if pattern.search(safe_text):
                        by_keywords = True
                        if term not in seen_terms:
                            seen_terms.add(term)
                            matched_terms.append(term)
                if by_keywords:
                    signals.append("keyword_lexicon")

        return {
            "triggered": bool(signals),
            "signals": signals,
            "by_precedent": by_precedent,
            "by_keywords": by_keywords,
            "matched_terms": matched_terms,
        }
    except Exception:
        # Fail-safe fallback: never raise; preserve explicit category/intake sensitivity if provided
        fallback_signals: List[str] = []
        if bool(category_sensitive):
            fallback_signals.append("category_flag")
        if bool(intake_sensitive) or bool(intake_identity_hiding):
            fallback_signals.append("intake_flag")
        return {
            "triggered": bool(fallback_signals),
            "signals": fallback_signals,
            "by_precedent": False,
            "by_keywords": False,
            "matched_terms": [],
        }
