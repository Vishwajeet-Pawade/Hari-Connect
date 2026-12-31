import os
import sys
import uuid
import secrets
import hashlib
import tempfile
from datetime import datetime
from pathlib import Path
import pytest

# Ensure backend root and project root are in sys.path from any directory
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))
if str(backend_dir.parent) not in sys.path:
    sys.path.insert(1, str(backend_dir.parent))

# Path to the real production database
REAL_DB_PATH = (backend_dir / "grievance.db").resolve()

# Dedicated isolated temporary database file for the test session
_TEST_DB_NAME = f"test_grievance_{os.getpid()}_{uuid.uuid4().hex[:8]}.db"
TEST_DB_PATH = (Path(tempfile.gettempdir()) / _TEST_DB_NAME).resolve()
TEST_BACKTEST_JSON_PATH = (Path(tempfile.gettempdir()) / f"test_backtest_{os.getpid()}_{uuid.uuid4().hex[:8]}.json").resolve()

# Set environment variables BEFORE importing database or main
os.environ["DB_PATH"] = str(TEST_DB_PATH)
os.environ["BACKTEST_RESULTS_PATH"] = str(TEST_BACKTEST_JSON_PATH)
os.environ["PYTEST_CURRENT_TEST"] = "1"
# Block live Gemini calls during tests even if backend/.env has a real key
os.environ["GEMINI_API_KEY"] = ""
# Disable LangSmith tracing during tests (do not edit .env)
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_API_KEY"] = ""
os.environ["LANGSMITH_API_KEY"] = ""

# Now import database and configure it to strictly bind to the temporary test database
import database
database.configure_db(str(TEST_DB_PATH))

from database import engine, SessionLocal, Base
from action_models import Base as ActionBase
from models import LiveGrievance, AuditLog, User
from auth import hash_password
import main
from main import ensure_schema_migrations

# Also lock LLMGateway.get_client to None so tests cannot make live Gemini calls
# even if a test or helper calls load_dotenv(override=True)
import llm_gateway as _llm_gateway_mod
_llm_gateway_mod.LLMGateway.get_client = lambda self, force_reinit=False: None
_llm_gateway_mod.get_llm_gateway()._client = None

# Ensure main module references point directly to the isolated test database
main.engine = database.engine
main.SessionLocal = database.SessionLocal
main.DB_PATH = database.DB_PATH

# Ensure tables and migrations exist in the temporary database
Base.metadata.create_all(bind=database.engine)
ActionBase.metadata.create_all(bind=database.engine)
ensure_schema_migrations()

# Always seed the fresh isolated temp database from CSV data (never copy grievance.db)
from ingestion import ingest_csv_data
with database.SessionLocal() as init_db:
    ingest_csv_data(init_db, force_reload=True)

# Record initial hash of real grievance.db (if it exists) to verify zero writes
_REAL_DB_INITIAL_HASH = None
if REAL_DB_PATH.exists():
    _REAL_DB_INITIAL_HASH = hashlib.md5(REAL_DB_PATH.read_bytes()).hexdigest()

@pytest.fixture(scope="session", autouse=True)
def isolated_test_database_session():
    """
    Session-level fixture that ensures:
    1. Tests run against a temporary database in tempfile.gettempdir().
    2. The real grievance.db is strictly NEVER written to.
    3. Verifies hash integrity of the real grievance.db at session end.
    4. Cleans up the temporary database upon completion.
    """
    assert database.DB_PATH == str(TEST_DB_PATH), "database.DB_PATH is not pointing to temporary database!"
    assert str(REAL_DB_PATH) != str(TEST_DB_PATH), "Test database path must NOT equal real grievance.db!"
    
    yield
    
    # Session teardown:
    # 1. Verify real grievance.db was strictly untouched
    if _REAL_DB_INITIAL_HASH is not None and REAL_DB_PATH.exists():
        final_hash = hashlib.md5(REAL_DB_PATH.read_bytes()).hexdigest()
        assert final_hash == _REAL_DB_INITIAL_HASH, (
            "CRITICAL: Real grievance.db was modified during test run! "
            "Tests must strictly write only to the temporary database."
        )
    
    # 2. Dispose engine connection pool before deleting file
    try:
        database.engine.dispose()
    except Exception:
        pass
    
    # 3. Clean up temporary test database and backtest JSON
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except Exception:
            pass
    if TEST_BACKTEST_JSON_PATH.exists():
        try:
            TEST_BACKTEST_JSON_PATH.unlink()
        except Exception:
            pass

@pytest.fixture(autouse=True)
def clean_test_records():
    """Cleans up any test records prefixed with TEST- before and after each test in the temp db."""
    Base.metadata.create_all(bind=database.engine)
    ensure_schema_migrations()
    db = SessionLocal()
    try:
        db.query(AuditLog).filter(AuditLog.grievance_id.like("TEST-%")).delete(synchronize_session=False)
        db.query(LiveGrievance).filter(LiveGrievance.grievance_id.like("TEST-%")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()
    yield
    db = SessionLocal()
    try:
        db.query(AuditLog).filter(AuditLog.grievance_id.like("TEST-%")).delete(synchronize_session=False)
        db.query(LiveGrievance).filter(LiveGrievance.grievance_id.like("TEST-%")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()

@pytest.fixture
def db_session():
    """Provides a fresh database session for a test, strictly bound to the temp database."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def officer_headers():
    """Authenticates an officer account against the isolated temp DB and returns Bearer headers."""
    from fastapi.testclient import TestClient

    client = TestClient(main.app)
    suffix = uuid.uuid4().hex[:6]
    uname = f"test_officer_{suffix}"
    pw = secrets.token_urlsafe(16)
    db = SessionLocal()
    try:
        db.add(User(
            user_id=f"USR-TEST-OFF-{suffix.upper()}",
            role="officer",
            name="Test Duty Officer",
            username=uname,
            department_id="D001",
            password_hash=hash_password(pw),
            is_active=True,
            created_by="PYTEST",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))
        db.commit()
    finally:
        db.close()

    resp = client.post("/api/auth/login", json={
        "identifier": uname,
        "password": pw,
        "login_type": "officer"
    })
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture
def admin_headers(db_session):
    """Creates an isolated admin AuthSession in the temp DB without assuming any password."""
    from datetime import timedelta
    from models import AuthSession
    from auth import _hash_token

    token = secrets.token_urlsafe(32)
    now = datetime.now()
    db_session.add(
        AuthSession(
            token_hash=_hash_token(token),
            user_id="USR-TEST-ADMIN",
            role="admin",
            username="test_admin",
            display_name="Test Admin",
            department_id=None,
            expires_at=(now + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S"),
            revoked=False,
            created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    db_session.commit()
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def citizen_session():
    """Signs up an isolated citizen account via /api/auth/signup and returns headers + user."""
    from fastapi.testclient import TestClient

    client = TestClient(main.app)
    suffix = uuid.uuid4().hex[:4]
    phone = f"987654{int(suffix, 16) % 10000:04d}"
    resp = client.post("/api/auth/signup", json={
        "name": "Test Citizen",
        "phone": phone,
        "password": "CitizenPassword1!"
    })
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "headers": {"Authorization": f"Bearer {data['token']}"},
        "user": data["user"],
        "phone": phone
    }
