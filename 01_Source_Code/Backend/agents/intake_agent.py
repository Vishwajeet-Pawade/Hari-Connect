import sys
import os
import json
import base64
import re
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from models import Category
from .tracer import trace_step
from .sensitivity_guard import has_bribery_signal, resolve_corruption_category, assess_sensitivity
from .gemini_config import get_gemini_model, get_gemini_candidate_models
from llm_gateway import get_llm_gateway, FALLBACK_MODEL_TAG

class IntakeAgent:
    """
    Conversational Intake Agent (Multimodal & Multilingual):
    - Accepts informal, messy, colloquial complaints via voice or text in Marathi, Hindi, or English.
    - Accurately identifies language, extracts structured payload:
      1. Category Suggestion (dynamic from DB)
      2. Normalized English Description (translating Marathi/Hindi into English for internal administration)
      3. Original Citizen Text (preserved for citizen transparency)
      4. Broad Location (Taluka & Locality)
      5. Urgency (LOW / MEDIUM / HIGH / CRITICAL)
      6. Missing Details checklist (e.g. pole number, landmark, house number)
    - Enforces Citizen Confirmation Gate before ticket submission.
    """

    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.model_name = get_gemini_model()
        self._network_offline = False
        self._init_client()

    def _init_client(self):
        self.client = get_llm_gateway().get_client()

    def get_dynamic_categories(self, db: Session) -> List[Dict[str, Any]]:
        cats = db.query(Category).all()
        return [
            {
                "category_id": c.category_id,
                "category": c.category,
                "subcategory": c.subcategory,
                "responsible_department_id": c.responsible_department_id,
                "responsible_department": c.responsible_department,
                "sensitive": c.sensitive,
                "identity_hiding": c.identity_hiding,
                "sla_days": c.sla_days,
                "default_priority": c.default_priority
            }
            for c in cats
        ]

    def suggest_category_from_photo(
        self,
        photo_url: Optional[str],
        categories: List[Dict[str, Any]],
        text: Optional[str] = None,
        sensitive: bool = False,
        identity_hiding: bool = False,
    ) -> Optional[Dict[str, str]]:
        """
        Inspects an uploaded intake photo via Gemini Vision to produce a
        confirmation-only category hint (`photo_category_hint_*`).
        Never auto-applies `category_id_suggestion`.
        Skips silently (returns None) if:
        - ticket is sensitive / identity-hiding / matches sensitivity or bribery guard
        - attachment is absent, not a valid image (e.g. PDF), or invalid base64
        - Gemini client is unconfigured or the Vision call fails
        """
        try:
            if not photo_url or not str(photo_url).strip() or not self.client or not categories:
                return None

            if sensitive or identity_hiding:
                return None
            if text:
                if has_bribery_signal(text):
                    return None
                if assess_sensitivity(
                    text,
                    category_sensitive=bool(sensitive),
                    intake_sensitive=bool(identity_hiding),
                ).get("triggered"):
                    return None

            from storage import decode_media_payload
            img_bytes, real_mime, _ = decode_media_payload(photo_url)
            if not real_mime.startswith("image/") or not img_bytes:
                return None

            safe_cats = [
                c for c in categories
                if not c.get("sensitive") and not c.get("identity_hiding")
            ]
            if not safe_cats:
                return None

            category_context = "\n".join([
                f"- ID: {c['category_id']}, Category: {c['category']}, Subcategory: {c['subcategory']}"
                for c in safe_cats[:30]
            ])

            from google.genai import types
            image_part = types.Part.from_bytes(data=img_bytes, mime_type=real_mime)
            vision_prompt = f"""You are assisting Nanded District civic grievance intake.
Inspect this attached citizen photo ONLY to suggest a best matching official grievance category hint for the citizen to review and confirm manually.
If the image is unclear or does not clearly depict a civic grievance category, return null.

Official non-sensitive categories:
{category_context}

Return ONLY valid JSON:
{{
  "category_id": "Matching category_id (e.g. C001) or null",
  "reason": "Brief 1-sentence reason explaining what is visible in the photo"
}}"""

            gw = get_llm_gateway()
            gw_res = gw.generate_text(
                contents=[image_part, vision_prompt],
                purpose="intake_vision_category_hint",
                primary_model=self.model_name,
                client_override=self.client,
                expect_json=True,
                use_cache=False,
            )
            if not gw_res.ok or not isinstance(gw_res.parsed_json, dict):
                return None

            cid = str(gw_res.parsed_json.get("category_id") or "").strip()
            if not cid:
                return None

            matched_cat = next((c for c in safe_cats if c.get("category_id") == cid), None)
            if not matched_cat:
                return None

            reason = str(
                gw_res.parsed_json.get("reason")
                or f"Photo appears to show {matched_cat['category']} ({matched_cat['subcategory']})."
            ).strip()
            return {
                "photo_category_hint_id": matched_cat["category_id"],
                "photo_category_hint_name": f"{matched_cat['category']} - {matched_cat['subcategory']}",
                "photo_category_hint_reason": reason[:200],
            }
        except Exception:
            return None

    def _attach_photo_hint(
        self,
        res: Dict[str, Any],
        photo_url: Optional[str],
        categories: List[Dict[str, Any]],
        raw_input: str,
        sensitive: Optional[bool],
        identity_hiding: Optional[bool],
    ) -> Dict[str, Any]:
        is_sensitive = (
            bool(sensitive)
            or bool(identity_hiding)
            or bool(res.get("sensitive_flag"))
            or bool(res.get("identity_hiding_flag"))
        )
        hint = self.suggest_category_from_photo(
            photo_url=photo_url,
            categories=categories,
            text=raw_input or res.get("original_text") or res.get("description") or "",
            sensitive=is_sensitive,
            identity_hiding=bool(identity_hiding),
        )
        if hint and not is_sensitive:
            res["photo_category_hint_id"] = hint["photo_category_hint_id"]
            res["photo_category_hint_name"] = hint["photo_category_hint_name"]
            res["photo_category_hint_reason"] = hint["photo_category_hint_reason"]
        else:
            res.setdefault("photo_category_hint_id", None)
            res.setdefault("photo_category_hint_name", None)
            res.setdefault("photo_category_hint_reason", None)
        return res

    @trace_step(run_type="llm", name="IntakeAgent_Process")
    def process_intake(
        self,
        text: Optional[str] = None,
        audio_base64: Optional[str] = None,
        language_hint: Optional[str] = "auto",
        db: Optional[Session] = None,
        photo_url: Optional[str] = None,
        sensitive: Optional[bool] = None,
        identity_hiding: Optional[bool] = None,
    ) -> Dict[str, Any]:
        session = db or self.db
        categories = self.get_dynamic_categories(session) if session else []

        raw_input = (text or "").strip()
        has_audio = bool(audio_base64 and len(str(audio_base64).strip()) > 50)
        has_photo = bool(photo_url and str(photo_url).strip())
        fallback_reason: Optional[str] = None

        if has_photo and not raw_input and not has_audio:
            lang_norm = str(language_hint or "en").lower()
            if lang_norm not in ("en", "hi", "mr"):
                lang_norm = "en"
            photo_only_res: Dict[str, Any] = {
                "description": "",
                "original_text": "",
                "translation_note": None,
                "category_id_suggestion": None,
                "category_name_suggestion": None,
                "broad_location_taluka": None,
                "broad_location_locality": None,
                "urgency": "MEDIUM",
                "missing_details": [],
                "detected_language": lang_norm,
                "ai_confidence": 0.90,
                "sensitive_flag": bool(sensitive),
                "identity_hiding_flag": bool(identity_hiding),
                "_fallback_reason": None,
            }
            return self._attach_photo_hint(
                photo_only_res,
                photo_url=photo_url,
                categories=categories,
                raw_input="",
                sensitive=sensitive,
                identity_hiding=identity_hiding,
            )

        # If Gemini client is configured, route through centralized LLM Gateway
        if self.client and (raw_input or has_audio):
            try:
                from google.genai import types

                category_context = "\n".join([
                    f"- ID: {c['category_id']}, Category: {c['category']}, Subcategory: {c['subcategory']}, Sensitive: {c['sensitive']}, IdentityHiding: {c['identity_hiding']}"
                    for c in categories[:30]
                ])

                contents = []
                audio_detected = False

                if has_audio:
                    try:
                        b64_str = str(audio_base64).strip()
                        mime_type = "audio/webm"
                        if "," in b64_str:
                            header, b64_clean = b64_str.split(",", 1)
                            m = re.search(r"data:([^;]+);base64", header)
                            if m:
                                mime_type = m.group(1)
                        else:
                            b64_clean = b64_str

                        audio_bytes = base64.b64decode(b64_clean)
                        if len(audio_bytes) > 200:
                            audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)
                            contents.append(audio_part)
                            audio_detected = True
                    except Exception as audio_err:
                        print(f"[IntakeAgent] Error decoding audio bytes: {audio_err}")

                if audio_detected:
                    prompt = f"""You are the District Grievance AI Intake Officer for Nanded District, Maharashtra.
The citizen recorded a VOICE message with their public grievance in Marathi, Hindi, or English.
{f'Accompanying citizen text or notes: "{raw_input}"' if raw_input else ''}

Official dynamic category choices from the district database:
{category_context}

Perform the following:
1. Listen carefully to the voice recording and TRANSCRIBE the spoken speech VERBATIM in its original language (Devanagari Marathi/Hindi, or English) into "original_text".
2. Accurately detect if the spoken language is Marathi ('mr'), Hindi ('hi'), or English ('en').
3. ALWAYS translate and normalize the spoken complaint into a clear, professional ENGLISH description ("description") for government administrative officers, while preserving all facts, locations, and urgency. Do not include the complainant's own personal name if the complaint is sensitive or anonymous.
4. Identify the Taluka and locality if explicitly mentioned (e.g. Nanded, Mukhed, Degloor, Biloli, Kandhar, Bhokar, Loha, Hadgaon, Kinwat, Mudkhed, Ardhapur, etc.). DO NOT default or guess "broad_location_taluka" to "Nanded" if no taluka was stated — set "broad_location_taluka": null and include "Taluka name" in "missing_details".
5. Check if key details are missing (e.g. taluka, landmark, exact pole/house number, road name).
6. Pick the best matching category_id from the official choices.

Return ONLY a valid JSON object:
{{
  "original_text": "Verbatim transcription of the citizen's voice in Marathi/Hindi/English",
  "description": "Clear professional ENGLISH translation and summary for internal district officers",
  "translation_note": "Spoken audio transcribed and translated to English",
  "category_id_suggestion": "Best matching category_id (e.g. C001) or null",
  "category_name_suggestion": "Matching category and subcategory name",
  "broad_location_taluka": "Identified Taluka or null",
  "broad_location_locality": "Identified locality, village, or area or null",
  "urgency": "LOW" | "MEDIUM" | "HIGH" | "CRITICAL",
  "missing_details": ["list of key missing facts needed by field team, if any"],
  "detected_language": "mr" | "hi" | "en",
  "ai_confidence": 0.95,
  "sensitive_flag": false,
  "identity_hiding_flag": false
}}
"""
                else:
                    prompt = f"""You are the District Grievance AI Intake Officer for Nanded District.
The citizen provided this informal/colloquial complaint in Marathi, Hindi, or English:
"{raw_input}"

Here are the official dynamic category choices from the district database:
{category_context}

Perform the following:
1. Detect if the language is Marathi ('mr'), Hindi ('hi'), or English ('en').
2. ALWAYS translate and normalize the complaint into a clear, professional ENGLISH description for government administrative officers, while preserving all facts. Do not include the complainant's own personal name if the complaint is sensitive or anonymous.
3. Keep the verbatim original text as "original_text".
4. Identify Taluka and locality if explicitly mentioned (e.g. Nanded, Bhokar, Kandhar, Degloor, Mudkhed, Biloli, Kinwat, Mukhed, Loha, Ardhapur, etc.). DO NOT default or guess "broad_location_taluka" to "Nanded" if no taluka is stated — set "broad_location_taluka": null and include "Taluka name" in "missing_details".
5. Check if key details are missing (e.g. taluka, landmark, exact house/pole number, contact).
6. Pick the best matching category_id from the choices provided.

Return ONLY a valid JSON object with the following fields:
{{
  "original_text": "Verbatim original text from citizen",
  "description": "Clear professional ENGLISH translation and summary for internal district officers",
  "translation_note": "e.g. Translated from colloquial Marathi to English",
  "category_id_suggestion": "Best matching category_id (e.g. C001) or null",
  "category_name_suggestion": "Matching category and subcategory name",
  "broad_location_taluka": "Identified Taluka or null",
  "broad_location_locality": "Identified locality, village, or area or null",
  "urgency": "LOW" | "MEDIUM" | "HIGH" | "CRITICAL",
  "missing_details": ["list of key missing facts needed by field team, if any"],
  "detected_language": "mr" | "hi" | "en",
  "ai_confidence": 0.0 to 1.0,
  "sensitive_flag": true or false,
  "identity_hiding_flag": true or false
}}
"""
                contents.append(prompt)
                gw = get_llm_gateway()
                gw_res = gw.generate_text(
                    contents=contents if audio_detected else prompt,
                    purpose="intake_audio" if audio_detected else "intake_text",
                    primary_model=self.model_name,
                    client_override=self.client,
                    expect_json=True,
                    use_cache=not audio_detected,
                    audit_action="INTAKE_LLM_FALLBACK",
                )

                if gw_res.ok and gw_res.parsed_json:
                    parsed = dict(gw_res.parsed_json)
                    cid = parsed.get("category_id_suggestion")
                    if has_bribery_signal(raw_input) or has_bribery_signal(parsed.get("original_text")) or has_bribery_signal(parsed.get("description")):
                        corr_cat = resolve_corruption_category(categories)
                        if corr_cat:
                            cid = corr_cat["category_id"]
                            parsed["category_id_suggestion"] = cid
                            parsed["category_name_suggestion"] = f"{corr_cat['category']} - {corr_cat['subcategory']}"
                            parsed["sensitive_flag"] = True
                            parsed["identity_hiding_flag"] = True
                    if cid and session:
                        matched_cat = session.query(Category).filter(Category.category_id == cid).first()
                        if matched_cat:
                            parsed["sensitive_flag"] = bool(matched_cat.sensitive) or bool(parsed.get("sensitive_flag"))
                            parsed["identity_hiding_flag"] = bool(matched_cat.identity_hiding) or bool(parsed.get("identity_hiding_flag"))
                    if not parsed.get("original_text"):
                        parsed["original_text"] = raw_input or parsed.get("description") or ""
                    if not parsed.get("description"):
                        parsed["description"] = parsed["original_text"]
                    parsed["missing_details"] = parsed.get("missing_details") if isinstance(parsed.get("missing_details"), list) else []
                    combined_evidence_text = f"{raw_input or ''} {parsed.get('original_text') or ''}".lower()
                    raw_llm_taluka = parsed.get("broad_location_taluka")
                    if raw_llm_taluka and str(raw_llm_taluka).strip().lower() == "nanded":
                        if not any(m in combined_evidence_text for m in ("nanded", "नांदेड", "नांदेड़")):
                            parsed["broad_location_taluka"] = None
                    if not parsed.get("broad_location_taluka"):
                        parsed["broad_location_taluka"] = None
                        if not any("taluka" in str(m).lower() for m in parsed["missing_details"]):
                            parsed["missing_details"].append("Taluka name (e.g., Nanded, Mukhed, Degloor)")
                    from agents.priority_scorer import resolve_rule_based_urgency
                    parsed["urgency"] = resolve_rule_based_urgency(
                        complaint_text=raw_input or parsed.get("original_text"),
                        model_urgency=parsed.get("urgency"),
                        category_id=parsed.get("category_id_suggestion"),
                        sensitive=bool(parsed.get("sensitive_flag", False)),
                    )
                    parsed["detected_language"] = str(parsed.get("detected_language") or language_hint or "en").lower()
                    if parsed["detected_language"] == "auto":
                        parsed["detected_language"] = "en"
                    from agents.incident_extractor import detect_language
                    det_lang_rule = detect_language(raw_input or parsed.get("original_text") or "")
                    if parsed["detected_language"] == "en" and det_lang_rule in ("mr", "hi"):
                        parsed["detected_language"] = det_lang_rule
                    try:
                        parsed["ai_confidence"] = float(parsed.get("ai_confidence") if parsed.get("ai_confidence") is not None else 0.90)
                    except (TypeError, ValueError):
                        parsed["ai_confidence"] = 0.90
                    parsed["sensitive_flag"] = bool(parsed.get("sensitive_flag", False))
                    parsed["identity_hiding_flag"] = bool(parsed.get("identity_hiding_flag", False))
                    parsed["_model_used"] = gw_res.model_used
                    parsed["_fallback_reason"] = None
                    if parsed["original_text"]:
                        return self._attach_photo_hint(
                            parsed,
                            photo_url=photo_url,
                            categories=categories,
                            raw_input=raw_input,
                            sensitive=sensitive,
                            identity_hiding=identity_hiding,
                        )
                    fallback_reason = "empty_original_text_from_llm"
                else:
                    fallback_reason = gw_res.fallback_reason or "llm_gateway_fallback"
            except Exception as e:
                fallback_reason = f"intake_exception:{type(e).__name__}"
                print(f"[IntakeAgent] Gemini API call error: {e}. Falling back to dynamic rule & translation engine.")
        elif not self.client and (raw_input or has_audio):
            fallback_reason = "gemini_client_unconfigured"

        # If voice audio was submitted with no usable text transcript and Gemini could not transcribe it,
        # fail explicitly instead of returning canned sample text.
        if has_audio and not raw_input:
            raise ValueError("Voice could not be transcribed right now. Please check your microphone/browser speech support or type your complaint.")

        if not raw_input:
            raise ValueError("Complaint text is required for intake analysis.")

        # Robust Dynamic Multilingual Translator & Rule-Based Fallback
        res = self._heuristic_intake(raw_input, categories)
        res["_model_used"] = FALLBACK_MODEL_TAG
        res["_fallback_reason"] = fallback_reason or "rule_based_intake"
        return self._attach_photo_hint(
            res,
            photo_url=photo_url,
            categories=categories,
            raw_input=raw_input,
            sensitive=sensitive,
            identity_hiding=identity_hiding,
        )

    def _heuristic_intake(self, text: str, categories: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Deterministic canonical entity and category extraction engine.
        Leverages the verified incident_extractor for accurate multilingual understanding
        without hallucinating unrelated topics or prepending synthetic prefixes.
        """
        from agents.incident_extractor import extract_structured_incident
        inc = extract_structured_incident(text)

        # Match inc.category_id against actual DB categories
        matched_cat = None
        for cat in categories:
            if cat.get("category_id") == inc.category_id:
                matched_cat = cat
                break

        lowered = (text or "").lower()

        # Dynamic semantic token extraction + ported multilingual category keyword matching
        input_words = set(re.findall(r'\b[a-zA-Z\u0900-\u097F]{3,}\b', lowered))
        expanded = set(input_words)
        for w in list(input_words):
            if w.endswith('s'):
                expanded.add(w[:-1])
            if w.endswith('es'):
                expanded.add(w[:-2])
            if w.endswith('ed'):
                expanded.add(w[:-2])
            if w.endswith('ing'):
                expanded.add(w[:-3])
            if w in ('pothole', 'potholes'):
                expanded.update(['pothole', 'potholes'])
            if w in ('road', 'roads'):
                expanded.update(['road', 'roads'])
            if w in ('child', 'children'):
                expanded.update(['child', 'children'])
            if w in ('wire', 'wires'):
                expanded.update(['wire', 'wires'])
            if w in ('leak', 'leaks', 'leakage'):
                expanded.update(['leak', 'leakage', 'pipeline'])
            if w in ('supply', 'supplied', 'supplies'):
                expanded.add('supply')

        # Concept expansion across Marathi, Hindi, Romanized & English civic domains
        raw_text_val = text or ""
        is_footpath = any(w in lowered or w in raw_text_val for w in ("footpath", "sidewalk", "pavement", "पदपथ"))
        if is_footpath:
            expanded.update(["footpath", "sidewalk", "damage", "roads", "infrastructure"])
            expanded.discard("road")

        has_drain_word = any(w in lowered or w in raw_text_val for w in ("सांडपाणी", "गटार", "गटर", "नाली", "तुंब", "naali", "drain", "drainage", "sewage", "sewer", "waterlog"))
        has_water_word = (
            any(w in lowered or w in raw_text_val for w in ("पाणी", "पानी", "paani", "water"))
            and not has_drain_word
            and "सिंचन" not in raw_text_val
            and "irrigation" not in lowered
        )
        if has_water_word:
            expanded.add("water")

        domain_concepts = {
            # C001 / C002 Roads & Footpath
            "खड्डा": ["pothole", "potholes", "road", "roads"],
            "खड्डे": ["pothole", "potholes", "road", "roads"],
            "गड्ढ": ["pothole", "potholes", "road", "roads"],
            "रस्ता": ["road", "roads", "pothole"],
            "रस्त्या": ["road", "roads", "pothole"],
            "सड़क": ["road", "roads", "pothole"],
            "sadak": ["road", "roads"],
            # C003 / C004 / C005 Water Supply
            "पाईपलाईन": ["water", "pipeline", "leakage"],
            "पाइप": ["water", "pipeline", "leakage"],
            "pipeline": ["water", "pipeline", "leakage"],
            "leak": ["water", "pipeline", "leakage"],
            "leaking": ["water", "pipeline", "leakage"],
            "गळती": ["water", "pipeline", "leakage"],
            "फुटली": ["water", "pipeline", "leakage"],
            "अनियमित": ["water", "irregular", "supply"],
            "पाणीपुरवठा": ["water", "irregular", "supply"],
            "येत नाही": ["water", "irregular", "supply"],
            "contaminated": ["water", "quality", "concern"],
            "muddy": ["water", "quality", "concern"],
            "foul": ["water", "quality", "concern"],
            "दूषित": ["water", "quality", "concern"],
            # C006 / C007 Sanitation & Waste
            "कचरा गाडी": ["sanitation", "waste", "missed", "collection"],
            "घंटागाडी": ["sanitation", "waste", "missed", "collection"],
            "उचलायला": ["sanitation", "waste", "missed", "collection"],
            "missed": ["sanitation", "waste", "missed", "collection"],
            "कचरा": ["sanitation", "waste", "garbage"],
            "कचऱ्या": ["sanitation", "waste", "garbage"],
            "घाण": ["sanitation", "waste", "garbage"],
            "ढीग": ["open", "dumping", "waste", "litter"],
            "साचला": ["open", "dumping", "waste", "litter"],
            "dump": ["open", "dumping", "waste", "litter"],
            "pile": ["open", "dumping", "waste", "litter"],
            # C008 Drainage
            "सांडपाणी": ["blocked", "drainage", "flooding"],
            "गटार": ["blocked", "drainage", "flooding"],
            "गटर": ["blocked", "drainage", "flooding"],
            "नाली": ["blocked", "drainage", "flooding"],
            "तुंब": ["blocked", "drainage", "flooding"],
            "naali": ["blocked", "drainage", "flooding"],
            "jaam": ["blocked", "drainage", "flooding"],
            "drain": ["blocked", "drainage", "flooding"],
            "drainage": ["blocked", "drainage", "flooding"],
            "sewage": ["blocked", "drainage", "flooding"],
            # C009 / C010 Street Lighting & Exposed Wire
            "वीज": ["electricity", "lighting", "streetlight"],
            "विजेची": ["electricity", "electrical", "lighting"],
            "लाईट": ["electricity", "lighting", "streetlight"],
            "पथदिवे": ["electricity", "lighting", "streetlight"],
            "दिवा": ["electricity", "lighting", "streetlight"],
            "बिजली": ["electricity", "lighting", "streetlight"],
            "उघडी": ["exposed", "wire", "electrical", "hazard"],
            "ट्रान्सफॉर्मर": ["exposed", "wire", "electrical", "hazard"],
            "exposed": ["exposed", "wire", "electrical", "hazard"],
            "live wire": ["exposed", "wire", "electrical", "hazard"],
            # C011 / C012 / C030 Public Health
            "आरोग्य केंद्र": ["public", "health", "centre", "facility"],
            "औषधे": ["public", "health", "centre", "facility"],
            "उपचार": ["public", "health", "centre", "facility"],
            "doctor": ["public", "health", "centre", "facility"],
            "medicine": ["public", "health", "centre", "facility"],
            "दवाखाना": ["health", "centre", "facility"],
            "रुग्णालय": ["health", "hospital"],
            "स्वच्छतागृह": ["unsafe", "public", "sanitation", "condition", "health"],
            "शौचालय": ["unsafe", "public", "sanitation", "condition", "health"],
            "अस्वच्छता": ["unsafe", "public", "sanitation", "condition", "health"],
            "toilet": ["unsafe", "public", "sanitation", "condition", "health"],
            "गोपनीय": ["confidential", "medical", "access", "health"],
            "वैद्यकीय": ["confidential", "medical", "access", "health"],
            "maternity": ["confidential", "medical", "access", "health"],
            "confidential": ["confidential", "medical", "access", "health"],
            # C013 / C014 Revenue & Land Records
            "तहसील": ["revenue", "records", "delayed", "certificate"],
            "tehsil": ["revenue", "records", "delayed", "certificate"],
            "दाखला": ["revenue", "records", "delayed", "certificate"],
            "प्रमाणपत्र": ["revenue", "records", "delayed", "certificate"],
            "सातबारा": ["revenue", "land", "record", "correction"],
            "7/12": ["revenue", "land", "record", "correction"],
            "उताऱ्या": ["revenue", "land", "record", "correction"],
            "जमीन नोंदणी": ["revenue", "land", "record", "correction"],
            "talathi": ["revenue", "land", "record", "correction"],
            "mutation": ["revenue", "land", "record", "correction"],
            # C015 / C016 Rural & Municipal Civic
            "ग्रामपंचायत": ["rural", "civic", "gram", "panchayat"],
            "गावातील": ["rural", "civic", "gram", "panchayat"],
            "उद्यान": ["municipal", "civic", "public", "park", "maintenance"],
            "बगीचा": ["municipal", "civic", "public", "park", "maintenance"],
            "खेळणी": ["municipal", "civic", "public", "park", "maintenance"],
            "park": ["municipal", "civic", "public", "park", "maintenance"],
            # C017 / C018 Women & Child Welfare
            "मुल": ["child", "children", "welfare", "protection"],
            "मुले": ["child", "children", "welfare", "protection"],
            "बाळ": ["child", "children", "welfare", "protection"],
            "बाल": ["child", "children", "welfare", "protection"],
            "महिला": ["women", "woman", "welfare", "safety", "harassment"],
            "स्त्री": ["women", "woman", "welfare", "safety"],
            "गस्त": ["women", "safety", "harassment", "protection"],
            "stalking": ["women", "safety", "harassment", "welfare"],
            "सुरक्ष": ["safety", "protection"],
            "संरक्षण": ["protection", "safety"],
            # C019 Social Welfare
            "निवृत्तीवेतन": ["social", "welfare", "scheme", "delay"],
            "योजने": ["social", "welfare", "scheme", "delay"],
            "योजना": ["social", "welfare", "scheme", "delay"],
            "pension": ["social", "welfare", "scheme", "delay"],
            # C020 Education
            "शाळा": ["education", "government", "school", "infrastructure"],
            "शाळे": ["education", "government", "school", "infrastructure"],
            "वर्गखोली": ["education", "government", "school", "infrastructure"],
            # C021 Transport
            "बस स्थानक": ["transport", "bus", "stop", "public"],
            "बस थांब": ["transport", "bus", "stop", "public"],
            "प्रवाशांना": ["transport", "bus", "stop", "public"],
            # C022 / C023 Agriculture & Irrigation
            "शेती": ["agriculture", "agricultural", "extension"],
            "कृषी": ["agriculture", "agricultural", "extension"],
            "शेतकऱ्यां": ["agriculture", "agricultural", "extension"],
            "बियाणे": ["agriculture", "agricultural", "extension"],
            "खते": ["agriculture", "agricultural", "extension"],
            "crop": ["agriculture", "agricultural", "extension"],
            "seeds": ["agriculture", "agricultural", "extension"],
            "krishi": ["agriculture", "agricultural", "extension"],
            "सिंचन": ["agriculture", "irrigation", "support", "canal", "maintenance"],
            "कालवा": ["agriculture", "irrigation", "support", "canal", "maintenance"],
            "canal": ["agriculture", "irrigation", "support", "canal", "maintenance"],
            "irrigation": ["agriculture", "irrigation", "support", "canal", "maintenance"],
            # C024 Animal Husbandry
            "पशुवैद्यकीय": ["animal", "husbandry", "veterinary"],
            "कुत्र": ["animal", "husbandry", "veterinary"],
            "stray": ["animal", "husbandry", "veterinary"],
            # C025 Food & Civil Supplies
            "रेशन": ["food", "supplies", "ration", "shop"],
            "धान्य": ["food", "supplies", "ration", "shop"],
            # C026 Public Safety / Bribery
            "लाच": ["bribe", "bribery", "corruption", "safety"],
            "रिश्वत": ["bribe", "bribery", "corruption", "safety"],
            "घूस": ["bribe", "bribery", "corruption", "safety"],
            "भ्रष्टाचार": ["corruption", "bribe", "safety"],
            "rishwat": ["bribe", "bribery", "corruption", "safety"],
            "laach": ["bribe", "bribery", "corruption", "safety"],
            # C027 Disaster Management
            "वादळ": ["disaster", "management", "flooding", "storm", "damage"],
            "आपत्ती": ["disaster", "management", "flooding", "storm", "damage"],
            "storm": ["disaster", "management", "flooding", "storm", "damage"],
            "uprooted": ["disaster", "management", "flooding", "storm", "damage"],
            "flooded": ["disaster", "management", "flooding", "storm", "damage"],
        }
        for kw, en_tokens in domain_concepts.items():
            if kw == "वैद्यकीय" and "पशुवैद्यकीय" in raw_text_val:
                continue
            if kw in raw_text_val or kw in lowered:
                expanded.update(en_tokens)
        if re.search(r"(?<![\u0900-\u097F])तार(?![\u0900-\u097F])", raw_text_val):
            expanded.update(["exposed", "wire", "electrical", "hazard"])

        def _score_category(cat: Dict[str, Any]) -> float:
            cat_name = (cat.get('category') or '').lower()
            subcat_name = (cat.get('subcategory') or '').lower()

            stop_words = {'and', 'or', 'the', 'in', 'of', 'for', 'a', 'an', 'issue', 'concern', 'request', 'service'}
            subcat_tokens = {w for w in re.findall(r'\b[a-zA-Z]{3,}\b', subcat_name) if w not in stop_words}
            cat_tokens = {w for w in re.findall(r'\b[a-zA-Z]{3,}\b', cat_name) if w not in stop_words}

            score = 0.0
            score += len(expanded.intersection(subcat_tokens)) * 5.0
            score += len(expanded.intersection(cat_tokens)) * 2.5

            for phrase in [subcat_name, cat_name]:
                clean_phrase = phrase.replace('/', ' ').replace('-', ' ')
                parts = [p.strip() for p in clean_phrase.split() if len(p.strip()) > 3 and p.strip() not in stop_words]
                for i in range(len(parts) - 1):
                    if f'{parts[i]} {parts[i+1]}' in lowered:
                        score += 6.0

            is_cat_sensitive = str(cat.get('sensitive', '')).lower() in ('true', '1')
            if score > 0 and is_cat_sensitive:
                if any(w in lowered or w in expanded for w in ['safety', 'threat', 'protection', 'harassment', 'danger', 'hazard', 'exposed', 'abuse', 'urgent', 'confidential']):
                    score += 4.0

            return score

        if has_bribery_signal(text):
            corr_cat = resolve_corruption_category(categories)
            if corr_cat:
                matched_cat = corr_cat
        elif categories:
            scored_cats = [(c, _score_category(c)) for c in categories]
            scored_cats.sort(key=lambda x: x[1], reverse=True)
            best_scored_cat, best_score = scored_cats[0]
            inc_score = _score_category(matched_cat) if matched_cat else -1.0
            if best_score >= 5.0 and (not matched_cat or best_score > inc_score):
                matched_cat = best_scored_cat

        if not matched_cat:
            cat_lower = inc.category.lower()
            for cat in categories:
                c_name = (cat.get("category") or "").lower()
                if c_name in cat_lower or cat_lower in c_name:
                    matched_cat = cat
                    break

        if not matched_cat and categories:
            matched_cat = categories[0]

        is_bribery = has_bribery_signal(text)
        is_sensitive = (matched_cat.get("sensitive", False) if matched_cat else False) or is_bribery
        is_identity_hiding = (matched_cat.get("identity_hiding", False) if matched_cat else False) or is_bribery

        missing_details = []
        if not inc.taluka:
            missing_details.append("Taluka name (e.g., Nanded, Mukhed, Degloor)")
        if not inc.landmark and not inc.street_road:
            missing_details.append("Specific street, road, or prominent landmark")

        return {
            "original_text": text,
            "description": (
                f"Confidential {matched_cat['category']} ({matched_cat['subcategory']}) grievance reported for immediate human review."
                if is_bribery and matched_cat
                else inc.normalized_text
            ),
            "translation_note": f"Canonical extraction ({inc.language.upper()}) for district administration.",
            "category_id_suggestion": matched_cat["category_id"] if matched_cat else inc.category_id,
            "category_name_suggestion": f"{matched_cat['category']} - {matched_cat['subcategory']}" if matched_cat else inc.category,
            "broad_location_taluka": inc.taluka,
            "broad_location_locality": inc.locality or inc.street_road or "Main Ward Area",
            "district_suggestion": getattr(inc, "district", "Nanded") or "Nanded",
            "urgency": "CRITICAL" if is_bribery else inc.severity,
            "missing_details": missing_details,
            "detected_language": inc.language,
            "ai_confidence": 0.94,
            "sensitive_flag": is_sensitive,
            "identity_hiding_flag": is_identity_hiding
        }

    def cleanup_voice_transcript(self, transcript: str, language: Optional[str] = "mr") -> Dict[str, Any]:
        """
        Asks Gemini (GEMINI_MODEL) to fix only obvious speech-recognition word errors
        in the selected language without adding facts; on any failure returns the raw transcript.
        Never stores audio.
        """
        raw = (transcript or "").strip()
        lang = (language or "mr").strip().lower()
        if lang not in ("mr", "hi", "en"):
            lang = "mr"
        if not raw or not self.client:
            return {
                "cleaned_text": raw,
                "raw_transcript": raw,
                "language": lang,
                "used_ai": False,
            }

        lang_label = {"mr": "Marathi", "hi": "Hindi", "en": "English"}.get(lang, "Marathi")
        prompt = (
            f"You are cleaning a citizen voice-to-text grievance transcript in {lang_label}.\n"
            f"Fix ONLY obvious automatic speech-recognition (ASR) spelling, spacing, or word-boundary errors in {lang_label}.\n"
            f"STRICT RULES:\n"
            f"- Keep the text in {lang_label} (same script/language). Do NOT translate.\n"
            f"- Do NOT add any facts, locations, names, numbers, or assumptions that are not in the transcript.\n"
            f"- Do NOT summarize or remove details.\n"
            f"- Return ONLY the corrected transcript text and nothing else.\n\n"
            f"Transcript:\n{raw}"
        )

        gw_res = get_llm_gateway().generate_text(
            contents=prompt,
            purpose="voice_cleanup",
            primary_model=self.model_name,
            client_override=self.client,
            audit_action="VOICE_CLEANUP_FALLBACK",
        )
        if gw_res.ok and gw_res.text:
            cleaned = gw_res.text.strip()
            if cleaned and len(cleaned) >= max(2, len(raw) // 4):
                return {
                    "cleaned_text": cleaned,
                    "raw_transcript": raw,
                    "language": lang,
                    "used_ai": True,
                }

        return {
            "cleaned_text": raw,
            "raw_transcript": raw,
            "language": lang,
            "used_ai": False,
        }
