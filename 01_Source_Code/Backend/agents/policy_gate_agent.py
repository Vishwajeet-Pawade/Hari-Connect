import re
from typing import Dict, Any, Optional, Iterable, List, Tuple
from sqlalchemy.orm import Session
from models import Category
from .tracer import trace_step

# Unicode-safe boundaries that treat Devanagari letters & matras (\u0900-\u097F) as word chars
_WB_L = r'(?<![\w\u0900-\u097F])'
_WB_R = r'(?![\w\u0900-\u097F])'
_DEVANAGARI_RE = re.compile(r'[\u0900-\u097F]')
_WORD_SPAN_RE = re.compile(r'[\u0900-\u097F]+|[A-Za-z]+')

_PLACEHOLDER_NAMES = {
    "[anonymous_citizen]",
    "[redacted_name]",
    "[redacted]",
    "anonymous",
    "anonymous citizen",
    "citizen",
    "unknown",
}

_NAME_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "from",
    "my", "me", "i", "am", "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "this", "that", "these", "those", "here", "there", "very", "just", "also", "still", "only",
    "not", "no", "yes", "now", "today", "yesterday", "morning", "evening", "night", "please",
    "urgent", "help", "sir", "madam", "mr", "mrs", "ms", "dr", "shri", "smt", "ji",
    "afraid", "scared", "worried", "angry", "upset", "unsafe", "safe", "threatened", "harassed",
    "writing", "reporting", "filing", "facing", "asking", "forced", "calling", "speaking",
    "requesting", "complaining", "informing", "suffering", "living", "working", "studying",
    "resident", "citizen", "person", "woman", "man", "girl", "boy", "victim", "witness",
    "student", "farmer", "worker", "mother", "father", "wife", "husband", "brother", "sister",
    "family", "elderly", "senior", "disabled", "poor", "local", "member", "owner", "tenant",
    "bribe", "money", "cash", "corrupt", "corruption", "threat", "police", "officer", "office",
    "department", "government", "district", "taluka", "village", "road", "school", "hospital",
    "water", "light", "power", "drain", "complaint", "grievance", "issue", "problem", "matter",
    "sent", "saint", "scent", "sand", "land", "hand", "band", "kind", "mind", "find", "time",
    "name", "call", "text", "mail", "info", "data", "case", "report", "detail", "details",
    "reports", "reported", "alleges", "alleged", "states", "stated", "claims", "claimed",
    "filed", "requests", "requested", "submitted", "informed", "says", "said", "wants", "needs",
    "phone", "mobile", "contact", "email", "address", "anonymous", "confidential", "complainant",
    "against", "regarding", "about", "after", "before", "under", "during", "through", "between",
    "accused", "official", "clerk", "inspector", "demanded", "demanding", "asking", "taking",
    # Common Hindi / Marathi non-name words around self-introduction phrases
    "मेरा", "मेरी", "मेरे", "मैं", "मै", "हूँ", "हूं", "है", "हैं", "था", "थी", "थे",
    "नाम", "बोल", "रहा", "रही", "रहे", "से", "को", "ने", "का", "की", "के", "पर", "में",
    "माझे", "माझं", "माझी", "मी", "आहे", "आहेत", "नाव", "बोलत", "नाही", "होत",
    "एक", "नागरिक", "महिला", "व्यक्ती", "व्यक्ति", "तक्रारदार", "शिकायतकर्ता",
    "गरीब", "पीड़ित", "पीडित", "निवासी", "राहणार", "रहने", "वाला", "वाली", "वाले",
    "श्री", "श्रीमती", "सौ", "कु", "डॉ", "जी", "साहेब", "साहब",
}

# Devanagari -> Latin base transliteration maps
_DEV_IND_VOWELS = {
    "अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "अॅ": "a", "ॲ": "a",
}
_DEV_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "क़": "k", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f",
    "य़": "y", "ऱ": "r", "ऴ": "l",
}
_DEV_MATRAS = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "a",
}
_DEV_VIRAMA = "्"
_DEV_NUKTA = "़"

