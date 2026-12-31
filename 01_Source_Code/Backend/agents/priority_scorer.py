import os
import re
import math
from typing import Dict, Any, Optional, List

try:
    from .tracer import trace_step
except ImportError:
    def trace_step(run_type: str = "chain", name: Optional[str] = None):
        def decorator(func):
            return func
        return decorator

def _get_env_float(name: str, default: float) -> float:
    val = os.getenv(name)
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default

# Environment-configurable Weights & Cutoffs
PRIORITY_W_SEV = _get_env_float("PRIORITY_W_SEV", 0.40)
PRIORITY_W_URG = _get_env_float("PRIORITY_W_URG", 0.35)
PRIORITY_W_AFF = _get_env_float("PRIORITY_W_AFF", 0.25)

PRIORITY_CUTOFF_CRITICAL = _get_env_float("PRIORITY_CUTOFF_CRITICAL", 75.0)
PRIORITY_CUTOFF_HIGH = _get_env_float("PRIORITY_CUTOFF_HIGH", 55.0)
PRIORITY_CUTOFF_MEDIUM = _get_env_float("PRIORITY_CUTOFF_MEDIUM", 35.0)

LABEL_TO_VALUE: Dict[str, float] = {
    "low": 0.25,
    "medium": 0.50,
    "high": 0.75,
    "critical": 1.00,
}

DANGER_WORDS_PATTERN = re.compile(
    r'\b(accidents?|injur(?:y|ies|ed)|fires?|floods?|electric shocks?|live wires?|sparks?|collapses?|unsafe|emergenc(?:y|ies)|child(?:ren)?|ambulances?)\b',
    re.IGNORECASE
)

HIGH_POP_PLACES_PATTERN = re.compile(
    r'\b(schools?|hospitals?)\b',
    re.IGNORECASE
)

MED_POP_PLACES_PATTERN = re.compile(
    r'\b(colon(?:y|ies)|villages?|markets?|bus stands?|whole area|many)\b',
    re.IGNORECASE
)

POPULATION_NUM_PATTERN = re.compile(
    r'\b(\d+)\s*(?:families|family|students?|people|residents?|citizens?|houses?|homes?|households?|villagers?|patients?|children|persons?)\b',
    re.IGNORECASE
)

WHOLE_AREA_PATTERN = re.compile(
    r'\b(whole|entire)\s+(village|colony|area|town)\b',
    re.IGNORECASE
)

MULTILINGUAL_DANGER_PATTERN = re.compile(
    r'(अपघात|दुर्घटना|हादसा|आग|धोका|धोकादायक|खतरा|खतरनाक|शॉक|करंट|जीव|मारहाण|धमकी)',
    re.IGNORECASE
)


def is_vague_or_nonsense_text(
    complaint_text: Optional[str],
    category_id: Optional[str] = None,
    sensitive: bool = False,
) -> bool:
    """
    Deterministic check for vague, generic, or nonsense text that lacks a recognized
    civic problem entity and danger/sensitivity signals.
    """
    if sensitive:
        return False
    raw = str(complaint_text or "").strip()
    if not raw:
        return True
    if DANGER_WORDS_PATTERN.search(raw) or MULTILINGUAL_DANGER_PATTERN.search(raw):
        return False

    try:
        from agents.sensitivity_guard import has_bribery_signal
        if has_bribery_signal(raw):
            return False
    except Exception:
        pass

    try:
        from agents.incident_extractor import extract_structured_incident
        inc = extract_structured_incident(raw)
        if inc.problem_type != "General Civic Issue" and inc.category_id not in ("C028", "C029"):
            return False
    except Exception:
        pass

    return True


