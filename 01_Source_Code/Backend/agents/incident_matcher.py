"""
Advanced Multi-Stage Incident Matching Pipeline for Multilingual Grievances.
Implements independent validation stages:
  1. Complaint Normalization & Structured Extraction
  2. Candidate Incident Retrieval
  3. Multilingual Semantic Matching
  4. Location Validation (Landmark, Road, Locality, Taluka) - Strict Anti-False-Merge
  5. Category and Problem Type Validation - Strict Infrastructure Separation
  6. Temporal Validation - Active Incident Window
  7. Incident Detail & Consequence Correlation
  8. Cluster Consistency & Anti-Similarity-Chaining Validation
  9. Confidence Calculation & Decision (Automatic / Review / New)
"""

import sys
import os
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Tuple
from sqlalchemy.orm import Session

_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from models import LiveGrievance
from agents.incident_extractor import extract_structured_incident, StructuredIncident
from agents.multilingual_embedder import MultilingualEmbedder, get_shared_embedder

# Landmarks known to be in distinct geographic areas
DISTINCT_LOCALITY_LANDMARKS = {
    "Vishnupuri": {"vishnupuri", "nanded_university", "srtmu", "government_medical_college"},
    "Bahadarpura": {"bahadarpura"},
    "Station Area": {"railway_station", "station_road"},
    "CIDCO": {"cidco"},
    "Vazirabad": {"vazirabad"},
    "Taroda": {"taroda"}
}


def normalize_category_name(cat: Optional[str]) -> str:
    if not cat:
        return "Unknown"
    c = cat.lower()
    if "road" in c or "pothole" in c or "bridge" in c:
        return "Roads and Infrastructure"
    if "water" in c or "pipeline" in c:
        return "Water Supply"
    if "sanitat" in c or "waste" in c or "garbage" in c or "trash" in c:
        return "Sanitation and Waste"
    if "drain" in c or "flood" in c or "sewer" in c or "gutter" in c:
        return "Drainage and Flooding"
    if "light" in c or "electr" in c:
        return "Street Lighting and Electricity"
    if "child" in c or "women" in c or "harass" in c:
        return "Women and Child Welfare"
    if "animal" in c or "dog" in c:
        return "Animal Husbandry"
    if "admin" in c or "corrupt" in c or "record" in c:
        return "District Coordination"
    return cat.strip().title()


