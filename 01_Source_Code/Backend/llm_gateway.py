"""
Centralized Gemini LLM Gateway for SamadhanAI.

Every Gemini call in the project routes through this module, providing:
1. Configurable sliding-window RPM rate limiting from .env (default 10 RPM, below 15 RPM free limit).
2. Hard per-call wall-clock timeout (6-8s, default 7.0s from .env).
3. At most 1 retry, strictly for transient errors, with short jittered backoff.
4. Circuit breaker: after 3 consecutive failures (429, timeout, SSL/network), opens for 60s
   and routes immediately to the deterministic rule-based fallback.
5. Ordered model fallback chain (GEMINI_MODEL -> GEMINI_FALLBACK_MODEL) + startup model verification.
6. Prompt response cache for identical prompts.
7. Audit logging helper recording model="rule-based-fallback" and the exact fallback reason.
8. Live health state ("ok" | "degraded" | "open-circuit") for /api/health.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import ssl
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from typing import Any, Deque, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

logger = logging.getLogger("samadhanai.llm_gateway")

FALLBACK_MODEL_TAG = "rule-based-fallback"


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return max(minimum, int(float(str(raw).strip())))
    except (ValueError, TypeError):
        return default


def _env_float(name: str, default: float, low: float = 1.0, high: float = 60.0) -> float:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        val = float(str(raw).strip())
        return max(low, min(high, val))
    except (ValueError, TypeError):
        return default


def _is_key_configured(api_key: str) -> bool:
    k = (api_key or "").strip()
    return bool(k and not k.startswith("your_") and k.lower() not in ("off", "disabled", "none"))


def _is_mock_client(client: Any) -> bool:
    if client is None:
        return False
    cls_name = type(client).__name__
    return "Mock" in cls_name or hasattr(client, "_mock_return_value")


def _classify_error(exc: Exception) -> Tuple[str, bool, bool]:
    """
    Classify an exception into (reason_code, is_transient_retryable, trips_circuit_breaker).
    - 429 / quota exhausted: no retry, trips circuit breaker.
    - Timeout / SSL / connection / 5xx: 1 transient retry allowed, trips circuit breaker.
    - Model not found (404) / invalid argument (400): no retry, tries fallback model.
    """
    if isinstance(exc, (FuturesTimeoutError, TimeoutError)):
        return "timeout", True, True
    if isinstance(exc, ssl.SSLError):
        return "ssl_error", True, True

    msg = str(exc or "").lower()
    if "429" in msg or "resource_exhausted" in msg or "quota" in msg or "rate limit" in msg:
        return "rate_limit_429", False, True
    if "ssl" in msg or "certificate" in msg or "tls" in msg or "eof occurred in violation of protocol" in msg:
        return "ssl_error", True, True
    if "timeout" in msg or "timed out" in msg or "deadline" in msg:
        return "timeout", True, True
    if any(tok in msg for tok in ("503", "502", "504", "unavailable", "connection reset", "connection aborted", "getaddrinfo", "connectionerror")):
        return "transient_network_error", True, True
    if "404" in msg or "not found" in msg or "not_found" in msg:
        return "model_not_found", False, False
    if "401" in msg or "403" in msg or "api_key" in msg or "permission" in msg:
        return "auth_error", False, True
    return f"gemini_error:{type(exc).__name__}", False, True


@dataclass
class GatewayResult:
    ok: bool
    text: Optional[str] = None
    model_used: str = FALLBACK_MODEL_TAG
    fallback_reason: Optional[str] = None
    cached: bool = False
    latency_ms: float = 0.0
    parsed_json: Optional[Dict[str, Any]] = None
    raw_response: Any = None


class LLMGateway:
    """Thread-safe centralized Gemini gateway with rate-limiting, timeout, retry, circuit breaker, and caching."""

    def __init__(self):
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="llm_gateway")
        self._request_timestamps: Deque[float] = deque()
        self._cache: OrderedDict[str, Tuple[float, str, str]] = OrderedDict()  # key -> (expires_at, text, model)
        self._consecutive_failures: int = 0
        self._circuit_open_until: float = 0.0
        self._last_failure_reason: Optional[str] = None
        self._last_failure_at: Optional[float] = None
        self._total_calls: int = 0
        self._total_fallbacks: int = 0
        self._total_cache_hits: int = 0
        self._client: Any = None
        self._client_api_key: str = ""
        self._startup_model_check: Dict[str, Any] = {
            "checked": False,
            "verified_models": [],
            "missing_models": [],
            "note": "not_checked_yet",
        }

    def reload_config(self) -> Dict[str, Any]:
        return {
            "rpm_limit": _env_int("GEMINI_RPM", 10, minimum=1),
            "timeout_seconds": _env_float("GEMINI_TIMEOUT_SECONDS", 7.0, low=6.0, high=8.0),
            "circuit_open_seconds": _env_float("GEMINI_CIRCUIT_OPEN_SECONDS", 60.0, low=5.0, high=600.0),
            "failure_threshold": _env_int("GEMINI_CB_FAILURE_THRESHOLD", 3, minimum=1),
            "cache_ttl_seconds": _env_float("GEMINI_CACHE_TTL_SECONDS", 300.0, low=10.0, high=3600.0),
            "cache_max_entries": _env_int("GEMINI_CACHE_MAX_ENTRIES", 512, minimum=16),
        }

    def reset_state(self, clear_cache: bool = True):
        """Reset circuit breaker, rate limiter, and optional prompt cache (useful for tests/resets)."""
        with self._lock:
            self._request_timestamps.clear()
            self._consecutive_failures = 0
            self._circuit_open_until = 0.0
            self._last_failure_reason = None
            self._last_failure_at = None
            if clear_cache:
                self._cache.clear()

    def get_client(self, force_reinit: bool = False) -> Any:
        api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        if not _is_key_configured(api_key):
            self._client = None
            self._client_api_key = ""
            return None
        with self._lock:
            if self._client is None or force_reinit or api_key != self._client_api_key:
                try:
                    from google import genai
                    timeout_s = _env_float("GEMINI_TIMEOUT_SECONDS", 7.0, low=6.0, high=8.0)
                    # google-genai rejects server deadlines < 10s with 400 INVALID_ARGUMENT; keep HTTP timeout >= 10s
                    # while enforcing the strict 6-8s client timeout via ThreadPoolExecutor future.result(timeout=...).
                    try:
                        self._client = genai.Client(
                            api_key=api_key,
                            http_options={"timeout": int(max(10.0, timeout_s) * 1000)},
                        )
                    except Exception:
                        self._client = genai.Client(api_key=api_key)
                    self._client_api_key = api_key
                except Exception as e:
                    logger.warning("Failed to initialize Gemini client: %s", e)
                    self._client = None
                    self._client_api_key = ""
            return self._client

    def verify_models_on_startup(self, timeout_seconds: float = 5.0) -> Dict[str, Any]:
        """Verify on startup that configured primary and fallback models exist for the API key."""
        models_to_check = get_gemini_candidate_models()
        client = self.get_client()
        if not client:
            status = {
                "checked": False,
                "configured_models": models_to_check,
                "verified_models": [],
                "missing_models": [],
                "note": "api_key_not_configured",
            }
            self._startup_model_check = status
            return status

        def _list_models():
            names = []
            for m in client.models.list():
                raw_name = getattr(m, "name", "") or ""
                short_name = raw_name.split("/")[-1] if "/" in raw_name else raw_name
                if short_name:
                    names.append(short_name)
                if raw_name:
                    names.append(raw_name)
            return set(names)

        try:
            future = self._executor.submit(_list_models)
            available = future.result(timeout=timeout_seconds)
            verified = [m for m in models_to_check if m in available or f"models/{m}" in available]
            missing = [m for m in models_to_check if m not in verified]
            if missing:
                logger.warning("Configured Gemini model(s) not found for key: %s (verified=%s)", missing, verified)
            else:
                logger.info("Configured Gemini models verified: %s", verified)
            status = {
                "checked": True,
                "configured_models": models_to_check,
                "verified_models": verified,
                "missing_models": missing,
                "note": "ok" if not missing else f"missing_models:{','.join(missing)}",
            }
        except Exception as e:
            logger.warning("Startup Gemini model check skipped/failed: %s", e)
            status = {
                "checked": False,
                "configured_models": models_to_check,
                "verified_models": [],
                "missing_models": [],
                "note": f"startup_check_error:{type(e).__name__}",
            }
        self._startup_model_check = status
        return status

    def _is_circuit_open(self) -> Tuple[bool, float]:
        with self._lock:
            now = time.monotonic()
            if self._circuit_open_until > now:
                return True, round(self._circuit_open_until - now, 2)
            return False, 0.0

    def _check_and_consume_rpm(self, rpm_limit: int) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            while self._request_timestamps and self._request_timestamps[0] < cutoff:
                self._request_timestamps.popleft()
            if len(self._request_timestamps) >= rpm_limit:
                return False, len(self._request_timestamps)
            self._request_timestamps.append(now)
            return True, len(self._request_timestamps)

    def _record_success(self):
        with self._lock:
            self._consecutive_failures = 0
            self._circuit_open_until = 0.0

    def _record_failure(self, reason: str, trips_breaker: bool, cfg: Dict[str, Any]):
        with self._lock:
            self._total_fallbacks += 1
            self._last_failure_reason = reason
            self._last_failure_at = time.monotonic()
            if trips_breaker:
                self._consecutive_failures += 1
                if self._consecutive_failures >= cfg["failure_threshold"]:
                    self._circuit_open_until = time.monotonic() + cfg["circuit_open_seconds"]
                    logger.warning(
                        "LLM Gateway circuit breaker OPENED for %.0fs after %d consecutive failures (last=%s)",
                        cfg["circuit_open_seconds"],
                        self._consecutive_failures,
                        reason,
                    )

    def _make_cache_key(
        self,
        purpose: str,
        model_chain: List[str],
        contents: Any,
        client: Any,
    ) -> Optional[str]:
        if not isinstance(contents, str):
            # Only cache plain-text prompts (not raw binary audio payloads)
            return None
        scope = f"mock:{id(client)}" if _is_mock_client(client) else "live"
        payload = json.dumps(
            {"purpose": purpose, "models": model_chain, "prompt": contents, "scope": scope},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _cache_get(self, key: Optional[str]) -> Optional[Tuple[str, str]]:
        if not key:
            return None
        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if not entry:
                return None
            expires_at, text, model_used = entry
            if expires_at < now:
                del self._cache[key]
                return None
            self._cache.move_to_end(key)
            self._total_cache_hits += 1
            return text, model_used

    def _cache_put(self, key: Optional[str], text: str, model_used: str, cfg: Dict[str, Any]):
        if not key or not text:
            return
        expires_at = time.monotonic() + cfg["cache_ttl_seconds"]
        with self._lock:
            self._cache[key] = (expires_at, text, model_used)
            self._cache.move_to_end(key)
            while len(self._cache) > cfg["cache_max_entries"]:
                self._cache.popitem(last=False)

    def _call_with_timeout(self, fn, timeout_seconds: float):
        future = self._executor.submit(fn)
        return future.result(timeout=timeout_seconds)

    def generate_text(
        self,
        contents: Any,
        *,
        purpose: str = "general",
        primary_model: Optional[str] = None,
        client_override: Any = ...,
        config: Optional[Dict[str, Any]] = None,
        expect_json: bool = False,
        timeout_seconds: Optional[float] = None,
        use_cache: bool = True,
        db: Optional[Session] = None,
        grievance_id: Optional[str] = None,
        audit_action: str = "LLM_GATEWAY_FALLBACK",
    ) -> GatewayResult:
        """
        Execute a Gemini generate_content call with rate limiting, timeout, single transient retry,
        circuit breaker, model fallback chain, prompt cache, and fallback audit logging.
        """
        t0 = time.perf_counter()
        cfg = self.reload_config()
        eff_timeout = float(timeout_seconds) if timeout_seconds is not None else cfg["timeout_seconds"]
        model_chain = get_gemini_candidate_models(primary_model)

        with self._lock:
            self._total_calls += 1

        # Resolve client (respect explicit client_override=None from tests)
        if client_override is ...:
            client = self.get_client()
        else:
            client = client_override

        if client is None:
            reason = "gemini_client_unconfigured"
            self._record_fallback_only(reason)
            self.record_fallback_audit(db, grievance_id, audit_action, reason)
            return GatewayResult(
                ok=False,
                model_used=FALLBACK_MODEL_TAG,
                fallback_reason=reason,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )

        # Prompt cache check (before circuit breaker / RPM check so cached identical prompts succeed fast)
        cache_key = self._make_cache_key(purpose, model_chain, contents, client) if use_cache else None
        if cache_key:
            cached = self._cache_get(cache_key)
            if cached is not None:
                c_text, c_model = cached
                parsed = self._try_parse_json(c_text) if expect_json else None
                if not expect_json or parsed is not None:
                    return GatewayResult(
                        ok=True,
                        text=c_text,
                        model_used=c_model,
                        cached=True,
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                        parsed_json=parsed,
                    )

        # Circuit breaker check
        is_open, remaining_s = self._is_circuit_open()
        if is_open:
            reason = f"circuit_breaker_open ({remaining_s:.1f}s remaining)"
            self._record_fallback_only(reason)
            self.record_fallback_audit(db, grievance_id, audit_action, reason)
            return GatewayResult(
                ok=False,
                model_used=FALLBACK_MODEL_TAG,
                fallback_reason=reason,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )

        # Rate limiter check (non-blocking fail-fast so tickets never stall beyond 2s)
        allowed, used_rpm = self._check_and_consume_rpm(cfg["rpm_limit"])
        if not allowed:
            reason = f"rpm_limit_exceeded ({used_rpm}/{cfg['rpm_limit']} rpm)"
            self._record_fallback_only(reason)
            self.record_fallback_audit(db, grievance_id, audit_action, reason)
            return GatewayResult(
                ok=False,
                model_used=FALLBACK_MODEL_TAG,
                fallback_reason=reason,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )

        last_reason = "unknown_error"
        last_trips_breaker = True

        for candidate_model in model_chain:
            max_attempts = 2  # initial attempt + at most 1 retry for transient errors
            for attempt in range(max_attempts):
                try:
                    def _invoke():
                        kwargs: Dict[str, Any] = {"model": candidate_model, "contents": contents}
                        if config is not None:
                            kwargs["config"] = config
                        return client.models.generate_content(**kwargs)

                    resp = self._call_with_timeout(_invoke, eff_timeout)

                    # Support tool-calling responses that have function_calls without text
                    has_fn_calls = bool(getattr(resp, "function_calls", None)) if resp else False
                    raw_text = (getattr(resp, "text", None) or "").strip() if resp else ""

                    if not resp or (not raw_text and not has_fn_calls):
                        last_reason = f"empty_response ({candidate_model})"
                        last_trips_breaker = False
                        break  # Do not retry empty responses

                    if expect_json:
                        parsed = self._try_parse_json(raw_text)
                        if parsed is None:
                            last_reason = f"malformed_json ({candidate_model})"
                            last_trips_breaker = False
                            break
                    else:
                        parsed = None

                    # Success!
                    self._record_success()
                    if cache_key and raw_text:
                        self._cache_put(cache_key, raw_text, candidate_model, cfg)
                    return GatewayResult(
                        ok=True,
                        text=raw_text,
                        model_used=candidate_model,
                        cached=False,
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                        parsed_json=parsed,
                        raw_response=resp,
                    )
                except Exception as exc:
                    reason_code, retryable, trips_breaker = _classify_error(exc)
                    last_reason = f"{reason_code} ({candidate_model}): {str(exc)[:140]}"
                    last_trips_breaker = trips_breaker
                    logger.warning("Gemini gateway call failed [attempt %d/%d]: %s", attempt + 1, max_attempts, last_reason)

                    if retryable and attempt == 0:
                        # Short jittered backoff (150-400 ms); no long waits
                        time.sleep(random.uniform(0.15, 0.40))
                        continue
                    break

            # If rate-limited (429) or timed out, stop trying extra models in the same burst so we stay < 2s / respect quota
            if last_reason.startswith("rate_limit_429") or last_reason.startswith("timeout"):
                break

        self._record_failure(last_reason, trips_breaker=last_trips_breaker, cfg=cfg)
        self.record_fallback_audit(db, grievance_id, audit_action, last_reason)
        return GatewayResult(
            ok=False,
            model_used=FALLBACK_MODEL_TAG,
            fallback_reason=last_reason,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )

    def embed_texts(
        self,
        texts: List[str],
        *,
        model: str = "models/gemini-embedding-001",
        client_override: Any = ...,
        timeout_seconds: Optional[float] = None,
    ) -> Optional[List[List[float]]]:
        """Route Gemini embeddings through the same rate limiter, timeout, and circuit breaker."""
        cfg = self.reload_config()
        eff_timeout = float(timeout_seconds) if timeout_seconds is not None else cfg["timeout_seconds"]
        client = self.get_client() if client_override is ... else client_override
        if client is None:
            return None

        is_open, _ = self._is_circuit_open()
        if is_open:
            return None

        allowed, _ = self._check_and_consume_rpm(cfg["rpm_limit"])
        if not allowed:
            return None

        try:
            def _invoke():
                return client.models.embed_content(model=model, contents=texts)

            result = self._call_with_timeout(_invoke, eff_timeout)
            self._record_success()
            return [e.values for e in result.embeddings]
        except Exception as exc:
            reason_code, _retryable, trips_breaker = _classify_error(exc)
            self._record_failure(f"embed_{reason_code}: {str(exc)[:100]}", trips_breaker=trips_breaker, cfg=cfg)
            return None

    def _record_fallback_only(self, reason: str):
        with self._lock:
            self._total_fallbacks += 1
            self._last_failure_reason = reason
            self._last_failure_at = time.monotonic()

    @staticmethod
    def _try_parse_json(raw_text: str) -> Optional[Dict[str, Any]]:
        if not raw_text:
            return None
        m = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if not m:
            return None
        try:
            parsed = json.loads(m.group(0))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    @staticmethod
    def record_fallback_audit(
        db: Optional[Session],
        grievance_id: Optional[str],
        tool_action: str,
        reason: str,
        policy_rule: str = "GEMINI_GATEWAY_FALLBACK",
    ) -> None:
        """Write an AuditLog row with model='rule-based-fallback' and the fallback reason."""
        if db is None:
            return
        try:
            from agents.audit_logger import AuditLogger
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=grievance_id,
                tool_action=tool_action,
                policy_rule=policy_rule,
                reasoning=f"Fallback to deterministic rule-based path. Reason: {reason}",
                confidence=None,
                model=FALLBACK_MODEL_TAG,
            )
        except Exception as e:
            logger.warning("Failed to write fallback audit log: %s", e)

    def get_health_status(self) -> Dict[str, Any]:
        """Return live LLM state ('ok' | 'degraded' | 'open-circuit') and diagnostics for /api/health."""
        cfg = self.reload_config()
        now = time.monotonic()
        cutoff = now - 60.0
        api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        key_ok = _is_key_configured(api_key)

        with self._lock:
            while self._request_timestamps and self._request_timestamps[0] < cutoff:
                self._request_timestamps.popleft()
            rpm_used = len(self._request_timestamps)
            is_open = self._circuit_open_until > now
            open_remaining = round(max(0.0, self._circuit_open_until - now), 2) if is_open else 0.0
            consec_failures = self._consecutive_failures
            last_reason = self._last_failure_reason
            total_calls = self._total_calls
            total_fallbacks = self._total_fallbacks
            cache_hits = self._total_cache_hits
            cache_size = len(self._cache)

        missing_models = self._startup_model_check.get("missing_models") or []
        if is_open:
            state = "open-circuit"
        elif not key_ok or consec_failures > 0 or bool(missing_models):
            state = "degraded"
        else:
            state = "ok"

        return {
            "state": state,
            "api_key_configured": key_ok,
            "primary_model": get_gemini_model(),
            "fallback_model": get_gemini_fallback_model() or None,
            "model_chain": get_gemini_candidate_models(),
            "rpm_limit": cfg["rpm_limit"],
            "rpm_used_last_60s": rpm_used,
            "timeout_seconds": cfg["timeout_seconds"],
            "consecutive_failures": consec_failures,
            "circuit_open_remaining_seconds": open_remaining,
            "last_failure_reason": last_reason,
            "total_calls": total_calls,
            "total_fallbacks": total_fallbacks,
            "cache_hits": cache_hits,
            "cache_entries": cache_size,
            "startup_model_check": self._startup_model_check,
        }


_SHARED_GATEWAY: Optional[LLMGateway] = None
_GATEWAY_LOCK = threading.Lock()


def get_llm_gateway() -> LLMGateway:
    global _SHARED_GATEWAY
    if _SHARED_GATEWAY is None:
        with _GATEWAY_LOCK:
            if _SHARED_GATEWAY is None:
                _SHARED_GATEWAY = LLMGateway()
    return _SHARED_GATEWAY


# Imported after get_llm_gateway/FALLBACK_MODEL_TAG are defined to avoid a circular import
# when callers import llm_gateway before agents/__init__.py (which imports intake_agent -> llm_gateway).
from agents.gemini_config import (  # noqa: E402
    get_gemini_candidate_models,
    get_gemini_fallback_model,
    get_gemini_model,
)
