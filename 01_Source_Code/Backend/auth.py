import os
import re
import hmac
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from fastapi import Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models import User, AuthSession, LoginAttempt, Department


PBKDF2_ITERATIONS = 200_000
MAX_FAILED_LOGINS = 5


def _get_env_int(name: str, default: int) -> int:
    val = os.getenv(name)
    if val is None:
        return default
    try:
        return max(1, int(str(val).strip()))
    except (ValueError, TypeError):
        return default


def normalize_contact(contact: Optional[str]) -> str:
    raw = (contact or "").strip()
    if not raw:
        return ""
    if re.search(r"[A-Za-z]", raw):
        return raw.lower()
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("91"):
        return digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        return digits[1:]
    return digits if len(digits) >= 6 else raw.lower()


def contact_lookup_candidates(identifier: Optional[str]) -> list:
    raw = (identifier or "").strip()
    if not raw:
        return []
    norm = normalize_contact(raw)
    candidates = [raw.lower()]
    if norm and norm not in candidates:
        candidates.append(norm)
    if norm.isdigit() and len(norm) == 10:
        for pref in ("91" + norm, "0" + norm):
            if pref not in candidates:
                candidates.append(pref)
    return candidates


def hash_contact(contact: Optional[str]) -> Optional[str]:
    norm = normalize_contact(contact)
    if not norm:
        return None
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password cannot be empty")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: Optional[str], stored_hash: Optional[str]) -> bool:
    if not password or not stored_hash:
        return False
    h = stored_hash.strip()
    if not h or h.startswith("your_"):
        return False

    # 1. PBKDF2-SHA256 format: pbkdf2_sha256$200000$<salt_hex>$<digest_hex>
    if h.startswith("pbkdf2_sha256$"):
        parts = h.split("$")
        if len(parts) != 4:
            return False
        try:
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[2])
            expected = bytes.fromhex(parts[3])
            actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
            return hmac.compare_digest(actual, expected)
        except Exception:
            return False

    # 2. Raw SHA-256 hex digest (or sha256$<hex>) — never accepts plaintext
    if h.startswith("sha256$"):
        hex_part = h.split("$", 1)[1].strip().lower()
    elif len(h) == 64 and all(c in "0123456789abcdefABCDEF" for c in h):
        hex_part = h.lower()
    else:
        return False

    actual_hex = hashlib.sha256(password.encode("utf-8")).hexdigest().lower()
    return hmac.compare_digest(actual_hex, hex_part)


