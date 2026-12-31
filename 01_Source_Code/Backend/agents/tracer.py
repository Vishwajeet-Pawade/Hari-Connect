import contextvars
import os
import re
from contextlib import contextmanager
from datetime import datetime
from functools import wraps
from typing import Any, Callable, Dict, Iterable, Optional

from dotenv import load_dotenv

load_dotenv()

_REDACTED = "[REDACTED]"

# Explicit field names that must never leave in traces unmasked
_SENSITIVE_STRIP_KEYS = {
    "citizen_name",
    "citizen_contact",
    "phone",
    "contact",
    "email",
    "aadhaar",
    "original_text",
    "original_complaint_text",
    "broad_location_locality",
    "locality",
    "gps_address",
    "gps_latitude",
    "gps_longitude",
    "photo_url",
    "audio_base64",
    "citizen_user_id",
    "citizen_contact_hash",
    "password",
    "password_hash",
    "token",
}

_DROP_RUNTIME_KEYS = {"db", "session", "client", "self"}

# For sensitive tickets, only structural category/flag/confidence/decision fields may leave
_SENSITIVE_ALLOWED_KEYS = {
    "grievance_id",
    "category_id",
    "sensitive",
    "identity_hiding",
    "sensitive_flag",
    "identity_hiding_flag",
    "triggered",
    "signals",
    "by_precedent",
    "by_keywords",
    "ai_confidence",
    "confidence",
    "policy_gate_status",
    "decision",
    "decision_type",
    "verdict",
    "priority",
    "label",
    "sla_days",
    "sla_alert_tier",
    "department_id",
    "mode",
    "status",
    "auto_resolution_allowed",
}

_GENERIC_LOCALITIES = {"district area", "main ward area", "nanded", "unknown"}

# Context variable storing active request redaction hints {name, locality, sensitive}
_TRACE_REDACT_CTX: contextvars.ContextVar[Optional[Dict[str, Any]]] = contextvars.ContextVar(
    "grievance_trace_redact_ctx",
    default=None,
)


def is_tracing_enabled() -> bool:
    """Tracing is active ONLY when both LANGCHAIN_API_KEY and LANGCHAIN_TRACING_V2=true are set."""
    api_key = (os.getenv("LANGCHAIN_API_KEY") or "").strip()
    tracing_v2 = (os.getenv("LANGCHAIN_TRACING_V2") or "").strip().lower()
    return bool(api_key and not api_key.startswith("your_") and tracing_v2 == "true")


LANGSMITH_AVAILABLE = is_tracing_enabled()


def _get_langsmith_trace_cm():
    """Imports langsmith.trace lazily only when tracing is enabled."""
    if not is_tracing_enabled():
        return None
    try:
        from langsmith import trace
        return trace
    except Exception:
        return None


def _scrub_text_pii(text: str, name_hint: Optional[str] = None, locality_hint: Optional[str] = None) -> str:
    if not text:
        return text
    cleaned = re.sub(r'(?<!\d)(?:\+91[- ]?)?[6789]\d{9}(?!\d)', '[REDACTED_PHONE]', text)
    cleaned = re.sub(r'(?<![०-९])[६७८९][०-९]{9}(?![०-९])', '[REDACTED_PHONE]', cleaned)
    cleaned = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '[REDACTED_EMAIL]', cleaned)
    cleaned = re.sub(r'\b\d{4}\s\d{4}\s\d{4}\b', '[REDACTED_AADHAAR]', cleaned)

    if name_hint and len(name_hint.strip()) >= 3:
        n = name_hint.strip()
        cleaned = re.sub(re.escape(n), '[REDACTED_NAME]', cleaned, flags=re.IGNORECASE)
        first = n.split()[0]
        if len(first) >= 4:
            cleaned = re.sub(rf'\b{re.escape(first)}\b', '[REDACTED_NAME]', cleaned, flags=re.IGNORECASE)

    if locality_hint and len(locality_hint.strip()) >= 3 and locality_hint.strip().lower() not in _GENERIC_LOCALITIES:
        cleaned = re.sub(re.escape(locality_hint.strip()), '[REDACTED_LOCALITY]', cleaned, flags=re.IGNORECASE)

    return cleaned


def _detect_sensitive_flag(obj: Any) -> bool:
    ctx = _TRACE_REDACT_CTX.get()
    if ctx and ctx.get("sensitive"):
        return True
    if isinstance(obj, dict):
        if obj.get("sensitive") or obj.get("identity_hiding") or obj.get("sensitive_flag") or obj.get("identity_hiding_flag") or obj.get("triggered"):
            return True
    return False


