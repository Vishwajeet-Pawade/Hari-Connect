"""
One-command fresh start script for SamadhanAI (HackFusion 4.0):
  1. Install backend & frontend dependencies (optional --skip-install)
  2. Build React frontend production bundle into frontend/dist (optional --skip-build)
  3. Initialize an empty SQLite database (--fresh-db / --db), run schema migrations,
     ingest /data CSVs, index ChromaDB, and seed demo accounts + sample grievances
  4. Verify startup health & start Uvicorn server on http://localhost:8000 (optional --no-run)
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"


def _find_python() -> str:
    venv_win = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
    venv_nix = BACKEND_DIR / ".venv" / "bin" / "python"
    if venv_win.exists():
        return str(venv_win)
    if venv_nix.exists():
        return str(venv_nix)
    return sys.executable


def _run(cmd, cwd: Path):
    print(f"[fresh_start] Running: {' '.join(str(c) for c in cmd)} (cwd={cwd})")
    res = subprocess.run(cmd, cwd=str(cwd), check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(str(c) for c in cmd)}")


def init_and_seed_database(db_path: Path, fresh_db: bool = True) -> None:
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    if fresh_db:
        for suffix in ("", "-wal", "-shm"):
            p = Path(f"{db_path}{suffix}")
            if p.exists():
                p.unlink()
                print(f"[fresh_start] Removed existing DB artifact: {p}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DB_PATH"] = str(db_path)

    from dotenv import load_dotenv
    load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)

    import database
    database.configure_db(str(db_path))

    from action_models import Base as ActionBase
    from ingestion import ingest_csv_data
    import main
    from models import Category, Department, GrievanceHistory, LiveGrievance, User
    from seed_demo import seed_demo

    main.engine = database.engine
    main.SessionLocal = database.SessionLocal
    main.DB_PATH = database.DB_PATH

    database.Base.metadata.create_all(bind=database.engine)
    ActionBase.metadata.create_all(bind=database.engine)
    main.ensure_schema_migrations()

    db = database.SessionLocal()
    try:
        ingest_csv_data(db, force_reload=True)
        main.rag_agent.index_history_if_needed(db, max_records=800)
        print(
            "[fresh_start] Ingested master data -> "
            f"categories={db.query(Category).count()}, "
            f"departments={db.query(Department).count()}, "
            f"history={db.query(GrievanceHistory).count()}"
        )
    finally:
        db.close()

    seed_demo(str(db_path))

    # Recreate SLA backtest summary JSON cleanly on fresh initialization
    main.sla_predictor.run_backtest(train_ratio=0.75, save_results=True)

    check_db = database.SessionLocal()
    try:
        print(
            "[fresh_start] Empty DB initialized & seeded cleanly -> "
            f"users={check_db.query(User).count()}, "
            f"live_grievances={check_db.query(LiveGrievance).count()}"
        )
    finally:
        check_db.close()

    try:
        database.engine.dispose()
    except Exception:
        pass


def main_cli():
    parser = argparse.ArgumentParser(description="One-command fresh start for SamadhanAI")
    parser.add_argument("--db", default=str(BACKEND_DIR / "grievance.db"), help="Target SQLite DB path")
    parser.add_argument("--fresh-db", action="store_true", help="Delete existing DB before initializing & seeding")
    parser.add_argument("--skip-install", action="store_true", help="Skip pip/npm install")
    parser.add_argument("--skip-build", action="store_true", help="Skip frontend vite build")
    parser.add_argument("--no-run", action="store_true", help="Prepare DB/build without launching uvicorn")
    parser.add_argument("--port", type=int, default=8000, help="Port for backend server")
    args = parser.parse_args()

    py_exe = _find_python()
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"

    if not args.skip_install:
        _run([py_exe, "-m", "pip", "install", "-r", "requirements.txt"], cwd=BACKEND_DIR)
        _run([npm_cmd, "install"], cwd=FRONTEND_DIR)

    if not args.skip_build:
        _run([npm_cmd, "run", "build"], cwd=FRONTEND_DIR)

    db_path = Path(args.db).resolve()
    init_and_seed_database(db_path=db_path, fresh_db=args.fresh_db)

    if args.no_run:
        print("[fresh_start] Completed (--no-run set). Ready to launch server.")
        return

    env = os.environ.copy()
    env["DB_PATH"] = str(db_path)
    print(f"[fresh_start] Starting SamadhanAI on http://localhost:{args.port} ...")
    subprocess.run(
        [py_exe, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", str(args.port)],
        cwd=str(BACKEND_DIR),
        env=env,
        check=True,
    )


if __name__ == "__main__":
    main_cli()