class AuthPrincipal(BaseModel):
    user_id: str
    role: str
    name: str
    username: str
    phone: Optional[str] = None
    email: Optional[str] = None
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    must_change_password: bool = False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _parse_dt(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(str(dt_str).split(".")[0], fmt)
        except ValueError:
            pass
    return None


def _attempt_keys(identifier: str, request: Optional[Request] = None) -> list:
    ident_norm = normalize_contact(identifier) or (identifier or "").strip().lower()
    keys = [f"acct:{ident_norm}"]
    if request and request.client and request.client.host:
        keys.append(f"ip:{request.client.host}:{ident_norm}")
    return keys


def check_login_lockout(db: Session, identifier: str, request: Optional[Request] = None) -> None:
    now = datetime.now()
    for key in _attempt_keys(identifier, request):
        row = db.query(LoginAttempt).filter(LoginAttempt.attempt_key == key).first()
        if row and row.locked_until:
            locked_dt = _parse_dt(row.locked_until)
            if locked_dt and now < locked_dt:
                remaining = int((locked_dt - now).total_seconds())
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many failed login attempts. Account locked for {max(1, remaining // 60)} min ({remaining}s).",
                )


def record_login_failure(db: Session, identifier: str, request: Optional[Request] = None) -> None:
    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    lockout_secs = _get_env_int("AUTH_LOCKOUT_SECONDS", 900)

    for key in _attempt_keys(identifier, request):
        row = db.query(LoginAttempt).filter(LoginAttempt.attempt_key == key).first()
        if not row:
            row = LoginAttempt(attempt_key=key, fail_count=1, locked_until=None, last_attempt_at=now_str)
            db.add(row)
        else:
            # Reset stale window if previous lock already expired
            if row.locked_until:
                locked_dt = _parse_dt(row.locked_until)
                if locked_dt and now >= locked_dt:
                    row.fail_count = 0
                    row.locked_until = None
            row.fail_count += 1
            row.last_attempt_at = now_str
            if row.fail_count >= MAX_FAILED_LOGINS:
                row.locked_until = (now + timedelta(seconds=lockout_secs)).strftime("%Y-%m-%d %H:%M:%S")
    db.commit()


def clear_login_failures(db: Session, identifier: str, request: Optional[Request] = None) -> None:
    for key in _attempt_keys(identifier, request):
        row = db.query(LoginAttempt).filter(LoginAttempt.attempt_key == key).first()
        if row:
            row.fail_count = 0
            row.locked_until = None
    db.commit()


def _clean_env(name: str) -> str:
    val = os.getenv(name, "").strip()
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        val = val[1:-1].strip()
    return val


def authenticate_env_role(identifier: str, password: str) -> Optional[AuthPrincipal]:
    ident = (identifier or "").strip()
    if not ident or not password:
        return None

    admin_user = _clean_env("ADMIN_USERNAME")
    admin_hash = _clean_env("ADMIN_PASSWORD_HASH")
    ident_bytes = ident.lower().encode("utf-8")
    if admin_user and hmac.compare_digest(ident_bytes, admin_user.lower().encode("utf-8")) and verify_password(password, admin_hash):
        return AuthPrincipal(
            user_id="ENV-ADMIN",
            role="admin",
            name="District System Administrator",
            username=admin_user,
        )

    dev_user = _clean_env("DEV_USERNAME")
    dev_hash = _clean_env("DEV_PASSWORD_HASH")
    if dev_user and hmac.compare_digest(ident_bytes, dev_user.lower().encode("utf-8")) and verify_password(password, dev_hash):
        return AuthPrincipal(
            user_id="ENV-DEV",
            role="developer",
            name="System Developer",
            username=dev_user,
        )

    return None


def create_auth_session(db: Session, principal: AuthPrincipal) -> str:
    raw_token = secrets.token_urlsafe(32)
    now = datetime.now()
    ttl_minutes = _get_env_int("AUTH_TOKEN_TTL_MINUTES", 30)
    expires_at = (now + timedelta(minutes=ttl_minutes)).strftime("%Y-%m-%d %H:%M:%S")

    session_row = AuthSession(
        token_hash=_hash_token(raw_token),
        user_id=principal.user_id,
        role=principal.role,
        username=principal.username,
        display_name=principal.name,
        department_id=principal.department_id,
        expires_at=expires_at,
        revoked=False,
        created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(session_row)
    db.commit()
    return raw_token


def revoke_token(db: Session, authorization: Optional[str]) -> bool:
    if not authorization or not authorization.lower().startswith("bearer "):
        return False
    raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        return False
    sess = db.query(AuthSession).filter(AuthSession.token_hash == _hash_token(raw_token)).first()
    if sess:
        sess.revoked = True
        db.commit()
        return True
    return False


def revoke_user_sessions(db: Session, user_id: str) -> None:
    db.query(AuthSession).filter(AuthSession.user_id == user_id, AuthSession.revoked == False).update({"revoked": True})
    db.commit()


def get_current_user(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> AuthPrincipal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required (Bearer token missing).",
        )
    raw_token = authorization.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    sess = (
        db.query(AuthSession)
        .filter(AuthSession.token_hash == _hash_token(raw_token), AuthSession.revoked == False)
        .first()
    )
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or revoked. Please log in again.",
        )

    now = datetime.now()
    exp_dt = _parse_dt(sess.expires_at)
    if exp_dt and now > exp_dt:
        sess.revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired after 30 minutes of inactivity. Please log in again.",
        )

    # Sliding 30-minute idle window: extend expires_at if >60s has elapsed since last extension
    ttl_minutes = _get_env_int("AUTH_TOKEN_TTL_MINUTES", 30)
    if exp_dt is None or (exp_dt - now) < timedelta(minutes=max(1, ttl_minutes - 1)):
        sess.expires_at = (now + timedelta(minutes=ttl_minutes)).strftime("%Y-%m-%d %H:%M:%S")
        db.commit()

    phone = None
    email = None
    dept_id = sess.department_id
    dept_name = None
    display_name = sess.display_name
    must_change_password = False
    if sess.role in ("citizen", "officer", "field_worker"):
        user_row = db.query(User).filter(User.user_id == sess.user_id).first()
        if not user_row or not user_row.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is disabled or unavailable.",
            )
        phone = user_row.phone
        email = getattr(user_row, "email", None)
        dept_id = user_row.department_id
        display_name = user_row.name
        must_change_password = bool(getattr(user_row, "must_change_password", False))
    elif sess.role in ("supervisor", "senior"):
        user_row = db.query(User).filter(User.user_id == sess.user_id).first()
        if user_row:
            if not user_row.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account is disabled or unavailable.",
                )
            phone = user_row.phone
            email = getattr(user_row, "email", None)
            dept_id = user_row.department_id
            display_name = user_row.name
            must_change_password = bool(getattr(user_row, "must_change_password", False))

    if dept_id:
        dept_obj = db.query(Department).filter(Department.department_id == dept_id).first()
        if dept_obj:
            dept_name = dept_obj.department_name

    return AuthPrincipal(
        user_id=sess.user_id,
        role=sess.role,
        name=display_name,
        username=sess.username,
        phone=phone,
        email=email,
        department_id=dept_id,
        department_name=dept_name,
        must_change_password=must_change_password,
    )