# Self-introduction extraction patterns (Hindi, Marathi, English)
_SELF_INTRO_PATTERNS = [
    # Hindi: "मेरा नाम सुनीता वर्मा है", "मैं रमेश बोल रहा हूँ", "शिकायतकर्ता: सुनीता वर्मा"
    re.compile(r'मेरा\s+नाम\s+([\u0900-\u097F]+(?:\s+[\u0900-\u097F]+){0,2}?)(?=\s*(?:है|हैं|हूँ|हूं|[।,.!?\n]|$))'),
    re.compile(r'मेरा\s+नाम\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})(?=\s*(?:है|हैं|हूँ|हूं|hai|[।,.!?\n]|$))', re.IGNORECASE),
    re.compile(r'मैं\s+([\u0900-\u097F]+(?:\s+[\u0900-\u097F]+){0,2}?)\s+(?:बोल\s+रह[ाीे]\s+ह[ूँुं]+|ह[ूँुं]+)'),
    re.compile(r'(?:शिकायतकर्ता|तक्रारदार)\s*[:\-]\s*([\u0900-\u097FA-Za-z]+(?:\s+[\u0900-\u097FA-Za-z]+){0,2})'),
    # Marathi: "माझे नाव रमेश पाटील आहे", "माझं नाव कविता आहे", "मी रमेश बोलत आहे"
    re.compile(r'मा(?:झे|झं|झ)\s+नाव\s+([\u0900-\u097F]+(?:\s+[\u0900-\u097F]+){0,2}?)(?=\s*(?:आहे|आहेत|[।,.!?\n]|$))'),
    re.compile(r'मा(?:झे|झं|झ)\s+नाव\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})(?=\s*(?:आहे|ahe|[।,.!?\n]|$))', re.IGNORECASE),
    re.compile(r'मी\s+([\u0900-\u097F]+(?:\s+[\u0900-\u097F]+){0,2}?)\s+(?:बोलत\s+आहे|आहे)'),
    # Generic explicit label: "Name: Ramesh Patil", "नाम: रमेश पाटील", "नाव: रमेश पाटील"
    re.compile(r'(?:^|[\n,;।])\s*(?:complainant(?:\s+name)?|name|नाम|नाव)\s*[:\-]\s*([\u0900-\u097FA-Za-z]+(?:\s+[\u0900-\u097FA-Za-z]+){0,2})', re.IGNORECASE),
    # English: "my name is Sunita Verma", "myself Ramesh Patil"
    re.compile(r'\bmy\s+name\s+is\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})', re.IGNORECASE),
    re.compile(r'\bmyself\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})', re.IGNORECASE),
    # Capitalized proper noun after "I am" / "I'm" / "this is" (case-sensitive to avoid "I am afraid", "this is urgent")
    re.compile(r"\b(?:I\s+am|I'm|This\s+is|this\s+is)\s+([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){0,2})(?=[\s,.;:!?\n]|$)"),
    # English: "Complainant <Name> (Phone: ...) reports that ...", "The complainant, <Name>, alleges ..."
    re.compile(r"\b(?:[Tt]he\s+)?[Cc]omplainant(?:\s*[:,\-]\s*|\s+(?:named|is)\s+|\s+)([A-Z][a-z]+(?:\s+(?:[A-Z][a-z]+|[A-Z]\.)){0,2})(?=[\s,.;:!?()\n]|$)"),
    re.compile(r"\b(?:the\s+)?complainant(?:\s*[:,\-]\s*|\s+(?:named|is)\s+|\s+)([A-Za-z]+(?:\s+[A-Za-z]+){0,2})\s*(?=\()", re.IGNORECASE),
]


