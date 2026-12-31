"""
Live AI Camera & Video Hazard Detection Router.

Analyzes a captured camera frame, uploaded photo, or video frame via Gemini Vision
(routed through the centralized LLMGateway with RPM/circuit-breaker protection)
to detect multi-hazard civic infrastructure damage, return normalized 2D bounding boxes
[ymin, xmin, ymax, xmax] (0..1000), compute contextual severity (0..100), issue
safety warnings, and map directly to Nanded District CategoryMaster & Departments.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from auth import AuthPrincipal, require_roles
from database import get_db
from llm_gateway import get_llm_gateway
from models import Category, Department
from storage import decode_media_payload
from agents.gemini_config import get_gemini_model

router = APIRouter(prefix="/api/vision", tags=["AI Vision"])

_VALID_SEVERITIES = {"CRITICAL", "HIGH", "MEDIUM", "LOW", "NONE"}


class VisionAnalyzeFrameRequest(BaseModel):
    image_base64: str = Field(..., min_length=20)
    language: str = Field(default="en")
    mode: str = Field(default="live")  # "live" | "capture" | "photo" | "video"


class VisionDetectionBox(BaseModel):
    label: str
    severity: str = "MEDIUM"
    confidence: float = 0.85
    box_2d: List[int]  # [ymin, xmin, ymax, xmax] in 0..1000


class VisionAnalyzeFrameResponse(BaseModel):
    ok: bool = True
    hazard_detected: bool = False
    overall_severity: str = "NONE"
    severity_score: int = 0
    hazard_title: str = ""
    citizen_summary: str = ""
    safety_warning: str = ""
    recommended_category_id: Optional[str] = None
    recommended_category_name: Optional[str] = None
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    detections: List[VisionDetectionBox] = []
    model_used: Optional[str] = None
    latency_ms: int = 0
    rate_limited: bool = False
    error_message: Optional[str] = None


def _clamp_box(raw_box: Any) -> Optional[List[int]]:
    if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4:
        return None
    try:
        vals = [int(round(float(v))) for v in raw_box]
    except (ValueError, TypeError):
        return None
    ymin, xmin, ymax, xmax = [max(0, min(1000, v)) for v in vals]
    if ymax <= ymin or xmax <= xmin:
        return None
    return [ymin, xmin, ymax, xmax]


@router.post("/analyze-frame", response_model=VisionAnalyzeFrameResponse)
def analyze_vision_frame(
    payload: VisionAnalyzeFrameRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(
        require_roles("citizen", "officer", "admin", "developer")
    ),
):
    """
    Analyze a single camera/video frame or photo for multi-hazard civic damage
    (potholes, burst water pipes, fallen electric poles/wires, open manholes, etc.)
    and return bounding boxes + contextual severity + Nanded category mapping.
    """
    started = time.perf_counter()
    lang = (payload.language or "en").strip().lower()
    if lang not in ("en", "mr", "hi"):
        lang = "en"

    try:
        img_bytes, real_mime, _ = decode_media_payload(payload.image_base64)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=f"Invalid image payload: {ve}")

    if not real_mime.startswith("image/") or not img_bytes:
        raise HTTPException(status_code=400, detail="Only image frames (JPEG/PNG/WEBP) are supported.")

    if len(img_bytes) > 6 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image frame exceeds 6 MB limit.")

    # Load active non-sensitive categories & departments for exact mapping
    dept_map: Dict[str, str] = {
        d.department_id: d.name for d in db.query(Department).all()
    }
    safe_cats = (
        db.query(Category)
        .filter(Category.sensitive == False, Category.identity_hiding == False)  # noqa: E712
        .all()
    )
    cat_by_id: Dict[str, Category] = {c.category_id: c for c in safe_cats}

    category_context = "\n".join(
        f"- {c.category_id}: {c.category} / {c.subcategory} (Dept: {dept_map.get(c.department_id, c.department_id)})"
        for c in safe_cats[:30]
    )

    lang_instruction = {
        "mr": "Write hazard_title, citizen_summary, and safety_warning in natural Marathi (मराठी).",
        "hi": "Write hazard_title, citizen_summary, and safety_warning in natural Hindi (हिंदी).",
        "en": "Write hazard_title, citizen_summary, and safety_warning in clear English.",
    }[lang]

    vision_prompt = f"""You are SamadhanAI's Civic Infrastructure Hazard & Severity Vision Engine for Nanded District.
Inspect this camera/photo frame for ANY physical civic hazards or infrastructure damage, including:
- Road potholes, alligator cracks, collapsed road/bridge, fallen trees blocking road
- Burst water pipes, main pipeline leaks, severe waterlogging/flooding, open/broken manholes or drains
- Fallen electricity poles/towers, sagging or snapped power lines, sparking transformers, broken streetlights
- Overflowing garbage dumps, hazardous waste, damaged public structures

{lang_instruction}

Official Nanded Categories (pick the best matching category_id if a hazard is visible, else null):
{category_context}

