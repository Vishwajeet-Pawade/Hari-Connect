import os
import sys
import json
import re
from typing import Dict, Any, List, Optional
from datetime import datetime
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from models import Category, Department, LiveGrievance, ChatSession
from .tracer import trace_step
from .rag_duplicate_agent import get_shared_rag_agent
from .sensitivity_guard import assess_sensitivity, has_bribery_signal, resolve_corruption_category
from .spam_guard import is_non_civic_message
from .incident_matcher import count_other_group_reporters
from .incident_extractor import extract_structured_incident, detect_language
from .gemini_config import get_gemini_model, get_gemini_candidate_models
from llm_gateway import get_llm_gateway

_DEFAULT_FALLBACK_CATEGORY: Dict[str, Any] = {
    "category_id": "C029",
    "category": "District Coordination",
    "subcategory": "General Civic Issue",
    "department_id": "D020",
    "department_name": "General Administration",
    "default_priority": "MEDIUM",
    "sla_days": 7,
    "sensitive": False,
    "identity_hiding": False,
}

_PLACEHOLDER_VALUES = {
    "", "null", "none", "unknown", "n/a", "na", "not specified", "unspecified",
    "district area", "main ward area", "specified area", "central area",
}

class ExtractedGrievance(BaseModel):
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    problem_type: Optional[str] = None
    description: Optional[str] = None
    original_text: Optional[str] = None
    taluka: Optional[str] = None
    locality: Optional[str] = None
    landmark: Optional[str] = None
    severity: str = "MEDIUM" # LOW, MEDIUM, HIGH, CRITICAL
    impact: Optional[str] = None
    missing_fields: List[str] = Field(default_factory=list)
    ready_for_submission: bool = False
    bot_reply: str = ""
    detected_language: str = "mr" # mr, hi, en