def _sanitize_value(
    val: Any,
    sensitive: bool = False,
    name_hint: Optional[str] = None,
    locality_hint: Optional[str] = None,
    depth: int = 0,
) -> Any:
    if depth > 4:
        return "[TRUNCATED]"
    if val is None or isinstance(val, (bool, int, float)):
        return val
    if isinstance(val, str):
        return _scrub_text_pii(val, name_hint=name_hint, locality_hint=locality_hint)[:800]
    if isinstance(val, dict):
        out: Dict[str, Any] = {}
        eff_sensitive = sensitive or bool(
            val.get("sensitive")
            or val.get("identity_hiding")
            or val.get("sensitive_flag")
            or val.get("identity_hiding_flag")
            or val.get("triggered")
        )
        for k, v in val.items():
            key_s = str(k)
            if key_s in _DROP_RUNTIME_KEYS:
                continue
            if eff_sensitive and key_s not in _SENSITIVE_ALLOWED_KEYS:
                continue
            if key_s in _SENSITIVE_STRIP_KEYS:
                if v is not None:
                    out[key_s] = _REDACTED
                continue
            out[key_s] = _sanitize_value(
                v,
                sensitive=eff_sensitive,
                name_hint=name_hint,
                locality_hint=locality_hint,
                depth=depth + 1,
            )
        return out
    if isinstance(val, (list, tuple)):
        return [
            _sanitize_value(
                item,
                sensitive=sensitive,
                name_hint=name_hint,
                locality_hint=locality_hint,
                depth=depth + 1,
            )
            for item in val[:25]
        ]
    # ORM models / custom objects: serialize only non-PII structural fields
    if hasattr(val, "__table__") or hasattr(val, "grievance_id"):
        model_dict = {
            "grievance_id": getattr(val, "grievance_id", None),
            "category_id": getattr(val, "category_id", None),
            "sensitive": bool(getattr(val, "sensitive", False)),
            "identity_hiding": bool(getattr(val, "identity_hiding", False)),
            "ai_confidence": getattr(val, "ai_confidence", None),
            "policy_gate_status": getattr(val, "policy_gate_status", None),
            "status": getattr(val, "status", None),
        }
        return _sanitize_value(model_dict, sensitive=sensitive, depth=depth + 1)
    return _scrub_text_pii(str(val), name_hint=name_hint, locality_hint=locality_hint)[:400]


def hide_inputs(inputs: Any, sensitive: Optional[bool] = None) -> Dict[str, Any]:
    """
    Redacts inputs before sending to LangSmith so unmasked names, phones,
    original_text, or exact localities can never leave the process.
    For sensitive tickets, keeps only category_id, flags, confidence, and decision.
    """
    ctx = _TRACE_REDACT_CTX.get() or {}
    eff_sensitive = bool(ctx.get("sensitive")) if sensitive is None else bool(sensitive or ctx.get("sensitive"))
    eff_sensitive = eff_sensitive or _detect_sensitive_flag(inputs)
    name_hint = ctx.get("name") or (inputs.get("citizen_name") if isinstance(inputs, dict) else None)
    loc_hint = ctx.get("locality") or (
        (inputs.get("locality") or inputs.get("broad_location_locality"))
        if isinstance(inputs, dict)
        else None
    )
    sanitized = _sanitize_value(inputs if inputs is not None else {}, sensitive=eff_sensitive, name_hint=name_hint, locality_hint=loc_hint)
    return sanitized if isinstance(sanitized, dict) else {"value": sanitized}


def hide_outputs(outputs: Any, sensitive: Optional[bool] = None) -> Dict[str, Any]:
    """
    Redacts outputs before sending to LangSmith so unmasked names, phones,
    original_text, or exact localities can never leave the process.
    For sensitive tickets, keeps only category_id, flags, confidence, and decision.
    """
    ctx = _TRACE_REDACT_CTX.get() or {}
    eff_sensitive = bool(ctx.get("sensitive")) if sensitive is None else bool(sensitive or ctx.get("sensitive"))
    eff_sensitive = eff_sensitive or _detect_sensitive_flag(outputs)
    name_hint = ctx.get("name")
    loc_hint = ctx.get("locality")
    sanitized = _sanitize_value(outputs if outputs is not None else {}, sensitive=eff_sensitive, name_hint=name_hint, locality_hint=loc_hint)
    return sanitized if isinstance(sanitized, dict) else {"result": sanitized}