def create_guest_session(db: Session) -> tuple[str, AuthPrincipal]:
    """Create a read-only guest session token for public feed, FAQ, and ticket tracking."""
    guest_id = f"GUEST-{secrets.token_hex(6).upper()}"
    principal = AuthPrincipal(
        user_id=guest_id,
        role="guest",
        name="Guest Citizen",
        username=guest_id.lower(),
    )
    token = create_auth_session(db, principal)
    return token, principal


def require_roles(*allowed_roles: str):
    allowed = set(allowed_roles)

    def _checker(current_user: AuthPrincipal = Depends(get_current_user)) -> AuthPrincipal:
        if current_user.must_change_password:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Password change required before accessing portal resources.",
            )
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not authorized for this resource.",
            )
        return current_user

    return _checker


def require_roles_or_mcp_service(
    *allowed_roles: str,
    unauth_status_code: int = status.HTTP_401_UNAUTHORIZED,
):
    """
    Accepts either a valid user session whose role is in allowed_roles OR
    'Authorization: Bearer <MCP_SERVICE_TOKEN>' via constant-time compare.
    Disabled when MCP_SERVICE_TOKEN is empty.
    """
    allowed = set(allowed_roles)

    def _checker(
        authorization: Optional[str] = Header(None),
        db: Session = Depends(get_db),
    ) -> AuthPrincipal:
        mcp_token = os.getenv("MCP_SERVICE_TOKEN", "").strip()
        if mcp_token and authorization and authorization.lower().startswith("bearer "):
            raw_token = authorization.split(" ", 1)[1].strip()
            if raw_token and hmac.compare_digest(raw_token.encode("utf-8"), mcp_token.encode("utf-8")):
                return AuthPrincipal(
                    user_id="MCP-SERVICE",
                    role="mcp_service",
                    name="MCP Service",
                    username="mcp-service",
                )
        try:
            principal = get_current_user(authorization=authorization, db=db)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_401_UNAUTHORIZED and unauth_status_code != status.HTTP_401_UNAUTHORIZED:
                raise HTTPException(status_code=unauth_status_code, detail=exc.detail)
            raise
        if principal.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{principal.role}' is not authorized for this resource.",
            )
        return principal

    return _checker


def mask_ticket_for_developer(ticket_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Masks protected citizen details and strips answer photos/GPS for developer role."""
    masked = dict(ticket_dict)
    masked["photo_url"] = None
    masked["gps_latitude"] = None
    masked["gps_longitude"] = None
    masked["gps_address"] = None
    if masked.get("sensitive") or masked.get("identity_hiding"):
        masked["citizen_name"] = "[ANONYMOUS_CITIZEN]"
        masked["citizen_contact"] = "[CONFIDENTIAL_PROTECTED]"
        masked["citizen_user_id"] = "[PROTECTED_USER_ID]"
        masked["broad_location_locality"] = "[REDACTED_LOCALITY]"
        masked["complaint_text"] = "[PROTECTED_CITIZEN_COMPLAINT_MASKED]"
        masked["original_complaint_text"] = "[PROTECTED_CITIZEN_COMPLAINT_MASKED]"
        masked["original_text"] = "[PROTECTED_CITIZEN_COMPLAINT_MASKED]"
    return masked