def _transliterate_devanagari_to_latin(text: str) -> str:
    """Lightweight syllable-aware Devanagari -> Latin transliteration (zero dependencies)."""
    if not text:
        return ""
    out: List[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        # Combine base char + optional nukta if present as separate codepoint
        if i + 1 < n and text[i + 1] == _DEV_NUKTA and (ch + _DEV_NUKTA) in _DEV_CONSONANTS:
            ch = ch + _DEV_NUKTA
            i += 1
        elif ch == _DEV_NUKTA:
            i += 1
            continue

        if ch in _DEV_IND_VOWELS:
            out.append(_DEV_IND_VOWELS[ch])
            i += 1
        elif ch in _DEV_CONSONANTS:
            out.append(_DEV_CONSONANTS[ch])
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt in _DEV_MATRAS:
                out.append(_DEV_MATRAS[nxt])
                i += 2
            elif nxt == _DEV_VIRAMA:
                i += 2
            elif nxt == _DEV_NUKTA:
                i += 1
            elif nxt == "" or nxt.isspace() or not _DEVANAGARI_RE.match(nxt):
                # Word-final schwa deletion (e.g. रमेश -> ramesh, पाटील -> patil)
                i += 1
            else:
                out.append("a")
                i += 1
        elif ch in _DEV_MATRAS:
            out.append(_DEV_MATRAS[ch])
            i += 1
        elif ch in ("ं", "ँ"):
            out.append("n")
            i += 1
        elif ch == "ः":
            out.append("h")
            i += 1
        elif ch == _DEV_VIRAMA:
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _normalize_latin_key(token: str) -> str:
    """Vowel-aware normalized phonetic key for cross-script single-token matching."""
    raw = _transliterate_devanagari_to_latin(token) if _DEVANAGARI_RE.search(token or "") else (token or "")
    s = re.sub(r'[^a-z]', '', raw.lower())
    if not s:
        return ""
    s = s.replace("ph", "f").replace("w", "v").replace("q", "k").replace("z", "j")
    s = s.replace("sh", "s").replace("chh", "c").replace("ch", "c")
    s = s.replace("y", "i")
    # Normalize short/schwa vowel differences (Verma/Varma, Ramesh/Ramash)
    s = s.replace("ee", "i").replace("oo", "u").replace("aa", "a").replace("e", "a")
    s = re.sub(r'(.)\1+', r'\1', s)
    return s


def _consonant_skeleton(token: str) -> str:
    """Consonant skeleton for cross-script full-name sequence matching (handles Patil/Patel, Pooja/Puja)."""
    raw = _transliterate_devanagari_to_latin(token) if _DEVANAGARI_RE.search(token or "") else (token or "")
    s = re.sub(r'[^a-z]', '', raw.lower())
    if not s:
        return ""
    s = s.replace("ph", "f").replace("w", "v").replace("q", "k").replace("z", "j")
    s = s.replace("sh", "s").replace("chh", "c").replace("ch", "c")
    for digraph, single in (("bh", "b"), ("dh", "d"), ("th", "t"), ("kh", "k"), ("gh", "g"), ("jh", "j")):
        s = s.replace(digraph, single)
    head = s[0] if s[0] in "aeiou" else ""
    rest = re.sub(r'[aeiouy]', '', s)
    sk = (head + rest) if head and not rest.startswith(head) else rest
    return re.sub(r'(.)\1+', r'\1', sk)


def _is_placeholder_name(name: Optional[str]) -> bool:
    if not name:
        return True
    cleaned = name.strip().lower()
    if len(cleaned) < 2 or cleaned in _PLACEHOLDER_NAMES:
        return True
    if cleaned.startswith("[") and cleaned.endswith("]"):
        return True
    return False


def _clean_extracted_name(raw_name: str) -> Optional[str]:
    tokens = []
    for tok in (raw_name or "").strip().split():
        stripped = tok.strip(".,;:!?()[]{}\"'।-")
        if not stripped:
            continue
        low = stripped.lower()
        if low in _NAME_STOPWORDS:
            break
        if _is_placeholder_name(stripped):
            continue
        tokens.append(stripped)
    if not tokens:
        return None
    candidate = " ".join(tokens)
    if _is_placeholder_name(candidate) or len(candidate) < 3:
        return None
    return candidate


def extract_self_intro_names(*texts: Optional[str]) -> List[str]:
    """Extracts complainant self-identification names from Hindi, Marathi, and English text."""
    found: List[str] = []
    seen = set()
    for text in texts:
        if not text:
            continue
        for pat in _SELF_INTRO_PATTERNS:
            for match in pat.finditer(text):
                cand = _clean_extracted_name(match.group(1))
                if cand and cand.lower() not in seen:
                    seen.add(cand.lower())
                    found.append(cand)
    return found


def _build_name_match_targets(names: Iterable[Optional[str]]) -> Tuple[List[str], List[str], List[Tuple[str, ...]], set]:
    """Returns (literal_full_names, literal_tokens, multi_token_skeletons, single_token_vowel_keys)."""
    full_names: List[str] = []
    literal_tokens: List[str] = []
    multi_skeletons: List[Tuple[str, ...]] = []
    single_vowel_keys = set()
    seen_full = set()
    seen_tok = set()
    seen_skel = set()

    for raw in names:
        if _is_placeholder_name(raw):
            continue
        clean = raw.strip()
        low = clean.lower()
        if len(clean) >= 3 and low not in seen_full:
            seen_full.add(low)
            full_names.append(clean)

        parts = [p.strip(".,;:!?()[]{}\"'।-") for p in clean.split()]
        eligible_parts = [p for p in parts if p and p.lower() not in _NAME_STOPWORDS and not _is_placeholder_name(p)]

        if len(eligible_parts) >= 2:
            skel_tuple = tuple(_consonant_skeleton(p) for p in eligible_parts)
            if all(len(s) >= 2 for s in skel_tuple) and skel_tuple not in seen_skel:
                seen_skel.add(skel_tuple)
                multi_skeletons.append(skel_tuple)

        for p in eligible_parts:
            p_low = p.lower()
            is_dev = bool(_DEVANAGARI_RE.search(p))
            min_len = 2 if is_dev else 4
            if len(p) >= min_len and p_low not in seen_tok:
                seen_tok.add(p_low)
                literal_tokens.append(p)
            vk = _normalize_latin_key(p)
            # Guard against short vowel-key collisions while covering names like राम (ram) / सुनीता (sunita) / वर्मा (varma)
            if len(vk) >= 4:
                single_vowel_keys.add(vk)

    # Replace longest full names first
    full_names.sort(key=len, reverse=True)
    literal_tokens.sort(key=len, reverse=True)
    multi_skeletons.sort(key=len, reverse=True)
    return full_names, literal_tokens, multi_skeletons, single_vowel_keys


def _apply_cross_script_name_mask(
    text: str,
    multi_skeletons: List[Tuple[str, ...]],
    single_vowel_keys: set,
) -> str:
    """Replaces Latin/Devanagari word spans matching candidate names across scripts."""
    if not text or (not multi_skeletons and not single_vowel_keys):
        return text
    matches = list(_WORD_SPAN_RE.finditer(text))
    if not matches:
        return text

    tok_texts = [m.group(0) for m in matches]
    tok_skels = [_consonant_skeleton(w) for w in tok_texts]
    tok_vkeys = [_normalize_latin_key(w) for w in tok_texts]
    tok_lower = [w.lower() for w in tok_texts]

    redact_indices = set()
    n = len(matches)

    # 1. Multi-token full-name skeleton match (e.g. "रमेश पाटील" <-> "Ramesh Patil", "सुनीता वर्मा" <-> "Sunita Verma")
    for sk_seq in multi_skeletons:
        k = len(sk_seq)
        for i in range(n - k + 1):
            if tuple(tok_skels[i:i + k]) == sk_seq:
                for j in range(i, i + k):
                    redact_indices.add(j)

    # 2. Single-token cross-script vowel-aware match (e.g. "सुनीता" <-> "Sunita", "वर्मा" <-> "Verma"/"Varma")
    for i in range(n):
        if i in redact_indices:
            continue
        if tok_lower[i] in _NAME_STOPWORDS:
            continue
        if tok_vkeys[i] and tok_vkeys[i] in single_vowel_keys:
            redact_indices.add(i)

    if not redact_indices:
        return text

    # Merge contiguous redacted token spans into a single [REDACTED_NAME]
    parts: List[str] = []
    cursor = 0
    i = 0
    while i < n:
        if i not in redact_indices:
            i += 1
            continue
        span_start = matches[i].start()
        j = i
        while j + 1 < n and (j + 1) in redact_indices and text[matches[j].end():matches[j + 1].start()].strip() == "":
            j += 1
        span_end = matches[j].end()
        parts.append(text[cursor:span_start])
        parts.append("[REDACTED_NAME]")
        cursor = span_end
        i = j + 1
    parts.append(text[cursor:])
    return "".join(parts)


class PolicyGateAgent:
    """
    Policy Gate Agent:
    - Reads grievance_category_master from SQLite dynamically (never hardcode categories).
    - Enforces hard safety rules:
      1. Never auto-close if sensitive == True, auto_resolution_allowed == False, or confidence < 0.85
         -> force HUMAN_REVIEW_REQUIRED.
      2. Never auto-reject or decide legal liability.
      3. Never delete/silently merge duplicates -> keep every grievance_id.
      4. Mask PII/exact address if identity_hiding == True.
    """

    def __init__(self, db: Optional[Session] = None):
        self.db = db

    def mask_pii(
        self,
        text: str,
        citizen_name: Optional[str] = None,
        citizen_contact: Optional[str] = None,
        locality: Optional[str] = None,
        extra_names: Optional[Iterable[Optional[str]]] = None,
    ) -> Dict[str, str]:
        """Masks PII, phone numbers, exact localities/addresses, and citizen identity across scripts."""
        masked_text = text or ""
        # Mask 10-digit phone numbers (Latin and Devanagari digits)
        masked_text = re.sub(r'(?<!\d)(?:\+91[- ]?)?[6789]\d{9}(?!\d)', '[REDACTED_PHONE]', masked_text)
        masked_text = re.sub(r'(?<![०-९])[६७८९][०-९]{9}(?![०-९])', '[REDACTED_PHONE]', masked_text)
        # Mask email addresses
        masked_text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '[REDACTED_EMAIL]', masked_text)
        # Mask aadhaar-like 12 digit numbers
        masked_text = re.sub(r'\b\d{4}\s\d{4}\s\d{4}\b', '[REDACTED_AADHAAR]', masked_text)

        # Collect candidate names: account name + explicit cross-script aliases + self-intro phrases in text
        candidate_names: List[Optional[str]] = []
        if citizen_name and not _is_placeholder_name(citizen_name):
            candidate_names.append(citizen_name)
        if extra_names:
            for en in extra_names:
                if en and not _is_placeholder_name(en):
                    candidate_names.append(en)
        candidate_names.extend(extract_self_intro_names(masked_text))

        full_names, literal_tokens, multi_skeletons, single_vowel_keys = _build_name_match_targets(candidate_names)

        # 1. Exact literal matches (Unicode-safe boundaries for Devanagari & Latin)
        for full_name in full_names:
            masked_text = re.sub(
                rf'{_WB_L}{re.escape(full_name)}{_WB_R}',
                '[REDACTED_NAME]',
                masked_text,
                flags=re.IGNORECASE,
            )
        for tok in literal_tokens:
            masked_text = re.sub(
                rf'{_WB_L}{re.escape(tok)}{_WB_R}',
                '[REDACTED_NAME]',
                masked_text,
                flags=re.IGNORECASE,
            )

        # 2. Cross-script transliterated matches (Devanagari <-> Latin)
        masked_text = _apply_cross_script_name_mask(masked_text, multi_skeletons, single_vowel_keys)

        # Mask exact locality if present in text (ignore generic placeholders)
        generic_locs = {"district area", "main ward area", "nanded", "unknown"}
        if locality and len(locality.strip()) >= 3 and locality.strip().lower() not in generic_locs:
            clean_loc = locality.strip()
            masked_text = re.sub(re.escape(clean_loc), '[REDACTED_LOCALITY]', masked_text, flags=re.IGNORECASE)

        masked_name = "[ANONYMOUS_CITIZEN]" if citizen_name else None
        masked_contact = "[CONFIDENTIAL_PROTECTED]" if citizen_contact else None

        return {
            "masked_text": masked_text,
            "masked_name": masked_name,
            "masked_contact": masked_contact
        }

    @trace_step(run_type="chain", name="PolicyGate_Evaluate")
    def evaluate(
        self,
        category_id: str,
        ai_confidence: float,
        complaint_text: str,
        citizen_name: Optional[str],
        citizen_contact: Optional[str],
        db: Session,
        evidence: Optional[Dict[str, Any]] = None,
        guard_triggered: Optional[bool] = None,
        guard_signals: Optional[list] = None,
        force_identity_hiding: Optional[bool] = None,
        locality: Optional[str] = None,
        extra_names: Optional[Iterable[Optional[str]]] = None,
    ) -> Dict[str, Any]:
        """
        Dynamically fetches category policy flags from SQLite.
        Enforces safety rules strictly.
        """
        category_obj = db.query(Category).filter(Category.category_id == category_id).first()

        # If category is not in DB or unknown, must route to HUMAN_REVIEW_REQUIRED
        if not category_obj:
            eff_sensitive = bool(guard_triggered)
            eff_identity_hiding = bool(force_identity_hiding) or bool(guard_triggered)
            m_text, m_name, m_contact = complaint_text, citizen_name, citizen_contact
            if eff_identity_hiding:
                pii = self.mask_pii(
                    complaint_text,
                    citizen_name,
                    citizen_contact,
                    locality=locality,
                    extra_names=extra_names,
                )
                m_text = pii["masked_text"]
                m_name = pii["masked_name"]
                m_contact = pii["masked_contact"]
            reason_msg = "Category unrecognized in district database; routed for manual officer assessment."
            if guard_triggered:
                sig_text = ", ".join(guard_signals) if guard_signals else "triggered"
                reason_msg += f" Sensitivity safety net: {sig_text}"
            return {
                "policy_gate_status": "HUMAN_REVIEW_REQUIRED",
                "policy_gate_reason": reason_msg,
                "sensitive": eff_sensitive,
                "identity_hiding": eff_identity_hiding,
                "auto_resolution_allowed": False,
                "sla_days": 7,
                "department_id": "D001",
                "masked_text": m_text,
                "masked_name": m_name,
                "masked_contact": m_contact
            }

        cat_sensitive = bool(category_obj.sensitive)
        sensitive = cat_sensitive or bool(guard_triggered)
        identity_hiding = bool(category_obj.identity_hiding) or bool(force_identity_hiding) or bool(guard_triggered)
        auto_resolution_allowed = bool(category_obj.auto_resolution_allowed)
        sla_days = category_obj.sla_days or 7
        dept_id = category_obj.responsible_department_id

        # Hard Rule: Tickets that fell back to District Coordination (D020 / C028 / C029) must never be auto-resolved
        fell_back_to_d020 = (dept_id == "D020") or (category_id in ("C028", "C029"))
        if fell_back_to_d020:
            auto_resolution_allowed = False

        # Hard Rule 4: Identity Hiding / PII Masking
        masked_text = complaint_text
        masked_name = citizen_name
        masked_contact = citizen_contact
        if identity_hiding:
            pii = self.mask_pii(
                complaint_text,
                citizen_name,
                citizen_contact,
                locality=locality,
                extra_names=extra_names,
            )
            masked_text = pii["masked_text"]
            masked_name = pii["masked_name"]
            masked_contact = pii["masked_contact"]

        # Hard Rule 1 & 2: Policy Gate Decision
        # Never auto-close if sensitive == True, auto_resolution_allowed == False, or confidence < 0.85
        reasons = []
        if cat_sensitive:
            reasons.append("Category flagged as SENSITIVE/confidential in District Master")
        if guard_triggered:
            sig_text = ", ".join(guard_signals) if guard_signals else "triggered"
            reasons.append(f"Sensitivity safety net: {sig_text}")
        if fell_back_to_d020:
            reasons.append("Fallback category routed to District Coordination (D020); manual review required and auto-resolution disabled")
        elif not auto_resolution_allowed:
            reasons.append("Auto-resolution NOT allowed for this category policy")
        if ai_confidence < 0.85:
            reasons.append(f"AI confidence ({round(ai_confidence, 2)}) below safe threshold (0.85)")

        # Evidence-based safety gate: WEAK or NO_PRECEDENT forces HUMAN_REVIEW_REQUIRED
        if evidence:
            verdict = evidence.get("verdict")
            if verdict == "NO_PRECEDENT":
                reasons.append(f"Insufficient historical evidence (NO_PRECEDENT, max similarity {evidence.get('best_similarity', 0.0):.2f} < 0.45)")
            elif verdict == "WEAK":
                reasons.append(f"Weak historical evidence support (WEAK verdict, score {evidence.get('score', 0.0):.2f} < 0.50)")

        if reasons:
            policy_status = "HUMAN_REVIEW_REQUIRED"
            reason_str = "Forced Human Review Required: " + "; ".join(reasons)
        else:
            # Safe routine case
            policy_status = "AUTO_ROUTED"
            reason_str = f"Passed policy gate: non-sensitive, high confidence ({round(ai_confidence, 2)}), auto-routing permitted."
            if evidence and evidence.get("verdict") == "STRONG":
                reason_str += f" Backed by strong historical precedent (evidence score {evidence.get('score')})."

        return {
            "policy_gate_status": policy_status,
            "policy_gate_reason": reason_str,
            "sensitive": sensitive,
            "identity_hiding": identity_hiding,
            "auto_resolution_allowed": auto_resolution_allowed,
            "sla_days": sla_days,
            "department_id": dept_id,
            "masked_text": masked_text,
            "masked_name": masked_name,
            "masked_contact": masked_contact
        }