def _extract_trace_metadata(outputs: Any, base_metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    meta: Dict[str, Any] = dict(base_metadata or {})
    if isinstance(outputs, dict):
        if outputs.get("model"):
            meta.setdefault("model", outputs.get("model"))
        conf = outputs.get("ai_confidence") if outputs.get("ai_confidence") is not None else outputs.get("confidence")
        if conf is not None:
            meta.setdefault("confidence", conf)
        if outputs.get("policy_gate_status"):
            meta.setdefault("policy_rule", outputs.get("policy_gate_status"))
        elif outputs.get("policy_rule"):
            meta.setdefault("policy_rule", outputs.get("policy_rule"))
    return meta


class _TraceSpanHandle:
    """Thin handle wrapping a LangSmith RunTree (or no-op when disabled)."""

    def __init__(self, run_tree: Any = None, metadata: Optional[Dict[str, Any]] = None):
        self.run_tree = run_tree
        self.metadata = dict(metadata or {})

    def mark_sensitive(self) -> None:
        ctx = _TRACE_REDACT_CTX.get()
        if ctx is not None:
            ctx["sensitive"] = True
        if self.run_tree is not None:
            try:
                self.run_tree.inputs = hide_inputs(self.run_tree.inputs or {}, sensitive=True)
            except Exception:
                pass

    def add_metadata(self, extra_meta: Optional[Dict[str, Any]]) -> None:
        if not extra_meta:
            return
        self.metadata.update({k: v for k, v in extra_meta.items() if v is not None})
        if self.run_tree is not None:
            try:
                self.run_tree.metadata.update(self.metadata)
            except Exception:
                pass

    def set_outputs(self, outputs: Any, metadata: Optional[Dict[str, Any]] = None) -> None:
        if metadata:
            self.add_metadata(metadata)
        if self.run_tree is not None:
            try:
                self.run_tree.end(outputs=hide_outputs(outputs))
            except Exception:
                pass


def trace_step(run_type: str = "chain", name: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None):
    """
    Decorator for tracing agent steps as child spans in LangSmith when
    LANGCHAIN_API_KEY and LANGCHAIN_TRACING_V2=true are configured.
    Redacts inputs/outputs via hide_inputs/hide_outputs; silently no-ops when disabled.
    """
    def decorator(func: Callable):
        step_name = name or func.__name__

        @wraps(func)
        def wrapper(*args, **kwargs):
            ls_trace = _get_langsmith_trace_cm()
            if ls_trace is None:
                return func(*args, **kwargs)

            raw_inputs = {f"arg_{i}": a for i, a in enumerate(args[1:] if args else [])}
            raw_inputs.update(kwargs)
            safe_inputs = hide_inputs(raw_inputs)
            step_meta = dict(metadata or {})
            project_name = os.getenv("LANGCHAIN_PROJECT", "hackfusion-grievance-ai")

            with ls_trace(
                name=step_name,
                run_type=run_type,
                inputs=safe_inputs,
                project_name=project_name,
                metadata=step_meta,
            ) as run:
                res = func(*args, **kwargs)
                try:
                    run_meta = _extract_trace_metadata(res, step_meta)
                    if run_meta and hasattr(run, "metadata"):
                        run.metadata.update(run_meta)
                    run.end(outputs=hide_outputs(res))
                except Exception:
                    pass
                return res

        return wrapper

    return decorator


class AgentTracer:
    def __init__(self):
        self.enabled = is_tracing_enabled()
        self.project = os.getenv("LANGCHAIN_PROJECT", "hackfusion-grievance-ai")

    @contextmanager
    def pipeline(
        self,
        name: str = "grievance_pipeline",
        inputs: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        name_hint: Optional[str] = None,
        locality_hint: Optional[str] = None,
        sensitive: bool = False,
    ) -> Iterable[_TraceSpanHandle]:
        """Creates ONE root LangSmith trace per grievance pipeline execution (no-op when disabled)."""
        token = _TRACE_REDACT_CTX.set({
            "name": name_hint,
            "locality": locality_hint,
            "sensitive": bool(sensitive),
        })
        try:
            ls_trace = _get_langsmith_trace_cm()
            if ls_trace is None:
                yield _TraceSpanHandle(run_tree=None, metadata=metadata)
                return

            project_name = os.getenv("LANGCHAIN_PROJECT", self.project)
            safe_inputs = hide_inputs(inputs or {}, sensitive=sensitive)
            with ls_trace(
                name=name,
                run_type="chain",
                inputs=safe_inputs,
                project_name=project_name,
                metadata=dict(metadata or {}),
            ) as run:
                handle = _TraceSpanHandle(run_tree=run, metadata=metadata)
                yield handle
        finally:
            _TRACE_REDACT_CTX.reset(token)

    @contextmanager
    def step(
        self,
        step_name: str,
        run_type: str = "chain",
        inputs: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Iterable[_TraceSpanHandle]:
        """Creates a redacted child step under the active root pipeline trace."""
        ls_trace = _get_langsmith_trace_cm()
        if ls_trace is None:
            yield _TraceSpanHandle(run_tree=None, metadata=metadata)
            return

        project_name = os.getenv("LANGCHAIN_PROJECT", self.project)
        safe_inputs = hide_inputs(inputs or {})
        with ls_trace(
            name=step_name,
            run_type=run_type,
            inputs=safe_inputs,
            project_name=project_name,
            metadata=dict(metadata or {}),
        ) as run:
            yield _TraceSpanHandle(run_tree=run, metadata=metadata)

    def log_event(self, step_name: str, inputs: dict, outputs: dict, metadata: Optional[dict] = None):
        if not is_tracing_enabled():
            return
        ls_trace = _get_langsmith_trace_cm()
        if ls_trace is None:
            return
        with ls_trace(
            name=step_name,
            run_type="chain",
            inputs=hide_inputs(inputs),
            project_name=os.getenv("LANGCHAIN_PROJECT", self.project),
            metadata=dict(metadata or {}),
        ) as run:
            try:
                run.end(outputs=hide_outputs(outputs))
            except Exception:
                pass


def get_tracer():
    return AgentTracer()