class IncidentMatchingPipeline:
    """
    High-precision incident clustering engine.
    Designed to achieve >= 96% precision on multilingual civic grievance matching.
    """

    # Configurable Thresholds
    HIGH_CONFIDENCE_THRESHOLD   = 0.78   # Automatic cluster merge
    MEDIUM_CONFIDENCE_THRESHOLD = 0.55   # Flag for human officer review
    TEMPORAL_WINDOW_HOURS       = 72.0   # Active incident matching window (72 hours)
    MAX_CANDIDATE_TICKETS       = 50     # Max candidate pool size

    def __init__(self, embedder: Optional[MultilingualEmbedder] = None):
        self.embedder = embedder or get_shared_embedder()

    # ── Stage 1: Extraction & Normalization ───────────────────────────────────
    def extract_incident(
        self,
        text: str,
        language_hint: Optional[str] = None,
        normalized_hint: Optional[str] = None,
        category_hint: Optional[str] = None
    ) -> StructuredIncident:
        return extract_structured_incident(
            raw_text=text,
            language_hint=language_hint,
            normalized_hint=normalized_hint,
            category_hint=category_hint
        )

    # ── Stage 2: Candidate Retrieval ─────────────────────────────────────────
    def retrieve_candidates(
        self,
        incident: StructuredIncident,
        db: Session,
        cutoff_hours: Optional[float] = None
    ) -> List[LiveGrievance]:
        """
        Retrieves candidate active grievances within the same Taluka and temporal window.
        Filters out already closed/resolved records older than cutoff window.
        """
        if not incident.taluka or str(incident.taluka).strip().lower() in ("unspecified", "unknown", "none", "null"):
            return []

        hours = cutoff_hours or self.TEMPORAL_WINDOW_HOURS
        cutoff_str = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")

        query = (
            db.query(LiveGrievance)
            .filter(
                LiveGrievance.broad_location_taluka.ilike(f"%{incident.taluka}%"),
                LiveGrievance.status.in_([
                    "In Progress", "Open", "Assigned", "Pending Review",
                    "Reopened - Dispute Under Review",
                    "Resolved - awaiting citizen confirmation", "Proposed Resolved"
                ]),
                LiveGrievance.sensitive.isnot(True),
                LiveGrievance.identity_hiding.isnot(True),
                LiveGrievance.submission_date >= cutoff_str
            )
            .order_by(LiveGrievance.submission_date.desc())
            .limit(self.MAX_CANDIDATE_TICKETS)
        )
        candidates = query.all()
        return [
            c for c in candidates
            if not getattr(c, "sensitive", False) and not getattr(c, "identity_hiding", False)
        ]

    # ── Stage 3: Category & Problem Type Compatibility ────────────────────────
    def validate_category_and_problem(
        self,
        new_inc: StructuredIncident,
        cand_inc: StructuredIncident
    ) -> Tuple[bool, bool, float]:
        """
        Validates if category and problem types are compatible.
        Hard Rule: Unrelated categories (e.g. Water vs Streetlights, Animal vs Roads) MUST NOT merge.
        Returns: (category_compatible, problem_type_compatible, score)
        """
        cat_a = normalize_category_name(new_inc.category)
        cat_b = normalize_category_name(cand_inc.category)

        cat_match = (cat_a == cat_b) or (
            new_inc.category_id and cand_inc.category_id and new_inc.category_id == cand_inc.category_id
        )
        prob_match = (new_inc.problem_type == cand_inc.problem_type)

        if cat_match and prob_match:
            score = 1.0
        elif cat_match:
            # Same category, e.g. Roads (Pothole vs Broken Road)
            score = 0.75
        else:
            # Different categories completely (e.g. Roads vs Electricity or Water)
            score = 0.0

        return cat_match, prob_match, score

    # ── Stage 4: Location Validation (Strict Anti-False-Merge) ─────────────────
    def validate_location(
        self,
        new_inc: StructuredIncident,
        cand_inc: StructuredIncident
    ) -> Tuple[float, bool, bool, str]:
        """
        Validates geographical and landmark alignment.
        Critical Safeguards:
          1. Contradictory landmarks (Hospital vs Railway Station) -> REJECT
          2. Contradictory localities (Vishnupuri vs Nanded Station Area) -> REJECT
          3. Taluka-only without any street/landmark/locality -> Cannot auto-merge entire taluka!
        Returns: (location_score, landmark_match, is_conflict, explanation)
        """
        # Taluka must be known and must match
        t_a = (new_inc.taluka or "").strip().lower()
        t_b = (cand_inc.taluka or "").strip().lower()
        if not t_a or not t_b or t_a == "unspecified" or t_b == "unspecified" or t_a != t_b:
            return 0.0, False, True, "Different or missing talukas"

        lm_a = new_inc.landmark
        lm_b = cand_inc.landmark
        loc_a = new_inc.locality
        loc_b = cand_inc.locality
        road_a = new_inc.street_road
        road_b = cand_inc.street_road

        # 1. Check Landmark Conflict
        if lm_a and lm_b and lm_a != lm_b:
            expl = f"Contradictory landmarks: {lm_a.replace('_', ' ').title()} vs {lm_b.replace('_', ' ').title()}"
            return 0.0, False, True, expl

        # 2. Check Locality Conflict
        if loc_a and loc_b and loc_a != loc_b:
            expl = f"Contradictory localities: {loc_a} vs {loc_b}"
            return 0.0, False, True, expl

        # 3. Check Cross-Locality vs Landmark Conflict (e.g. Vishnupuri vs Railway Station)
        if loc_a == "Vishnupuri" and lm_b == "railway_station":
            return 0.0, False, True, "Vishnupuri locality conflicts with Railway Station landmark"
        if loc_b == "Vishnupuri" and lm_a == "railway_station":
            return 0.0, False, True, "Vishnupuri locality conflicts with Railway Station landmark"

        # 4. Check Road Conflict (if both specify different roads)
        if road_a and road_b and road_a != road_b:
            return 0.10, False, True, f"Different roads: {road_a} vs {road_b}"

        # 5. Positive Matches
        landmark_match = bool(lm_a and lm_b and lm_a == lm_b)
        locality_match = bool(loc_a and loc_b and loc_a == loc_b)
        road_match = bool(road_a and road_b and road_a == road_b)

        if landmark_match and (road_match or not road_a or not road_b):
            return 1.0, True, False, f"Exact landmark match: {lm_a.replace('_', ' ').title()}"
        elif landmark_match:
            return 0.90, True, False, f"Same landmark: {lm_a.replace('_', ' ').title()}"
        elif locality_match and road_match:
            return 0.85, False, False, f"Exact locality ({loc_a}) and road ({road_a}) match"
        elif locality_match:
            return 0.75, False, False, f"Same locality: {loc_a}"
        elif road_match:
            return 0.75, False, False, f"Same road: {road_a}"
        elif lm_a or lm_b or road_a or road_b or loc_a or loc_b:
            # One specifies road/landmark/locality, other is general area in same taluka
            return 0.50, False, False, "One complaint specifies road/locality, other is general area in same taluka"
        else:
            # Neither has landmark, locality, or road -> ENTIRE TALUKA ONLY
            # Hard Rule: Do not treat the entire taluka as the same incident!
            return 0.20, False, False, "Entire taluka only (no street, landmark or locality provided)"

    # ── Stage 5: Temporal Validation ──────────────────────────────────────────
    def validate_temporal(
        self,
        new_timestamp_str: str,
        cand_timestamp_str: str
    ) -> float:
        """
        Validates temporal proximity within active reporting window.
        Complaints > 72 hours apart are considered separate/recurring incidents.
        """
        try:
            dt_new = datetime.strptime(new_timestamp_str.split(".")[0], "%Y-%m-%d %H:%M:%S")
            dt_cand = datetime.strptime(cand_timestamp_str.split(".")[0], "%Y-%m-%d %H:%M:%S")
            diff_hours = abs((dt_new - dt_cand).total_seconds()) / 3600.0

            if diff_hours <= 12.0:
                return 1.0
            elif diff_hours <= 24.0:
                return 0.90
            elif diff_hours <= 48.0:
                return 0.75
            elif diff_hours <= self.TEMPORAL_WINDOW_HOURS:
                return 0.50
            else:
                # Beyond active temporal window -> treated as separate/recurring incident
                return 0.0
        except Exception:
            return 0.50

    # ── Stage 6: Incident Detail & Consequence Comparison ─────────────────────
    def compare_incident_details(
        self,
        new_inc: StructuredIncident,
        cand_inc: StructuredIncident
    ) -> float:
        """
        Compares specific incident attributes (e.g. slipping, waterlogging, damage).
        Supports consequence-cause correlation.
        """
        attrs_a = set(new_inc.incident_attributes)
        attrs_b = set(cand_inc.incident_attributes)

        if not attrs_a and not attrs_b:
            return 0.50

        intersection = len(attrs_a & attrs_b)
        union = len(attrs_a | attrs_b)
        jaccard = intersection / max(1, union)

        # Consequence correlation: e.g. slipping / vehicle damage caused by pothole
        has_cause_consequence = (
            ("two_wheeler_slipping" in (attrs_a | attrs_b) or "vehicle_damage" in (attrs_a | attrs_b)) and
            (new_inc.problem_subtype == "pothole" or cand_inc.problem_subtype == "pothole")
        )

        score = max(jaccard, 0.75 if has_cause_consequence else 0.40)
        return round(float(score), 4)

    # ── Stage 7: Cluster Consistency (Anti-Chaining) ──────────────────────────
    def validate_cluster_consistency(
        self,
        new_inc: StructuredIncident,
        cluster_tickets: List[LiveGrievance]
    ) -> Tuple[float, Optional[str]]:
        """
        Validates candidate against the entire cluster rather than a single peripheral ticket.
        Prevents similarity chaining from corrupting cluster identity.
        """
        if not cluster_tickets:
            return 1.0, None

        rep_ticket = cluster_tickets[0]
        rep_inc = extract_structured_incident(
            raw_text=rep_ticket.complaint_text,
            language_hint=None,
            normalized_hint=rep_ticket.ai_summary,
            category_hint=rep_ticket.category_id
        )

        # Contradicts cluster representative landmark
        if rep_inc.landmark and new_inc.landmark and rep_inc.landmark != new_inc.landmark:
            return 0.0, f"Contradicts cluster representative landmark ({rep_inc.landmark})"

        # Contradicts cluster representative category
        if rep_inc.category_id != new_inc.category_id:
            return 0.0, f"Contradicts cluster representative category ({rep_inc.category})"

        # Compare semantic similarity against representative incident description
        sim = self.embedder.compute_similarity(new_inc.normalized_text, rep_inc.normalized_text)
        return sim, rep_ticket.grievance_id

    # ── Full Multi-Stage Matching Pipeline ────────────────────────────────────
    def match_grievance(
        self,
        complaint_text: str,
        taluka: str,
        db: Session,
        category_id: Optional[str] = None,
        normalized_hint: Optional[str] = None,
        submission_time: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes the full multi-stage matching pipeline.
        Returns a structured explainable decision with evidence and confidence.
        """
        now_str = submission_time or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Step 1: Structured Extraction
        new_inc = self.extract_incident(
            text=complaint_text,
            normalized_hint=normalized_hint,
            category_hint=category_id
        )
        if (
            taluka
            and str(taluka).strip().lower() not in ("", "unspecified", "unknown", "none", "null")
            and not new_inc.taluka
        ):
            new_inc.taluka = str(taluka).strip()

        # Phase C.1: If the NEW ticket's category is sensitive or identity_hiding, skip matching
        target_cat_id = category_id or getattr(new_inc, "category_id", None)
        if target_cat_id and db:
            try:
                from models import Category
                cat_row = db.query(Category).filter(Category.category_id == target_cat_id).first()
                if cat_row and (cat_row.sensitive or cat_row.identity_hiding):
                    return {
                        "decision": "NEW",
                        "decision_type": "NEW_INCIDENT",
                        "incident_group_id": None,
                        "confidence": 0.0,
                        "matched_grievance_id": None,
                        "evidence": {
                            "candidates_scanned": 0,
                            "reason": "sensitive: never clustered"
                        },
                        "reason": "sensitive: never clustered",
                        "structured_incident": new_inc.model_dump()
                    }
            except Exception as e:
                pass

        # Step 2: Retrieve Candidates
        candidates = self.retrieve_candidates(new_inc, db)
        if not candidates:
            return {
                "decision": "NEW",
                "decision_type": "NEW_INCIDENT",
                "incident_group_id": None,
                "confidence": 0.0,
                "matched_grievance_id": None,
                "evidence": {
                    "candidates_scanned": 0,
                    "semantic_similarity": 0.0,
                    "category_compatible": False,
                    "problem_type_compatible": False,
                    "landmark_match": False,
                    "landmark_conflict": False,
                    "location_score": 0.0,
                    "temporal_compatibility": 0.0,
                    "details_overlap": 0.0,
                    "cluster_consistency": 0.0
                },
                "reason": f"No active candidate grievances found in {new_inc.taluka} within {int(self.TEMPORAL_WINDOW_HOURS)}h.",
                "structured_incident": new_inc.model_dump()
            }

        # Step 2b: Batch-load existing cluster members in ONE query to eliminate N+1 queries in Stage 8
        group_ids = list({
            getattr(cand, "incident_group_id", None)
            for cand in candidates
            if getattr(cand, "incident_group_id", None)
        })
        members_by_group: Dict[str, List[LiveGrievance]] = {}
        if group_ids and hasattr(db, "query"):
            try:
                grouped_rows = (
                    db.query(LiveGrievance)
                    .filter(
                        LiveGrievance.incident_group_id.in_(group_ids),
                        LiveGrievance.sensitive.isnot(True),
                        LiveGrievance.identity_hiding.isnot(True),
                    )
                    .order_by(LiveGrievance.submission_date.asc())
                    .all()
                )
                for row in grouped_rows:
                    gid = getattr(row, "incident_group_id", None)
                    if gid and gid in group_ids and not getattr(row, "sensitive", False) and not getattr(row, "identity_hiding", False):
                        members_by_group.setdefault(gid, []).append(row)
            except Exception:
                members_by_group = {}

        best_confidence = 0.0
        best_candidate: Optional[LiveGrievance] = None
        best_evidence: Dict[str, Any] = {}
        best_reason = ""

        for cand in candidates:
            cand_inc = self.extract_incident(
                text=cand.complaint_text,
                normalized_hint=cand.ai_summary,
                category_hint=cand.category_id
            )
            if not cand_inc.taluka and getattr(cand, "broad_location_taluka", None):
                cand_inc.taluka = cand.broad_location_taluka

            # Step 3: Category & Problem Type Validation
            cat_ok, prob_ok, cat_prob_score = self.validate_category_and_problem(new_inc, cand_inc)
            if not cat_ok:
                # Incompatible infrastructure categories (e.g. Water vs Electricity vs Road) -> HARD REJECT
                continue

            # Step 4: Location & Landmark Validation
            loc_score, lm_match, loc_conflict, loc_expl = self.validate_location(new_inc, cand_inc)
            if loc_conflict:
                # Contradictory physical location/landmark -> HARD REJECT
                continue
            road_match = bool(new_inc.street_road and cand_inc.street_road and new_inc.street_road == cand_inc.street_road)

            # Step 5: Multilingual Semantic Matching
            sem_norm = self.embedder.compute_similarity(new_inc.normalized_text, cand_inc.normalized_text)
            sem_raw = self.embedder.compute_similarity(new_inc.raw_text, cand.complaint_text)
            semantic_score = max(sem_norm, sem_raw)

            # Step 6: Temporal Validation
            cand_time = cand.submission_date or now_str
            temp_score = self.validate_temporal(now_str, cand_time)
            if temp_score == 0.0:
                # Beyond active incident window -> separate recurring incident -> HARD REJECT
                continue

            # Step 7: Incident Detail Comparison
            detail_score = self.compare_incident_details(new_inc, cand_inc)

            # Step 8: Cluster Consistency Validation (if candidate is already grouped)
            cluster_consistency = 1.0
            if cand.incident_group_id:
                cluster_members = members_by_group.get(cand.incident_group_id, [])
                cc_score, rep_id = self.validate_cluster_consistency(new_inc, cluster_members)
                if cc_score == 0.0:
                    # Chaining violation detected -> HARD REJECT
                    continue
                cluster_consistency = cc_score

            # Step 9: Weighted Confidence Calculation
            composite_confidence = (
                (semantic_score * 0.35) +
                (loc_score * 0.30) +
                (cat_prob_score * 0.15) +
                (temp_score * 0.10) +
                (detail_score * 0.05) +
                (cluster_consistency * 0.05)
            )

            # Safeguard: If neither complaint has a specific landmark/street/locality (vague taluka only):
            # Cap confidence at 0.55 so two completely vague complaints across a whole taluka NEVER merge automatically!
            if loc_score <= 0.25:
                composite_confidence = min(composite_confidence, 0.55)

            # Boost if landmark is an exact match and semantic similarity is strong AND categories are compatible
            if lm_match and cat_ok and prob_ok:
                if semantic_score >= 0.70:
                    composite_confidence = max(composite_confidence, 0.88)
                elif semantic_score >= 0.55:
                    composite_confidence = max(composite_confidence, 0.82)
            elif road_match and cat_ok and prob_ok and semantic_score >= 0.70:
                composite_confidence = max(composite_confidence, 0.88)
            elif semantic_score >= 0.85 and loc_score >= 0.50 and cat_ok and prob_ok:
                composite_confidence = max(composite_confidence, 0.85)
            elif lm_match and cat_ok and semantic_score >= 0.75:
                composite_confidence = max(composite_confidence, 0.82)
            elif semantic_score >= 0.90 and loc_score >= 0.75 and cat_ok:
                composite_confidence = max(composite_confidence, 0.85)

            composite_confidence = round(float(min(1.0, max(0.0, composite_confidence))), 4)

            if composite_confidence > best_confidence:
                best_confidence = composite_confidence
                best_candidate = cand
                best_evidence = {
                    "candidates_scanned": len(candidates),
                    "matched_grievance_id": cand.grievance_id,
                    "target_incident_group": cand.incident_group_id or f"INC-{cand.grievance_id}",
                    "semantic_similarity": round(semantic_score, 4),
                    "category_compatible": cat_ok,
                    "problem_type_compatible": prob_ok,
                    "category_problem_score": round(cat_prob_score, 4),
                    "landmark_match": lm_match,
                    "location_conflict": loc_conflict,
                    "location_score": round(loc_score, 4),
                    "location_explanation": loc_expl,
                    "temporal_compatibility": round(temp_score, 4),
                    "details_overlap": round(detail_score, 4),
                    "cluster_consistency": round(cluster_consistency, 4)
                }
                best_reason = (
                    f"Matches {cand.grievance_id} with {int(composite_confidence*100)}% confidence: "
                    f"{new_inc.category} ({new_inc.problem_type}) in {new_inc.taluka}. {loc_expl}."
                )

        # Final Decision State:
        # HIGH CONFIDENCE (>= 0.82)   -> Automatic Grouping
        # MEDIUM CONFIDENCE (0.60 - 0.82) -> Officer Review (Potential Duplicate)
        # LOW CONFIDENCE (< 0.60)     -> New Incident
        if best_confidence >= self.HIGH_CONFIDENCE_THRESHOLD and best_candidate:
            target_group = best_candidate.incident_group_id or f"INC-{best_candidate.grievance_id}"

            # Link parent ticket if not already linked or changed
            if not best_candidate.incident_group_id or best_candidate.incident_group_id != target_group:
                best_candidate.incident_group_id = target_group
                best_candidate.suggested_incident_id = target_group
                try:
                    db.commit()
                    db.refresh(best_candidate)
                    try:
                        if hasattr(db, "add"):
                            from agents.audit_logger import AuditLogger
                            AuditLogger.log(
                                db=db,
                                actor="AI_SYSTEM",
                                grievance_id=best_candidate.grievance_id,
                                tool_action="INCIDENT_CLUSTER_EVALUATION",
                                policy_rule="MULTILINGUAL_MULTI_STAGE_INCIDENT_MATCH",
                                reasoning=f"Automatic merge assigned incident cluster group {target_group} (linked to duplicate complaint).",
                                confidence=round(float(best_confidence), 4),
                                risk_score=round(float(best_confidence), 4),
                                model="incident-matcher-v1",
                            )
                    except Exception as ae:
                        print(f"[IncidentMatcher] Audit logging note for parent ticket: {ae}")
                except Exception as e:
                    db.rollback()
                    print(f"[IncidentMatcher] Note on linking parent ticket: {e}")

            return {
                "decision": "MATCH",
                "decision_type": "AUTOMATIC_MERGE",
                "incident_group_id": target_group,
                "confidence": best_confidence,
                "matched_grievance_id": best_candidate.grievance_id,
                "evidence": best_evidence,
                "reason": best_reason,
                "structured_incident": new_inc.model_dump()
            }

        elif best_confidence >= self.MEDIUM_CONFIDENCE_THRESHOLD and best_candidate:
            suggested_group = best_candidate.incident_group_id or f"INC-{best_candidate.grievance_id}"
            return {
                "decision": "REVIEW",
                "decision_type": "OFFICER_REVIEW",
                "incident_group_id": None,
                "suggested_incident_id": suggested_group,
                "confidence": best_confidence,
                "matched_grievance_id": best_candidate.grievance_id,
                "evidence": best_evidence,
                "reason": f"Potential duplicate ({int(best_confidence*100)}% match) requires human review: {best_reason}",
                "structured_incident": new_inc.model_dump()
            }

        else:
            return {
                "decision": "NEW",
                "decision_type": "NEW_INCIDENT",
                "incident_group_id": None,
                "confidence": best_confidence,
                "matched_grievance_id": best_candidate.grievance_id if best_candidate else None,
                "evidence": best_evidence or {"semantic_similarity": best_confidence},
                "reason": "Distinct incident identified; does not match existing active incident clusters.",
                "structured_incident": new_inc.model_dump()
            }


def count_other_group_reporters(
    db: Optional[Session],
    incident_group_id: Optional[str],
    exclude_grievance_id: Optional[str] = None,
    exclude_user_id: Optional[str] = None,
    exclude_contact_hash: Optional[str] = None,
) -> int:
    """
    Return ONLY the integer count of other citizens in the same incident group.
    Never fetches or returns citizen names, contacts, or complaint text.
    Sensitive, identity-hiding, and spam-flagged tickets are always excluded.
    """
    if not db or not incident_group_id:
        return 0
    rows = (
        db.query(
            LiveGrievance.grievance_id,
            LiveGrievance.citizen_user_id,
            LiveGrievance.citizen_contact_hash,
        )
        .filter(
            (LiveGrievance.incident_group_id == incident_group_id)
            | (LiveGrievance.suggested_incident_id == incident_group_id),
            LiveGrievance.sensitive.isnot(True),
            LiveGrievance.identity_hiding.isnot(True),
            LiveGrievance.status != "Flagged - Spam Review",
            LiveGrievance.spam_flagged.isnot(True),
        )
        .all()
    )
    distinct_others = set()
    for gid, uid, chash in rows:
        if exclude_grievance_id and gid == exclude_grievance_id:
            continue
        if exclude_user_id and uid and uid == exclude_user_id:
            continue
        if exclude_contact_hash and chash and chash == exclude_contact_hash:
            continue
        reporter_key = uid or chash or gid
        if reporter_key:
            distinct_others.add(reporter_key)
    return len(distinct_others)