Severity rules (contextual, NOT just pixel size):
- CRITICAL (85-100): Immediate life/safety threat (fallen electric pole, exposed/sparking wire, power line near water, deep open manhole on road, structural collapse).
- HIGH (65-84): Major disruption or injury risk (large deep pothole, burst water main flooding road, fallen tree blocking traffic).
- MEDIUM (35-64): Moderate civic issue (medium pothole, localized pipe leak, streetlight outage, overflowing garbage).
- LOW (10-34): Minor/cosmetic wear (hairline crack, small litter).
- NONE (0): No civic hazard visible in frame.

Return ONLY valid JSON matching this exact schema:
{{
  "hazard_detected": true,
  "overall_severity": "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "NONE",
  "severity_score": 0,
  "recommended_category_id": "C001" or null,
  "hazard_title": "Short 3-7 word title of the main hazard",
  "citizen_summary": "1-2 sentence factual description suitable for filing a municipal complaint.",
  "safety_warning": "Short urgent safety precaution if HIGH/CRITICAL (e.g. stay away from live wires), else empty string.",
  "detections": [
    {{
      "label": "Short hazard label (e.g. Fallen Electric Pole)",
      "severity": "CRITICAL" | "HIGH" | "MEDIUM" | "LOW",
      "confidence": 0.92,
      "box_2d": [ymin, xmin, ymax, xmax]
    }}
  ]
}}

Coordinates in box_2d MUST be integers normalized to 0..1000 ([ymin, xmin, ymax, xmax]). Return at most 5 detections."""

    from google.genai import types

    image_part = types.Part.from_bytes(data=img_bytes, mime_type=real_mime)
    gw = get_llm_gateway()
    gw_res = gw.generate_text(
        contents=[image_part, vision_prompt],
        purpose="live_camera_hazard_scan",
        primary_model=get_gemini_model(),
        expect_json=True,
        use_cache=False,
    )

    latency_ms = int((time.perf_counter() - started) * 1000)

    if not gw_res.ok or not isinstance(gw_res.parsed_json, dict):
        reason = str(gw_res.fallback_reason or "vision_unavailable")
        is_rate_limit = any(
            tok in reason.lower()
            for tok in ("429", "rate", "quota", "circuit", "exhausted")
        )
        return VisionAnalyzeFrameResponse(
            ok=False,
            hazard_detected=False,
            overall_severity="NONE",
            severity_score=0,
            model_used=gw_res.model_used,
            latency_ms=latency_ms,
            rate_limited=is_rate_limit,
            error_message=(
                "AI Vision rate limit reached — wait a few seconds or attach photo directly."
                if is_rate_limit
                else "AI Vision scanner is temporarily unavailable. You can still attach the photo and submit."
            ),
        )

    data = gw_res.parsed_json
    raw_sev = str(data.get("overall_severity") or "NONE").strip().upper()
    if raw_sev not in _VALID_SEVERITIES:
        raw_sev = "MEDIUM" if data.get("hazard_detected") else "NONE"

    try:
        sev_score = max(0, min(100, int(round(float(data.get("severity_score") or 0)))))
    except (ValueError, TypeError):
        sev_score = 0

    clean_boxes: List[VisionDetectionBox] = []
    for item in (data.get("detections") or [])[:5]:
        if not isinstance(item, dict):
            continue
        clamped = _clamp_box(item.get("box_2d"))
        if not clamped:
            continue
        b_sev = str(item.get("severity") or raw_sev).strip().upper()
        if b_sev not in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            b_sev = "MEDIUM"
        try:
            conf = max(0.1, min(1.0, float(item.get("confidence") or 0.85)))
        except (ValueError, TypeError):
            conf = 0.85
        label = str(item.get("label") or "Civic Hazard").strip()[:60]
        clean_boxes.append(
            VisionDetectionBox(
                label=label,
                severity=b_sev,
                confidence=round(conf, 2),
                box_2d=clamped,
            )
        )

    hazard_detected = bool(data.get("hazard_detected")) or bool(clean_boxes)
    if hazard_detected and raw_sev == "NONE":
        raw_sev = clean_boxes[0].severity if clean_boxes else "MEDIUM"
        sev_score = max(sev_score, 50)

    cid = str(data.get("recommended_category_id") or "").strip()
    matched_cat = cat_by_id.get(cid)
    dept_id = matched_cat.department_id if matched_cat else None

    return VisionAnalyzeFrameResponse(
        ok=True,
        hazard_detected=hazard_detected,
        overall_severity=raw_sev,
        severity_score=sev_score,
        hazard_title=str(data.get("hazard_title") or "").strip()[:120],
        citizen_summary=str(data.get("citizen_summary") or "").strip()[:500],
        safety_warning=str(data.get("safety_warning") or "").strip()[:240],
        recommended_category_id=matched_cat.category_id if matched_cat else None,
        recommended_category_name=(
            f"{matched_cat.category} - {matched_cat.subcategory}" if matched_cat else None
        ),
        department_id=dept_id,
        department_name=dept_map.get(dept_id) if dept_id else None,
        detections=clean_boxes,
        model_used=gw_res.model_used,
        latency_ms=latency_ms,
        rate_limited=False,
    )
