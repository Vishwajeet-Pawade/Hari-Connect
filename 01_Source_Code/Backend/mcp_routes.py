"""
MCP API Routes — called by the TypeScript MCP server
These endpoints expose RAG search + duplicate detection + cluster reporting
so the MCP server never needs direct DB access.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import desc
from pydantic import BaseModel
from typing import Optional
import json
import uuid
import logging

from database import get_db
from models import LiveGrievance, User
from agents import get_shared_rag_agent
from auth import AuthPrincipal, require_roles, require_roles_or_mcp_service

router = APIRouter(prefix="/api/mcp", tags=["MCP"])
rag_agent = get_shared_rag_agent()

# ─── Request Schemas ──────────────────────────────────────────────────────────

class SearchSimilarRequest(BaseModel):
    complaint_text: str
    language: str = "en"
    n_results: int = 5

class CheckDuplicateRequest(BaseModel):
    complaint_text: str
    taluka: str
    language: str = "en"

# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/search-similar")
def search_similar_cases(
    req: SearchSimilarRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles_or_mcp_service("citizen", "officer", "admin", "developer")),
):
    """
    RAG: search top-k similar historical cases.
    Called by MCP server when Gemini needs supporting evidence.
    Zero Gemini API calls for retrieval — uses offline embeddings from ChromaDB.
    """
    try:
        cases = rag_agent.retrieve_similar_cases(req.complaint_text, n_results=req.n_results)
        return {"similar_cases": cases, "count": len(cases)}
    except HTTPException:
        raise
    except Exception:
        logging.getLogger("samadhanai.mcp").exception("Error in /api/mcp/search-similar")
        raise HTTPException(
            status_code=500,
            detail="Unable to search similar cases right now. Please retry shortly."
        )


@router.post("/check-duplicate")
def check_duplicate(
    req: CheckDuplicateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles_or_mcp_service("citizen", "officer", "admin", "developer")),
):
    """
    Duplicate detection: 9-stage incident matching pipeline.
    Called by MCP server on every new complaint submission.
    """
    try:
        match_res = rag_agent.match_grievance(
            new_complaint=req.complaint_text,
            taluka=req.taluka,
            db=db
        )
        return {
            "is_duplicate": match_res["decision"] in ("MATCH", "REVIEW"),
            "decision": match_res["decision"],
            "decision_type": match_res["decision_type"],
            "incident_group_id": match_res["incident_group_id"],
            "suggested_incident_id": match_res.get("suggested_incident_id"),
            "composite_score": match_res["confidence"],
            "confidence": match_res["confidence"],
            "matched_ticket_id": match_res.get("matched_grievance_id"),
            "evidence": match_res.get("evidence", {}),
            "reason": match_res.get("reason", "")
        }
    except HTTPException:
        raise
    except Exception:
        logging.getLogger("samadhanai.mcp").exception("Error in /api/mcp/check-duplicate")
        raise HTTPException(
            status_code=500,
            detail="Unable to check duplicate grievances right now. Please retry shortly."
        )


@router.get("/cluster-report")
def get_cluster_report(
    min_count: int = 2,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles_or_mcp_service("officer", "admin", "developer")),
):
    """
    Returns all duplicate clusters with language breakdown.
    Used by Officer Dashboard cluster panel.
    """
    try:
        raw_clusters = rag_agent.scan_all_duplicates(db)
        if isinstance(current_user, AuthPrincipal) and current_user.role == "officer" and not current_user.department_id:
            return {"clusters": [], "total": 0}

        group_ids = [c["incident_group_id"] for c in raw_clusters if c.get("incident_group_id")]
        members_by_group: dict = {}
        if group_ids:
            q_all = db.query(LiveGrievance).filter(
                (LiveGrievance.incident_group_id.in_(group_ids)) |
                (LiveGrievance.suggested_incident_id.in_(group_ids)),
                LiveGrievance.sensitive.isnot(True),
                LiveGrievance.identity_hiding.isnot(True),
            )
            if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
                q_all = q_all.filter(LiveGrievance.department_id == current_user.department_id)
            seen_per_group: dict = {}
            for m in q_all.all():
                for gid in (m.incident_group_id, m.suggested_incident_id):
                    if gid and gid in group_ids:
                        seen = seen_per_group.setdefault(gid, set())
                        if m.grievance_id not in seen:
                            seen.add(m.grievance_id)
                            members_by_group.setdefault(gid, []).append(m)

        # Enrich with language detection from actual batch-loaded ticket data
        enriched = []
        for cluster in raw_clusters:
            members = members_by_group.get(cluster["incident_group_id"], [])

            member_count = len(members)
            if member_count < min_count:
                continue

            # Detect languages from complaint text
            languages = set()
            issue_summary = ""
            for m in members:
                lang = m.detected_language or _detect_language(m.original_text or m.complaint_text or "")
                languages.add(lang)
                if not issue_summary and m.ai_summary:
                    issue_summary = m.ai_summary

            cluster["languages"] = list(languages)
            cluster["languages_detected"] = list(languages)
            cluster["count"] = member_count
            cluster["complaint_count"] = member_count
            cluster["member_count"] = member_count
            localities = [m.broad_location_locality for m in members if m.broad_location_locality and m.broad_location_locality != "District Area"]
            cluster["locality"] = localities[0] if localities else (cluster.get("locality") or cluster.get("taluka") or "District Area")
            districts = [m.district for m in members if m.district]
            cluster["district"] = districts[0] if districts else cluster.get("district")
            dates = [m.submission_date for m in members if m.submission_date]
            cluster["latest_submission_date"] = max(dates) if dates else None
            cluster["has_breach_risk"] = cluster.get("any_breach_risk", False)
            cluster["issue_summary"] = issue_summary or f"{cluster.get('category', 'Civic Grievance')} reported in {cluster['locality']}"
            enriched.append(cluster)

        return {"clusters": enriched, "total": len(enriched)}
    except HTTPException:
        raise
    except Exception:
        logging.getLogger("samadhanai.mcp").exception("Error in /api/mcp/cluster-report")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate cluster report right now. Please retry shortly."
        )


@router.get("/cluster-members/{incident_group_id}")
def get_cluster_members(
    incident_group_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles_or_mcp_service("officer", "supervisor", "admin", "developer")),
):
    """
    Get all tickets in a specific cluster with full details.
    Called when officer clicks on a cluster row.
    """
    try:
        q_mem = db.query(LiveGrievance).filter(
            (LiveGrievance.incident_group_id == incident_group_id) |
            (LiveGrievance.suggested_incident_id == incident_group_id),
            LiveGrievance.sensitive.isnot(True),
            LiveGrievance.identity_hiding.isnot(True)
        )
        if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
            if not current_user.department_id:
                raise HTTPException(status_code=403, detail="Officer has no assigned department.")
            q_mem = q_mem.filter(LiveGrievance.department_id == current_user.department_id)
        members = q_mem.order_by(LiveGrievance.submission_date).all()
        user_ids = {m.citizen_user_id for m in members if getattr(m, "citizen_user_id", None)}
        users_by_id = (
            {u.user_id: u for u in db.query(User).filter(User.user_id.in_(user_ids)).all()}
            if user_ids else {}
        )
        is_masked_viewer = isinstance(current_user, AuthPrincipal) and current_user.role in ("mcp_service", "developer")

        result = []
        TALUKA_CENTERS = {
            "nanded": (19.1383, 77.3210), "mukhed": (18.7042, 77.3692),
            "degloor": (18.5524, 77.5812), "biloli": (18.7738, 77.7335),
            "kandhar": (18.8953, 77.1952), "bhokar": (19.2248, 77.6717),
            "loha": (18.9482, 77.1172), "hadgaon": (19.4932, 77.6625),
            "kinwat": (19.6342, 78.2045), "mudkhed": (19.1672, 77.5186),
            "ardhapur": (19.2618, 77.4125), "dharmabad": (18.9056, 77.8519),
            "himayatnagar": (19.3412, 77.8923), "naigaon": (18.8514, 77.5312),
            "umri": (19.0521, 77.7015), "mahur": (19.8324, 77.9126),
            "nashik": (19.9975, 73.7898), "kopergaon": (19.8850, 74.4820)
        }

        for idx, m in enumerate(members):
            lang = m.detected_language or _detect_language(m.original_text or m.complaint_text or "")
            linked_user = users_by_id.get(m.citizen_user_id) if getattr(m, "citizen_user_id", None) else None
            c_name = m.citizen_name or (linked_user.name if linked_user else None)
            c_contact = m.citizen_contact or (linked_user.phone if linked_user else None)
            if is_masked_viewer:
                c_name = "[MASKED_CITIZEN]"
                c_contact = "[MASKED_CONTACT]"

            # Ensure distinct coordinates so pins never overlap or default to 0
            lat = m.gps_latitude
            lng = m.gps_longitude
            addr = m.gps_address
            if not lat or not lng:
                t_key = (m.broad_location_taluka or "nanded").lower().strip()
                base_c = TALUKA_CENTERS.get(t_key, (19.1383, 77.3210))
                jitter_lat = ((idx * 17) % 19 - 9) * 0.0018
                jitter_lng = ((idx * 23) % 19 - 9) * 0.0018
                lat = round(base_c[0] + jitter_lat, 6)
                lng = round(base_c[1] + jitter_lng, 6)
                if not addr:
                    addr = f"{m.broad_location_locality or 'Central Ward'}, {m.broad_location_taluka or 'Nanded'} Taluka, Nanded District"

            result.append({
                "grievance_id":           m.grievance_id,
                "citizen_name":           c_name,
                "citizen_contact":        c_contact,
                "language":               lang,
                "detected_language":      lang,
                "complaint_text":         m.complaint_text,
                "original_text":          m.original_text,
                "original_complaint_text": m.original_complaint_text,
                "ai_summary":             m.ai_summary,
                "category":               m.category,
                "subcategory":            m.subcategory,
                "department_id":          m.department_id,
                "incident_group_id":      m.incident_group_id,
                "suggested_incident_id":  m.suggested_incident_id,
                "district":               m.district or "Nanded",
                "broad_location_taluka":  m.broad_location_taluka or "Nanded",
                "broad_location_locality":m.broad_location_locality or "District Area",
                "photo_url":              None,
                "gps_latitude":           None,
                "gps_longitude":          None,
                "gps_address":            None,
                "submission_date":        m.submission_date,
                "status":                 m.status,
                "priority":               m.priority,
                "sla_days":               m.sla_days,
                "sensitive":              bool(m.sensitive),
                "identity_hiding":        bool(m.identity_hiding),
                "stars":                  m.stars,
                "repeat_count":           m.repeat_count,
                "sentiment":              m.sentiment,
                "ai_confidence":          m.ai_confidence,
                "policy_gate_status":     m.policy_gate_status,
                "policy_gate_reason":     m.policy_gate_reason,
                "sla_due_date":           m.sla_due_date,
                "sla_breach_risk":        m.sla_breach_risk,
                "dispute_count":          m.dispute_count,
            })

        cluster_category = result[0]["category"] if result else "General"
        cluster_taluka = result[0]["broad_location_taluka"] if result else "Nanded"
        cluster_summary = result[0]["ai_summary"] if (result and result[0].get("ai_summary")) else f"{cluster_category} issue in {cluster_taluka}"

        return {
            "incident_group_id": incident_group_id,
            "count": len(result),
            "complaint_count": len(result),
            "category": cluster_category,
            "taluka": cluster_taluka,
            "summary": cluster_summary,
            "members": result
        }
    except HTTPException:
        raise
    except Exception:
        logging.getLogger("samadhanai.mcp").exception("Error in /api/mcp/cluster-members")
        raise HTTPException(
            status_code=500,
            detail="Unable to load cluster members right now. Please retry shortly."
        )


# ─── New MCP Grievance Tracking & Verification Tools ─────────────────────────

class ValidateComplaintRequest(BaseModel):
    category_or_nature: Optional[str] = None
    taluka: Optional[str] = None
    locality: Optional[str] = None
    description: Optional[str] = None
    citizen_name: Optional[str] = None
    citizen_contact: Optional[str] = None

class RegisterConfirmedComplaintRequest(BaseModel):
    category_id: Optional[str] = "C001"
    problem_type: Optional[str] = "Civic Grievance"
    description: str
    original_text: Optional[str] = None
    taluka: Optional[str] = "Nanded"
    locality: Optional[str] = "District Area"
    landmark: Optional[str] = None
    priority: Optional[str] = "MEDIUM"
    citizen_name: Optional[str] = None
    citizen_contact: Optional[str] = None
    photo_url: Optional[str] = None
    incident_group_id: Optional[str] = None

def _assert_mcp_non_sensitive(db: Session, grievance_id: str) -> LiveGrievance:
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Grievance {grievance_id} not found")
    if ticket.sensitive or ticket.identity_hiding or ticket.policy_gate_status == "HUMAN_REVIEW_REQUIRED":
        raise HTTPException(
            status_code=403,
            detail="Confidential/sensitive grievances are masked and excluded from MCP inspection."
        )
    return ticket

@router.get("/complaints/{grievance_id}/timeline")
def get_complaint_timeline_mcp(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(
        require_roles_or_mcp_service("citizen", "officer", "admin", "developer", unauth_status_code=403)
    ),
):
    """MCP Tool: Retrieves the public lifecycle timeline for a non-sensitive grievance."""
    _assert_mcp_non_sensitive(db, grievance_id)
    from timeline_routes import get_complaint_timeline
    events = get_complaint_timeline(grievance_id=grievance_id, role="citizen", db=db)
    for ev in events:
        if hasattr(ev, "updated_by") and ev.updated_by_role == "CITIZEN":
            ev.updated_by = "[MASKED_CITIZEN]"
    return events

@router.get("/complaints/{grievance_id}/tracking")
def get_complaint_tracking_details(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(
        require_roles_or_mcp_service("citizen", "officer", "admin", "developer", unauth_status_code=403)
    ),
):
    """MCP Tool: Retrieves masked tracking details, SLA status, and receipt metadata."""
    _assert_mcp_non_sensitive(db, grievance_id)
    from receipt_generator import get_receipt_data
    from timeline_routes import get_complaint_timeline
    receipt = dict(get_receipt_data(db, grievance_id))
    receipt["citizen_name"] = "[MASKED_CITIZEN]"
    receipt["citizen_contact"] = "[MASKED_CONTACT]"
    timeline = get_complaint_timeline(grievance_id=grievance_id, role="citizen", db=db)
    for ev in timeline:
        if hasattr(ev, "updated_by") and ev.updated_by_role == "CITIZEN":
            ev.updated_by = "[MASKED_CITIZEN]"
    return {
        "grievance_id": grievance_id,
        "receipt": receipt,
        "timeline": [t.model_dump() if hasattr(t, "model_dump") else t.dict() for t in timeline]
    }

@router.post("/validate-complaint")
def validate_complaint_details(
    req: ValidateComplaintRequest,
    current_user: AuthPrincipal = Depends(require_roles_or_mcp_service("citizen", "officer", "admin", "developer")),
):
    """
    MCP Tool: Validates whether a drafted citizen complaint possesses all mandatory details
    for intake submission.
    """
    missing = []
    if not req.category_or_nature or len(req.category_or_nature.strip()) < 3:
        missing.append("category_or_nature")
    if not req.taluka or req.taluka.strip().lower() in ("", "unknown", "none"):
        missing.append("taluka")
    if not req.locality or req.locality.strip().lower() in ("", "unknown", "none"):
        missing.append("locality")
    if not req.description or len(req.description.strip()) < 10:
        missing.append("description")
    if not req.citizen_contact or len(req.citizen_contact.strip()) < 8:
        missing.append("citizen_contact")

    is_valid = len(missing) == 0
    return {
        "is_valid": is_valid,
        "missing_fields": missing,
        "readiness_score": round((5 - len(missing)) / 5.0, 2),
        "guidance": "All mandatory details captured. Ready for citizen confirmation." if is_valid else f"Please ask citizen for missing details: {', '.join(missing)}."
    }

@router.post("/register-complaint")
def register_confirmed_complaint_mcp(
    req: RegisterConfirmedComplaintRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles_or_mcp_service("citizen", "officer", "admin"))
):
    """MCP Tool: Registers an officially affirmed complaint via the unified grievance pipeline."""
    from chatbot_routes import confirm_complaint, ChatConfirmRequest
    is_mcp_service = isinstance(current_user, AuthPrincipal) and current_user.role == "mcp_service"
    auth_user = current_user if (isinstance(current_user, AuthPrincipal) and not is_mcp_service) else None
    payload = ChatConfirmRequest(
        session_id=f"MCP-{uuid.uuid4().hex[:8].upper()}",
        category_id=req.category_id,
        problem_type=req.problem_type,
        description=req.description,
        original_text=req.original_text,
        taluka=req.taluka,
        locality=req.locality,
        landmark=req.landmark,
        priority=req.priority,
        citizen_name=auth_user.name if auth_user else req.citizen_name,
        citizen_contact=auth_user.phone if auth_user else req.citizen_contact,
        photo_url=req.photo_url,
        incident_group_id=req.incident_group_id
    )
    result = confirm_complaint(payload=payload, db=db, current_user=auth_user)
    if is_mcp_service and isinstance(result, dict) and isinstance(result.get("receipt"), dict):
        result["receipt"]["citizen_name"] = "[MASKED_CITIZEN]"
        result["receipt"]["citizen_contact"] = "[MASKED_CONTACT]"
    return result


# ─── Helper ───────────────────────────────────────────────────────────────────

def _detect_language(text: str) -> str:
    """Accurate language detection delegating to incident_extractor.detect_language."""
    from agents.incident_extractor import detect_language
    return detect_language(text)