class ChatbotAgent:
    """
    Multilingual AI Citizen Chatbot for Complaint Registration:
    - Supports Marathi, Hindi, English, and mixed colloquial code-switching.
    - Intelligent questioning: asks ONLY for genuinely missing or ambiguous details.
    - Manages persistent conversation state across turns.
    - Checks for existing incident duplicates using RAG duplicate agent.
    - Generates a structured review card before final citizen confirmation.
    """

    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.model_name = get_gemini_model()
        self.rag_agent = get_shared_rag_agent()
        self._init_client()

    def _init_client(self):
        self.client = get_llm_gateway().get_client()

    def get_categories(self, db: Session) -> List[Dict[str, Any]]:
        cats = db.query(Category).all()
        return [
            {
                "category_id": c.category_id,
                "category": c.category,
                "subcategory": c.subcategory,
                "department_id": c.responsible_department_id,
                "department_name": c.responsible_department or "Designated Department",
                "default_priority": c.default_priority,
                "sla_days": c.sla_days,
                "sensitive": bool(c.sensitive),
                "identity_hiding": bool(c.identity_hiding),
            }
            for c in cats
        ]

    def get_or_create_session(self, session_id: str, language: str, db: Session) -> ChatSession:
        session = db.query(ChatSession).filter(ChatSession.session_id == session_id).first()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if not session:
            session = ChatSession(
                session_id=session_id,
                language=language or "mr",
                collected_data_json="{}",
                messages_json="[]",
                is_submitted=False,
                created_at=now_str,
                updated_at=now_str
            )
            db.add(session)
            db.commit()
            db.refresh(session)
        elif language and language != session.language:
            session.language = language
            session.updated_at = now_str
            db.commit()
            db.refresh(session)
        return session

    @trace_step(run_type="llm", name="ChatbotAgent_ProcessTurn")
    def process_turn(
        self,
        session_id: str,
        user_message: str,
        language: Optional[str],
        db: Session,
        citizen_profile: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Processes a single conversational turn:
        1. Loads accumulated session state and compact recent messages.
        2. Runs spam_guard non-civic check before any Gemini call.
        3. Prompts Gemini (or fallback) with accumulated state + new citizen message.
        4. Validates category, department, and severity against DB master data.
        5. Evaluates duplicate detection via RAG agent if problem + location are identified.
        6. Updates persistent session state in DB.
        7. Returns structured response with reply message, state, and optional review card.
        """
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        session = self.get_or_create_session(session_id, language or "mr", db)
        categories = self.get_categories(db)
        cat_map = {c["category_id"]: c for c in categories}
        cat_name_map = {c["category"].lower(): c for c in categories}

        # Parse existing collected state and message history
        try:
            current_state = json.loads(session.collected_data_json or "{}")
        except Exception:
            current_state = {}

        try:
            messages = json.loads(session.messages_json or "[]")
        except Exception:
            messages = []

        # Append incoming user message
        messages.append({
            "sender": "citizen",
            "text": user_message,
            "timestamp": now_str
        })

        # Compact message history for LLM (last 6 messages max)
        recent_history = messages[-6:]

        active_lang = language or session.language or "mr"

        # Pre-LLM non-civic guard via spam_guard (never invokes Gemini for off-topic chatter)
        extra_terms = {
            tok
            for c in categories
            for tok in re.findall(r"[a-z]{3,}", f"{c.get('category', '')} {c.get('subcategory', '')}".lower())
        }
        if is_non_civic_message(user_message, extra_civic_terms=extra_terms):
            has_devanagari = any("\u0900" <= ch <= "\u097F" for ch in (user_message or ""))
            if language and language.strip().lower() in ("mr", "hi", "en"):
                reply_lang = language.strip().lower()
            elif has_devanagari:
                reply_lang = detect_language(user_message)
            else:
                reply_lang = detect_language(user_message) or active_lang
            off_topic_replies = {
                "en": "I can only help with grievance-related questions.",
                "mr": "मी फक्त तक्रारीशी संबंधित प्रश्नांमध्येच मदत करू शकतो.",
                "hi": "मैं केवल शिकायत से संबंधित प्रश्नों में ही मदद कर सकता हूँ।",
            }
            refusal_text = off_topic_replies.get(reply_lang, off_topic_replies["en"])
            messages.append({
                "sender": "bot",
                "text": refusal_text,
                "timestamp": now_str,
                "is_ready": False,
                "review_card": None,
                "off_topic": True,
            })
            session.messages_json = json.dumps(messages[-20:], ensure_ascii=False)
            session.updated_at = now_str
            db.commit()
            return {
                "session_id": session_id,
                "reply_text": refusal_text,
                "language": reply_lang,
                "extracted_state": current_state,
                "missing_fields": ["grievance_details"],
                "ready_for_confirmation": False,
                "review_card": None,
                "potential_duplicate": None,
                "off_topic": True,
                "quick_replies": self._generate_quick_replies(reply_lang, False, [], current_state),
            }

        # AI Extraction & Dialogue generation
        extracted = self._generate_ai_turn(
            user_message=user_message,
            recent_history=recent_history,
            current_state=current_state,
            categories=categories,
            active_lang=active_lang,
            citizen_profile=citizen_profile
        )

        # Merge extracted state with accumulated state (skip null/placeholder values)
        merged_state = dict(current_state)
        for k in ["category_id", "category_name", "problem_type", "description", 
                  "taluka", "locality", "landmark", "severity", "impact"]:
            val = getattr(extracted, k, None)
            if val and str(val).strip() and str(val).strip().lower() not in _PLACEHOLDER_VALUES:
                merged_state[k] = str(val).strip()

        # Ensure original text accumulates or keeps verbatim
        if not merged_state.get("original_text"):
            merged_state["original_text"] = user_message
        else:
            if user_message not in merged_state["original_text"]:
                merged_state["original_text"] += " " + user_message

        # Ensure English description is always populated
        if not merged_state.get("description") or str(merged_state.get("description", "")).strip().lower() in _PLACEHOLDER_VALUES:
            inc_desc = extract_structured_incident(merged_state["original_text"])
            merged_state["description"] = inc_desc.normalized_text or merged_state["original_text"]

        # Priority safety check: bribery / corruption must map to sensitive category (never D020 fallback)
        if has_bribery_signal(merged_state.get("original_text")) or has_bribery_signal(user_message):
            corr_cat = resolve_corruption_category(categories)
            if corr_cat:
                merged_state["category_id"] = corr_cat["category_id"]

        # Validate category_id against DB
        cid = merged_state.get("category_id")
        if cid and cid in cat_map:
            merged_state["category_name"] = cat_map[cid]["category"]
            merged_state["department_id"] = cat_map[cid]["department_id"]
            merged_state["department_name"] = cat_map[cid]["department_name"]
            merged_state["sla_days"] = cat_map[cid]["sla_days"]
        else:
            # Try to match by category name or deterministic extractor before fallback
            cname = (merged_state.get("category_name") or "").lower()
            matched = cat_name_map.get(cname)
            if not matched:
                inc_cat = extract_structured_incident(merged_state["original_text"])
                if inc_cat.category_id in cat_map and inc_cat.category_id not in ("C028", "C029"):
                    matched = cat_map[inc_cat.category_id]
            if not matched:
                if not categories:
                    matched = dict(_DEFAULT_FALLBACK_CATEGORY)
                elif "pothole" in str(merged_state.get("problem_type", "")).lower() or "खड्डा" in merged_state["original_text"] or "road" in merged_state["original_text"].lower():
                    matched = cat_map.get("C001", categories[0])
                else:
                    matched = categories[0]
            merged_state["category_id"] = matched["category_id"]
            merged_state["category_name"] = matched["category"]
            merged_state["department_id"] = matched["department_id"]
            merged_state["department_name"] = matched["department_name"]
            merged_state["sla_days"] = matched["sla_days"]

        # Guard against Gemini silently guessing "Nanded" when the user never stated a taluka
        combined_text_lower = (merged_state.get("original_text") or user_message or "").lower()
        llm_taluka = str(merged_state.get("taluka") or "").strip()
        if llm_taluka.lower() == "nanded" and not any(m in combined_text_lower for m in ("nanded", "नांदेड", "नांदेड़")):
            if not current_state.get("taluka"):
                merged_state["taluka"] = ""

        # Clean placeholder location values strictly
        for loc_k in ("taluka", "locality", "landmark"):
            v = str(merged_state.get(loc_k) or "").strip()
            if v.lower() in _PLACEHOLDER_VALUES:
                merged_state[loc_k] = ""

        # Also run deterministic taluka/locality extraction as backup in case LLM skipped stated entities
        det_inc = extract_structured_incident(merged_state.get("original_text") or user_message)
        if not merged_state.get("taluka") and det_inc.taluka:
            merged_state["taluka"] = det_inc.taluka
        if not merged_state.get("locality") and (det_inc.locality or det_inc.street_road):
            merged_state["locality"] = det_inc.locality or det_inc.street_road

        # Track whether specific location (locality or landmark) AND taluka were explicitly provided
        has_specific_loc = bool(merged_state.get("locality") or merged_state.get("landmark"))
        has_taluka = bool(merged_state.get("taluka"))

        # Check required fields strictly before confirming readiness — NEVER silently default taluka to Nanded
        missing = []
        if not merged_state.get("problem_type") and not merged_state.get("description"):
            missing.append("problem_description")
        if not has_specific_loc:
            missing.append("specific_location_or_landmark")
        if not has_taluka:
            missing.append("taluka")

        # Ready for submission ONLY when problem AND specific location/landmark AND taluka are non-empty
        is_ready = (
            len(missing) == 0
            and bool(merged_state.get("problem_type") or merged_state.get("description"))
            and has_specific_loc
            and has_taluka
        )
        merged_state["ready_for_submission"] = is_ready
        merged_state["missing_fields"] = missing

        # Duplicate check integration (NEVER run or link if sensitivity safety net triggers or taluka unknown)
        duplicate_info = None
        if has_taluka and (merged_state.get("problem_type") or merged_state.get("description")):
            taluka_to_check = merged_state.get("taluka")
            text_to_check = merged_state.get("original_text") or user_message
            cat_id_now = merged_state.get("category_id")
            cat_row = db.query(Category).filter(Category.category_id == cat_id_now).first() if cat_id_now else None
            sens_check = assess_sensitivity(
                text=text_to_check,
                category_sensitive=bool(cat_row and cat_row.sensitive),
                intake_sensitive=False,
                intake_identity_hiding=False,
                similar_cases=[],
            )
            if not sens_check.get("triggered") and not (cat_row and cat_row.identity_hiding):
                try:
                    dup_match = self.rag_agent.match_grievance(
                        new_complaint=text_to_check,
                        taluka=taluka_to_check,
                        db=db,
                        category_id=cat_id_now,
                        normalized_text=merged_state.get("description")
                    )
                    if dup_match.get("decision") in ("MATCH", "REVIEW"):
                        group_id = dup_match.get("incident_group_id") or dup_match.get("suggested_incident_id")
                        if group_id:
                            merged_state["incident_group_id"] = group_id
                            other_count = count_other_group_reporters(db, group_id)
                            duplicate_info = {
                                "is_duplicate": True,
                                "incident_group_id": group_id,
                                "group_id": group_id,
                                "other_reporters_count": other_count,
                                "confidence": dup_match.get("confidence", 0.85),
                                "matched_ticket_id": dup_match.get("matched_grievance_id"),
                                "notice": self._get_duplicate_notice(active_lang, group_id, other_count)
                            }
                except Exception as e:
                    print(f"[ChatbotAgent] Duplicate check warning: {e}")

        # Build Review Card if ready (strictly grounded in citizen-stated + DB category facts)
        review_card = None
        if is_ready:
            eff_locality = (merged_state.get("locality") or merged_state.get("landmark") or "").strip()
            eff_taluka = (merged_state.get("taluka") or "").strip()
            review_card = {
                "problem": merged_state.get("problem_type") or "Civic Grievance",
                "description": merged_state.get("description") or merged_state.get("original_text") or user_message,
                "original_text": merged_state.get("original_text") or user_message,
                "location": f"{eff_locality}, {eff_taluka}" if eff_locality else eff_taluka,
                "taluka": eff_taluka,
                "locality": eff_locality,
                "landmark": merged_state.get("landmark") or "",
                "department": merged_state.get("department_name") or "Assigned Department",
                "department_id": merged_state.get("department_id") or "D001",
                "category": merged_state.get("category_name") or "General",
                "category_id": merged_state.get("category_id") or "C001",
                "severity": merged_state.get("severity") or "MEDIUM",
                "impact": merged_state.get("impact") or "",
                "sla_days": merged_state.get("sla_days", 7)
            }

        # Format bot reply: NEVER tell user to "check details below" if draft card is not ready
        bot_reply = (extracted.bot_reply or "").strip()
        if not is_ready:
            premature_phrases = ("खालील तपशील", "नीचे समीक्षा", "summary below", "below", "ready")
            missing_taluka_only = ("taluka" in missing and "specific_location_or_landmark" not in missing)
            asks_taluka = any(w in bot_reply.lower() for w in ("taluka", "तालुका", "तालुक्या", "taluk"))
            if not bot_reply or any(p in bot_reply.lower() for p in premature_phrases) or (missing_taluka_only and not asks_taluka):
                bot_reply = self._default_reply(active_lang, False, missing, merged_state)
        elif not bot_reply:
            bot_reply = self._default_reply(active_lang, is_ready, missing, merged_state)

        # If duplicate detected and not already noted in bot reply, append note
        if duplicate_info and duplicate_info["notice"] not in bot_reply:
            bot_reply += f"\n\nℹ️ {duplicate_info['notice']}"

        # If ready for submission, prompt citizen to attach photo & tag GPS (for non-sensitive issues) before confirming
        if is_ready:
            cat_id_final = merged_state.get("category_id")
            cat_final_row = db.query(Category).filter(Category.category_id == cat_id_final).first() if cat_id_final else None
            is_sens_final = bool(cat_final_row and (cat_final_row.sensitive or cat_final_row.identity_hiding)) or bool(
                assess_sensitivity(
                    text=merged_state.get("original_text") or user_message,
                    category_sensitive=bool(cat_final_row and cat_final_row.sensitive),
                ).get("triggered")
            )
            if is_sens_final:
                confirm_prompt = {
                    "mr": "\n\nआपल्या गोपनीय तक्रारीचा तपशील खालीलप्रमाणे तयार केला आहे. कृपया तपासा आणि नोंदणी करण्यासाठी 'Confirm & Register Grievance' वर क्लिक करा.",
                    "hi": "\n\nआपकी गोपनीय शिकायत का विवरण नीचे तैयार किया गया है। कृपया जांचें और दर्ज करने के लिए 'Confirm & Register Grievance' पर क्लिक करें।",
                    "en": "\n\nI have prepared your confidential summary card below. Please review it and click 'Confirm & Register Grievance' to submit."
                }.get(active_lang, "Please review your summary card below and click Confirm to submit.")
            else:
                confirm_prompt = {
                    "mr": "\n\nआपल्या तक्रारीचा तपशील खालीलप्रमाणे तयार केला आहे. शक्य असल्यास खालील 'Attach Photo Evidence' आणि 'Tag Live GPS' वापरून समस्येचा फोटो व GPS लोकेशन जोडा, आणि तक्रार नोंदवण्यासाठी 'Confirm & Register Grievance' वर क्लिक करा.",
                    "hi": "\n\nआपकी शिकायत का विवरण नीचे तैयार किया गया है। यदि संभव हो तो नीचे 'Attach Photo Evidence' और 'Tag Live GPS' से समस्या की फोटो और GPS लोकेशन जोड़ें, और दर्ज करने के लिए 'Confirm & Register Grievance' पर क्लिक करें।",
                    "en": "\n\nI have prepared your grievance summary card below. Please attach a photo of the issue and tag your live GPS location below if available, then click 'Confirm & Register Grievance' to officially register your complaint."
                }.get(active_lang, "Please attach photo/GPS if available and review your summary card below to confirm.")
            if confirm_prompt.strip() not in bot_reply:
                bot_reply += confirm_prompt

        # Append bot reply to messages history
        messages.append({
            "sender": "bot",
            "text": bot_reply,
            "timestamp": now_str,
            "is_ready": is_ready,
            "review_card": review_card
        })

        # Save session back to DB
        session.collected_data_json = json.dumps(merged_state, ensure_ascii=False)
        session.messages_json = json.dumps(messages[-20:], ensure_ascii=False) # store last 20 messages
        session.updated_at = now_str
        db.commit()

        # Generate quick replies suggestions based on state
        quick_replies = self._generate_quick_replies(active_lang, is_ready, missing, merged_state)

        return {
            "session_id": session_id,
            "reply_text": bot_reply,
            "language": active_lang,
            "extracted_state": merged_state,
            "missing_fields": missing,
            "ready_for_confirmation": is_ready,
            "review_card": review_card,
            "potential_duplicate": duplicate_info,
            "quick_replies": quick_replies
        }

    def _generate_ai_turn(
        self,
        user_message: str,
        recent_history: List[Dict[str, Any]],
        current_state: Dict[str, Any],
        categories: List[Dict[str, Any]],
        active_lang: str,
        citizen_profile: Optional[Dict[str, Any]]
    ) -> ExtractedGrievance:
        """Calls Gemini with strict schema for intelligent dialogue & extraction."""
        cat_context = "\n".join([
            f"- ID: {c['category_id']} | Category: {c['category']} | Subcategory: {c['subcategory']} | Dept: {c['department_name']} (ID: {c['department_id']})"
            for c in categories[:40]
        ])

        history_str = "\n".join([
            f"{'Citizen' if m['sender'] == 'citizen' else 'Assistant'}: {m['text']}"
            for m in recent_history
        ])

        state_str = json.dumps(current_state, ensure_ascii=False)

        prompt = f"""You are the District Public Grievance AI Assistant for Nanded District (Demo Prototype - not an official government service).
Your role is to converse politely with citizens in their chosen language ({active_lang}), understand their civic complaint, and extract structured grievance details.

Citizen active language preference: {active_lang} (mr = Marathi, hi = Hindi, en = English).
The citizen may use Marathi, Hindi, English, or mixed-language (e.g. "Hospital ke paas road pe khadda hai", "आमच्या area मध्ये पाणी leak होत आहे").
Maintain the citizen's active language ({active_lang}) in your bot_reply!

CRITICAL CONVERSATIONAL INTELLIGENCE RULES:
1. DO NOT ask rigid, robotic questions in a fixed sequence.
2. Analyze what the citizen has ALREADY told you in their message or previous state:
   - If they gave problem + location + landmark in one sentence, DO NOT ask "What is your complaint?" or "Where is it?".
   - Ask ONLY for genuinely missing or clarifying details (e.g., "हा खड्डा मुख्य रस्त्यावर आहे की अंतर्गत गल्लीत?", "जवळचा विशिष्ट लँडमार्क कोणता आहे?").
3. If all core facts (Problem type, Locality/Area, AND Taluka) are already clear, DO NOT ask further questions! Set "ready_for_submission": true and summarize warmly. If Taluka was NOT stated by the citizen, NEVER guess or default "taluka" to "Nanded": set "taluka": null, add "taluka" to "missing_fields", set "ready_for_submission": false, and ask the citizen which taluka it is in.
4. Keep bot_reply warm, empathetic, and concise (1 to 3 sentences maximum).
5. STRICT FACTUAL GROUNDING: NEVER invent ticket IDs (GRV-...), SLA due dates, inspection results, officer names, or locations not stated by the citizen. Only quote categories from OFFICIAL CATEGORIES MASTER DATA and facts explicitly provided in PREVIOUSLY ACCUMULATED STATE or LATEST CITIZEN MESSAGE.

OFFICIAL CATEGORIES MASTER DATA:
{cat_context}

PREVIOUSLY ACCUMULATED STATE:
{state_str}

RECENT CONVERSATION HISTORY:
{history_str}

LATEST CITIZEN MESSAGE:
"{user_message}"

Extract and reply strictly in valid JSON format matching this schema:
{{
  "category_id": "Valid category ID from choices (e.g. C001) or null",
  "category_name": "Official category name from choices",
  "problem_type": "Short problem summary (e.g. Pothole / खड्डा / Water leak)",
  "description": "Clear normalized professional ENGLISH translation and summary for administrative officers",
  "taluka": "Nanded, Mukhed, Degloor, Biloli, Kandhar, Bhokar, Loha, Hadgaon, Kinwat, Mudkhed, Ardhapur, etc.",
  "locality": "Village, ward, area, or street name (e.g. Vishnupuri, Station Road, Vazirabad)",
  "landmark": "Nearest landmark if mentioned (e.g. Government Hospital, Railway Station, Bus Stand)",
  "severity": "LOW" | "MEDIUM" | "HIGH" | "CRITICAL",
  "impact": "Specific safety or community impact",
  "missing_fields": ["list of genuinely missing essentials if any"],
  "ready_for_submission": true or false,
  "bot_reply": "Polite conversational reply to the citizen in {active_lang}",
  "detected_language": "mr" | "hi" | "en"
}}
"""
        # Call Gemini client through centralized LLM Gateway
        if self.client:
            gw_res = get_llm_gateway().generate_text(
                contents=prompt,
                purpose="chatbot_turn",
                primary_model=self.model_name,
                client_override=self.client,
                expect_json=True,
                use_cache=False,
                audit_action="CHATBOT_LLM_FALLBACK",
            )
            if gw_res.ok and gw_res.parsed_json:
                try:
                    return ExtractedGrievance(**gw_res.parsed_json)
                except Exception as parse_err:
                    print(f"[ChatbotAgent] Schema validation fallback: {parse_err}")

        # Deterministic fallback when Gemini is unreachable or invalid
        return self._heuristic_fallback(user_message, current_state, categories, active_lang)

    def _heuristic_fallback(
        self,
        user_message: str,
        current_state: Dict[str, Any],
        categories: List[Dict[str, Any]],
        active_lang: str
    ) -> ExtractedGrievance:
        """Deterministic multilingual rule-based fallback supporting MR/HI Devanagari & English."""
        inc = extract_structured_incident(user_message)
        text_lower = user_message.lower()

        # Category determination (bribery/corruption -> sensitive master category, never D020 fallback)
        matched_cat = None
        if inc.category_id not in ("C028", "C029"):
            matched_cat = next((c for c in categories if c["category_id"] == inc.category_id), None)

        problem = current_state.get("problem_type") or (inc.problem_type if inc.problem_type != "General Civic Issue" else "")
        fallback_cat = categories[0] if categories else dict(_DEFAULT_FALLBACK_CATEGORY)
        if has_bribery_signal(user_message):
            matched_cat = resolve_corruption_category(categories) or matched_cat
            problem = "Bribery & Corruption Concern"
        elif any(w in text_lower or w in user_message for w in ["खड्डा", "रस्ता", "गड्ढा", "road", "pothole", "डांबर"]):
            matched_cat = matched_cat or next((c for c in categories if c["category_id"] == "C001"), fallback_cat)
            problem = "Road Pothole / Damaged Road"
        elif any(w in text_lower or w in user_message for w in ["पाणी", "पानी", "water", "गळती", "leak"]):
            matched_cat = matched_cat or next((c for c in categories if "water" in c["category"].lower()), fallback_cat)
            problem = "Drinking Water Supply Issue"
        elif any(w in text_lower or w in user_message for w in ["कचरा", "garbage", "waste", "सफाई", "दुर्गंधी"]):
            matched_cat = matched_cat or next((c for c in categories if "waste" in c["category"].lower() or "sanitation" in c["category"].lower()), fallback_cat)
            problem = "Garbage Accumulation & Sanitation"
        elif any(w in text_lower or w in user_message for w in ["लाईट", "लाइट", "light", "दिवा", "पथदिवा", "विद्युत", "तार", "wire"]):
            matched_cat = matched_cat or next((c for c in categories if "light" in c["category"].lower() or "elec" in c["category"].lower()), fallback_cat)
            problem = "Streetlight / Electrical Issue"
        if not matched_cat:
            matched_cat = next((c for c in categories if c["category_id"] == inc.category_id), fallback_cat)
        if not problem:
            problem = inc.problem_type or "Civic Grievance"

        # Bilingual Taluka detection (English + Devanagari, no silent default)
        taluka_aliases = {
            "Nanded": ["nanded", "नांदेड", "नांदेड़"],
            "Mukhed": ["mukhed", "मुखेड"],
            "Degloor": ["degloor", "देगलूर", "देगलुर"],
            "Biloli": ["biloli", "बिलोली"],
            "Kandhar": ["kandhar", "कंधार"],
            "Bhokar": ["bhokar", "भोकर"],
            "Loha": ["loha", "लोहा"],
            "Hadgaon": ["hadgaon", "हदगाव", "हदगांव"],
            "Kinwat": ["kinwat", "किनवट"],
            "Mudkhed": ["mudkhed", "मुदखेड"],
            "Ardhapur": ["ardhapur", "अर्धापूर"],
            "Mahur": ["mahur", "माहूर"],
            "Naigaon": ["naigaon", "नायगाव"],
            "Dharmabad": ["dharmabad", "धर्माबाद"],
            "Umri": ["umri", "उमरी"],
            "Himayatnagar": ["himayatnagar", "हिमायतनगर"],
        }
        detected_taluka = current_state.get("taluka") or inc.taluka or ""
        if str(detected_taluka).strip().lower() in _PLACEHOLDER_VALUES:
            detected_taluka = ""
        for canonical_t, aliases in taluka_aliases.items():
            if any(
                (a in user_message) if any("\u0900" <= ch <= "\u097F" for ch in a)
                else bool(re.search(rf"\b{re.escape(a)}\b", text_lower))
                for a in aliases
            ):
                detected_taluka = canonical_t
                break

        # Bilingual Locality & Landmark detection (English + Devanagari)
        locality_aliases = {
            "Station Road": ["station road", "स्टेशन रोड", "स्टेशन रोडवर", "स्टेशन मार्ग"],
            "Vishnupuri": ["vishnupuri", "विष्णुपुरी", "विष्णुपुरीवर"],
            "Vazirabad": ["vazirabad", "वजीराबाद", "वज़ीराबाद"],
            "Shivaji Nagar": ["shivaji nagar", "शिवाजी नगर", "शिवाजीनगर"],
            "Shivaji Chowk": ["shivaji chowk", "शिवाजी चौक"],
            "Main Market": ["main market", "मुख्य बाजार", "बाजारपेठ"],
            "Gandhi Chowk": ["gandhi chowk", "गांधी चौक"],
            "Mahatma Phule Chowk": ["mahatma phule chowk", "महात्मा फुले चौक", "फुले चौक"],
            "Bus Stand": ["bus stand", "बस स्थानक", "बस स्टॉप", "बस स्टँड", "बस स्टैंड"],
            "Bahadarpura": ["bahadarpura", "बहादरपुरा"],
            "Taroda": ["taroda", "तरोडा"],
            "CIDCO": ["cidco", "सिडको"],
            "Government Hospital": ["government hospital", "civil hospital", "सरकारी दवाखाना", "सरकारी हॉस्पिटल", "अस्पताल"],
            "Railway Station": ["railway station", "रेल्वे स्टेशन", "रेलवे स्टेशन"],
        }
        detected_locality = current_state.get("locality") or inc.locality or inc.street_road
        detected_landmark = current_state.get("landmark") or inc.landmark
        for canonical_loc, aliases in locality_aliases.items():
            if any(a in text_lower or a in user_message for a in aliases):
                detected_locality = canonical_loc
                break

        has_location = bool(detected_locality or detected_landmark)
        has_taluka = bool(detected_taluka)
        missing_fields = []
        if not has_location:
            missing_fields.append("specific_location_or_landmark")
        if not has_taluka:
            missing_fields.append("taluka")
        ready = bool(problem and has_location and has_taluka)

        loc_hint = detected_locality or detected_landmark or ""
        if active_lang == "mr":
            if ready:
                bot_reply = "आपल्या तक्रारीची नोंद घेतली आहे. खालील तपशील तपासा."
            elif has_location and not has_taluka:
                bot_reply = f"कृपया सांगा, {loc_hint} कोणत्या तालुक्यात येते (उदा. नांदेड, मुखेड, देगलूर, भोकर, कंधार)?"
            elif not has_location and not has_taluka:
                bot_reply = "आपली तक्रार समजली. कृपया समस्येचे विशिष्ट ठिकाण/लँडमार्क आणि तालुका सांगा."
            else:
                bot_reply = "आपली तक्रार समजली. कृपया समस्येचे विशिष्ट ठिकाण, रस्ता किंवा जवळचा लँडमार्क सांगा."
        elif active_lang == "hi":
            if ready:
                bot_reply = "आपकी शिकायत का विवरण दर्ज कर लिया गया है। कृपया नीचे समीक्षा करें।"
            elif has_location and not has_taluka:
                bot_reply = f"कृपया बताएं कि {loc_hint} किस तालुका में आता है (जैसे नांदेड, मुखेड, देगलूर, भोकर, कंधार)?"
            elif not has_location and not has_taluka:
                bot_reply = "आपकी शिकायत समझ आ गई है। कृपया समस्या का विशिष्ट स्थान/लैंडमार्क और तालुका बताएं।"
            else:
                bot_reply = "आपकी शिकायत समझ आ गई है। कृपया समस्या का विशिष्ट स्थान, सड़क या नजदीकी लैंडमार्क बताएं।"
        else:
            if ready:
                bot_reply = "I have noted your complaint details. Please review the summary below."
            elif has_location and not has_taluka:
                bot_reply = f"Which taluka is {loc_hint} located in (e.g., Nanded, Mukhed, Degloor, Bhokar, Kandhar)?"
            elif not has_location and not has_taluka:
                bot_reply = "Please specify both the locality/landmark and the taluka for this issue."
            else:
                bot_reply = "Please mention the specific street, locality, or nearest landmark for this issue."

        desc_loc = ", ".join([p for p in (detected_locality or detected_landmark, detected_taluka) if p])
        return ExtractedGrievance(
            category_id=matched_cat["category_id"],
            category_name=matched_cat["category"],
            problem_type=problem,
            description=inc.normalized_text or (f"{problem} reported in {desc_loc}." if desc_loc else f"{problem} reported."),
            taluka=detected_taluka,
            locality=detected_locality,
            landmark=detected_landmark,
            severity=inc.severity or "MEDIUM",
            missing_fields=missing_fields,
            ready_for_submission=ready,
            bot_reply=bot_reply,
            detected_language=active_lang
        )

    def _default_reply(self, lang: str, is_ready: bool, missing: List[str], state: Dict[str, Any]) -> str:
        loc = state.get("locality") or state.get("taluka") or ""
        prob = state.get("problem_type") or "तक्रार"
        missing_loc = "specific_location_or_landmark" in (missing or [])
        missing_taluka = "taluka" in (missing or [])
        if lang == "mr":
            if is_ready:
                return f"धन्यवाद. {loc} येथील {prob} बाबत आपल्या तक्रारीचा सर्व आवश्यक तपशील प्राप्त झाला आहे."
            if not missing_loc and missing_taluka:
                return f"कृपया सांगा, {loc or 'हे ठिकाण'} कोणत्या तालुक्यात येते (उदा. नांदेड, मुखेड, देगलूर, भोकर, कंधार)?"
            if missing_loc and missing_taluka:
                return "आपली तक्रार समजली. कृपया समस्येचे अचूक ठिकाण/लँडमार्क आणि तालुका सांगा."
            return "आपली तक्रार समजली. कृपया समस्येचे अचूक ठिकाण किंवा जवळचा लँडमार्क सांगा."
        elif lang == "hi":
            if is_ready:
                return f"धन्यवाद। {loc} में {prob} के संबंध में आपकी शिकायत का आवश्यक विवरण प्राप्त हो गया है।"
            if not missing_loc and missing_taluka:
                return f"कृपया बताएं कि {loc or 'यह स्थान'} किस तालुका में आता है (जैसे नांदेड, मुखेड, देगलूर, भोकर, कंधार)?"
            if missing_loc and missing_taluka:
                return "आपकी समस्या समझ आ गई है। कृपया सटीक स्थान/लैंडमार्क और तालुका बताएं।"
            return "आपकी समस्या समझ आ गई है। कृपया सटीक स्थान या नजदीकी लैंडमार्क बताएं।"
        else:
            if is_ready:
                return f"Thank you. I have captured all necessary details for your complaint regarding {prob} at {loc}."
            if not missing_loc and missing_taluka:
                return f"Which taluka is {loc or 'this location'} located in (e.g., Nanded, Mukhed, Degloor, Bhokar, Kandhar)?"
            if missing_loc and missing_taluka:
                return "I understand your issue. Could you please specify the exact locality/landmark and taluka?"
            return "I understand your issue. Could you please specify the exact location or nearest landmark?"

    def _get_duplicate_notice(self, lang: str, group_id: str, other_count: int = 0) -> str:
        n = max(1, int(other_count or 1))
        if lang == "mr":
            return f"{n} इतर नागरिकांनीही हीच समस्या नोंदवली आहे; आपण एकाच समूहात आहात (Group ID: {group_id})."
        elif lang == "hi":
            return f"{n} अन्य नागरिकों ने भी यही समस्या दर्ज की है; आप एक ही समूह में हैं (Group ID: {group_id})।"
        else:
            plural = "citizen has" if n == 1 else "citizens have"
            return f"{n} other {plural} reported the same issue; you are in the same group (Group ID: {group_id})."

    def _generate_quick_replies(self, lang: str, is_ready: bool, missing: List[str], state: Dict[str, Any]) -> List[str]:
        if is_ready:
            if lang == "mr":
                return ["✅ तक्रार तपासा व नोंदवा", "✏️ स्थान बदला", "❌ रद्द करा"]
            elif lang == "hi":
                return ["✅ शिकायत दर्ज करें", "✏️ स्थान बदलें", "❌ रद्द करें"]
            else:
                return ["✅ Confirm & Submit", "✏️ Edit Details", "❌ Cancel"]

        if lang == "mr":
            return ["विष्णुपुरी, हॉस्पिटल जवळ", "स्टेशन रोड, मुख्य चौक", "नांदेड सिटी", "दुरुस्ती तातडीची आहे"]
        elif lang == "hi":
            return ["विष्णुपुरी, अस्पताल के पास", "स्टेशन रोड, मुख्य चौराहा", "नांदेड शहर", "मरम्मत तत्काल चाहिए"]
        else:
            return ["Near Government Hospital", "Station Road Market", "Urgent public safety risk", "Vishnupuri area"]

