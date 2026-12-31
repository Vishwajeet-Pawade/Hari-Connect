import os
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv

# Load backend/.env without overriding process environment
env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path, override=False)


def normalize_database_url(raw_url: str) -> str:
    url = (raw_url or "").strip()
    if not url:
        return ""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def is_sqlite_url(url: str) -> bool:
    return str(url or "").strip().lower().startswith("sqlite")


def resolve_database_url() -> tuple[str, str]:
    """
    Returns (sqlalchemy_url, sqlite_file_path_or_empty).
    Uses DATABASE_URL when configured (PostgreSQL online or explicit URL),
    otherwise falls back to local SQLite DB_PATH.
    """
    env_db_url = normalize_database_url(os.getenv("DATABASE_URL", ""))
    if env_db_url:
        if env_db_url.startswith("sqlite:///"):
            raw_path = env_db_url[len("sqlite:///"):]
            return env_db_url, str(Path(raw_path).resolve()) if raw_path else ""
        return env_db_url, ""

    db_path = os.getenv("DB_PATH", "./grievance.db")
    if not os.path.isabs(db_path):
        db_path = str((Path(__file__).resolve().parent / db_path).resolve())
    return f"sqlite:///{db_path}", db_path


def _attach_sqlite_pragmas(target_engine):
    """Enable SQLite WAL mode, busy_timeout, and safe concurrency pragmas on every connection."""
    @event.listens_for(target_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=15000;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
        except Exception:
            pass
        finally:
            cursor.close()


def create_configured_engine(url: str):
    if is_sqlite_url(url):
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30.0},
            pool_size=50,
            max_overflow=50,
            pool_timeout=30,
        )
        _attach_sqlite_pragmas(eng)
        return eng
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=20,
        max_overflow=30,
        pool_timeout=30,
    )


SQLALCHEMY_DATABASE_URL, DB_PATH = resolve_database_url()
engine = create_configured_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def configure_db(db_path_or_url: str):
    """
    Dynamically rebinds engine and SessionLocal to a specified SQLite file path
    or SQLAlchemy DATABASE_URL (e.g. PostgreSQL). Used in tests for isolation.
    """
    global DB_PATH, SQLALCHEMY_DATABASE_URL, engine, SessionLocal
    raw = str(db_path_or_url).strip()
    if "://" in raw:
        SQLALCHEMY_DATABASE_URL = normalize_database_url(raw)
        if SQLALCHEMY_DATABASE_URL.startswith("sqlite:///"):
            DB_PATH = str(Path(SQLALCHEMY_DATABASE_URL[len("sqlite:///"):]).resolve())
            os.environ["DB_PATH"] = DB_PATH
        else:
            DB_PATH = ""
        os.environ["DATABASE_URL"] = SQLALCHEMY_DATABASE_URL
    else:
        DB_PATH = str(Path(raw).resolve())
        os.environ["DB_PATH"] = DB_PATH
        os.environ.pop("DATABASE_URL", None)
        SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

    if engine is not None:
        try:
            engine.dispose()
        except Exception:
            pass
    engine = create_configured_engine(SQLALCHEMY_DATABASE_URL)
    SessionLocal.configure(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