def resolve_rule_based_urgency(
    complaint_text: Optional[str],
    model_urgency: Optional[str] = None,
    category_id: Optional[str] = None,
    sensitive: bool = False,
) -> str:
    """
    Determines urgency deterministically for vague/nonsense text so priority never
    depends on LLM variance, while preserving danger/sensitive escalations.
    """
    raw = str(complaint_text or "").strip()
    if sensitive:
        return "CRITICAL" if (DANGER_WORDS_PATTERN.search(raw) or MULTILINGUAL_DANGER_PATTERN.search(raw)) else "HIGH"
    if DANGER_WORDS_PATTERN.search(raw) or MULTILINGUAL_DANGER_PATTERN.search(raw):
        return "HIGH"
    if is_vague_or_nonsense_text(raw, category_id=category_id, sensitive=sensitive):
        return "MEDIUM"
    norm = str(model_urgency or "MEDIUM").strip().upper()
    return norm if norm in ("LOW", "MEDIUM", "HIGH", "CRITICAL") else "MEDIUM"

def compute_priority(
    category_default_priority: Optional[str],
    urgency: Optional[str],
    sensitive: bool,
    complaint_text: Optional[str],
    duplicate_count: int = 0
) -> Dict[str, Any]:
    """
    Computes an explainable, multi-factor priority score (0..100) and label:
      - severity (0.0..1.0): category default mapped (LOW=0.25, MED=0.5, HIGH=0.75, CRITICAL=1.0).
                             Sensitive cases elevated to >= 0.9.
      - urgency (0.0..1.0): urgency label mapped similarly. Elevated to >= 0.8 if danger words present.
      - affected (0.0..1.0): people affected. Base 0.3; text clues scaled; duplicate_count adds max 0.15.
    Never raises an exception on malformed, missing, or empty inputs.
    """
    reasons: List[str] = []

    try:
        # Safe input coercion
        raw_text = str(complaint_text or "")
        clean_text = raw_text.strip().lower()
        cat_prio_str = str(category_default_priority or "").strip()
        urgency_str = str(urgency or "").strip()
        is_sensitive = bool(sensitive)
        dup_count = max(0, int(duplicate_count or 0))

        # 1. Severity (0.0 .. 1.0)
        base_sev = LABEL_TO_VALUE.get(cat_prio_str.lower(), 0.50)
        severity = base_sev
        if is_sensitive:
            severity = max(severity, 0.90)
            reasons.append(
                f"Severity {severity:.2f}: category default '{cat_prio_str or 'UNKNOWN'}' "
                f"(raised to >= 0.90 for sensitive case)."
            )
        else:
            reasons.append(f"Severity {severity:.2f}: category default priority '{cat_prio_str or 'UNKNOWN'}'.")

        # 2. Urgency (0.0 .. 1.0)
        base_urg = LABEL_TO_VALUE.get(urgency_str.lower(), 0.50)
        urgency_val = base_urg
        danger_matches = DANGER_WORDS_PATTERN.findall(clean_text)
        if danger_matches:
            unique_dangers = sorted(list({w.lower() for w in danger_matches}))
            urgency_val = max(urgency_val, 0.80)
            reasons.append(
                f"Urgency raised to {urgency_val:.2f}: danger word(s) detected: "
                f"{', '.join(repr(w) for w in unique_dangers)}."
            )
        else:
            reasons.append(f"Urgency {urgency_val:.2f}: urgency label '{urgency_str or 'UNKNOWN'}'.")

        # 3. Affected (0.0 .. 1.0)
        # Base: 0.3 for a single household / local individual
        affected = 0.30
        aff_clues: List[str] = []

        # Check explicit population numbers (log scale capped at 1.0)
        num_matches = POPULATION_NUM_PATTERN.findall(clean_text)
        stated_num: Optional[int] = None
        if num_matches:
            try:
                stated_num = max(int(n) for n in num_matches)
            except (ValueError, TypeError):
                stated_num = None

        if WHOLE_AREA_PATTERN.search(clean_text) and (stated_num is None or stated_num < 500):
            stated_num = 500

        if stated_num is not None and stated_num > 1:
            log_val = min(1.00, 0.30 + 0.233 * math.log10(stated_num))
            if log_val > affected:
                affected = log_val
                aff_clues.append(f"mentions ~{stated_num} people/families (scaled to {log_val:.2f})")

        # Check places implying many people
        high_places = HIGH_POP_PLACES_PATTERN.findall(clean_text)
        if high_places:
            affected = max(affected, 0.80)
            unique_places = sorted(list({p.lower() for p in high_places}))
            aff_clues.append(f"mentions critical public facility {', '.join(repr(p) for p in unique_places)} (>= 0.80)")
        else:
            med_places = MED_POP_PLACES_PATTERN.findall(clean_text)
            if med_places:
                affected = max(affected, 0.70)
                unique_places = sorted(list({p.lower() for p in med_places}))
                aff_clues.append(f"mentions communal area {', '.join(repr(p) for p in unique_places)} (>= 0.70)")

        # Volume adjustment from duplicates (capped at 0.15)
        dup_bonus = min(0.15, dup_count * 0.03)
        if dup_bonus > 0:
            affected = min(1.00, affected + dup_bonus)
            aff_clues.append(f"+{dup_bonus:.2f} from {dup_count} duplicate ticket(s) (capped at 0.15)")

        if aff_clues:
            reasons.append(f"Affects community: {'; '.join(aff_clues)}.")
        else:
            reasons.append("Affects single household / local vicinity: baseline 0.30.")

        # Round individual parts
        severity = round(severity, 2)
        urgency_val = round(urgency_val, 2)
        affected = round(affected, 2)

        # 4. Composite Score (0 .. 100)
        w_sev = _get_env_float("PRIORITY_W_SEV", PRIORITY_W_SEV)
        w_urg = _get_env_float("PRIORITY_W_URG", PRIORITY_W_URG)
        w_aff = _get_env_float("PRIORITY_W_AFF", PRIORITY_W_AFF)

        raw_score = 100.0 * (w_sev * severity + w_urg * urgency_val + w_aff * affected)
        score = int(round(max(0.0, min(100.0, raw_score))))

        # 5. Label Determination
        cutoff_critical = _get_env_float("PRIORITY_CUTOFF_CRITICAL", PRIORITY_CUTOFF_CRITICAL)
        cutoff_high = _get_env_float("PRIORITY_CUTOFF_HIGH", PRIORITY_CUTOFF_HIGH)
        cutoff_medium = _get_env_float("PRIORITY_CUTOFF_MEDIUM", PRIORITY_CUTOFF_MEDIUM)

        if score >= cutoff_critical:
            label = "CRITICAL"
        elif score >= cutoff_high:
            label = "HIGH"
        elif score >= cutoff_medium:
            label = "MEDIUM"
        else:
            label = "LOW"

        # Sensitive guarantee: label must be at least HIGH
        if is_sensitive:
            if label in ("LOW", "MEDIUM"):
                label = "HIGH"
                reasons.append("Priority escalated to at least HIGH: case flagged as sensitive / identity-hiding.")
            else:
                reasons.append("Sensitive priority floor satisfied: verified label is at least HIGH.")

        return {
            "score": score,
            "label": label,
            "parts": {
                "severity": severity,
                "urgency": urgency_val,
                "affected": affected
            },
            "reasons": reasons,
            "estimated": True,
            "disclaimer": "Estimated priority from text clues and category data; not a verified fact."
        }

    except Exception as e:
        # Failsafe fallback ensuring compute_priority NEVER raises
        return {
            "score": 50,
            "label": "MEDIUM",
            "parts": {
                "severity": 0.50,
                "urgency": 0.50,
                "affected": 0.30
            },
            "reasons": [f"Fallback priority assigned due to processing error: {e}"],
            "estimated": True,
            "disclaimer": "Estimated priority from text clues and category data; not a verified fact."
        }

class PriorityScorer:
    """
    Explainable Priority Scorer Agent:
    Evaluates grievance priority along severity, urgency, and scale of affected citizens.
    """

    @trace_step(run_type="chain", name="PriorityScorer_Score")
    def score(
        self,
        category_default_priority: Optional[str],
        urgency: Optional[str],
        sensitive: bool,
        complaint_text: Optional[str],
        duplicate_count: int = 0
    ) -> Dict[str, Any]:
        return compute_priority(
            category_default_priority=category_default_priority,
            urgency=urgency,
            sensitive=sensitive,
            complaint_text=complaint_text,
            duplicate_count=duplicate_count
        )
