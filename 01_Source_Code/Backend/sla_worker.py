"""
Standalone SLA Scheduler Worker Process (Capability 05).

Runs the periodic SLA evaluation and 72-hour confirmation auto-close sweep
outside the FastAPI API process. Uses:
- asyncio.to_thread for all database / sweep work
- a database lease lock (table: scheduler_locks) with expiry so only one
  sweep runs at a time across worker processes and POST /api/sla/run-scheduler,
  and a crashed worker's lock expires automatically.

Usage (from backend/):
    python sla_worker.py
    python sla_worker.py --interval 900
    python sla_worker.py --once
"""

import argparse
import asyncio
import os
import socket
import time
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import database
from models import SchedulerLock

DEFAULT_LOCK_NAME = "sla_scheduler_sweep"
DEFAULT_LEASE_SECONDS = 1800.0
DEFAULT_INTERVAL_SECONDS = 900.0

_is_scheduler_loop_active = False


def make_owner_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


def ensure_scheduler_lock_table(bind: Any = None) -> None:
    target = bind or database.engine
    with target.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS scheduler_locks (
                    lock_name TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    acquired_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
        )


def try_acquire_scheduler_lock(
    db: Session,
    lock_name: str = DEFAULT_LOCK_NAME,
    owner_id: Optional[str] = None,
    lease_seconds: float = DEFAULT_LEASE_SECONDS,
    now: Optional[float] = None,
) -> Optional[str]:
    """
    Atomically acquires a named database lease lock.
    Returns owner_id if acquired, or None if another live owner holds the lock.
    Expired locks (expires_at <= now) are atomically taken over.
    """
    owner = owner_id or make_owner_id()
    ts = float(now if now is not None else time.time())
    exp = ts + float(lease_seconds)

    for _ in range(2):
        try:
            db.add(
                SchedulerLock(
                    lock_name=lock_name,
                    owner_id=owner,
                    acquired_at=ts,
                    expires_at=exp,
                )
            )
            db.commit()
            return owner
        except IntegrityError:
            db.rollback()
            res = db.execute(
                text(
                    """
                    UPDATE scheduler_locks
                    SET owner_id = :owner_id,
                        acquired_at = :acquired_at,
                        expires_at = :expires_at
                    WHERE lock_name = :lock_name
                      AND expires_at <= :acquired_at
                    """
                ),
                {
                    "owner_id": owner,
                    "acquired_at": ts,
                    "expires_at": exp,
                    "lock_name": lock_name,
                },
            )
            db.commit()
            if res.rowcount == 1:
                return owner
            # Verify whether lock row still exists; if deleted mid-race, retry insert once
            existing = db.execute(
                text("SELECT expires_at FROM scheduler_locks WHERE lock_name = :lock_name"),
                {"lock_name": lock_name},
            ).fetchone()
            if existing is not None:
                return None
    return None


def release_scheduler_lock(
    db: Session,
    owner_id: str,
    lock_name: str = DEFAULT_LOCK_NAME,
) -> bool:
    """Releases the lock only if still held by owner_id."""
    res = db.execute(
        text(
            """
            DELETE FROM scheduler_locks
            WHERE lock_name = :lock_name
              AND owner_id = :owner_id
            """
        ),
        {"lock_name": lock_name, "owner_id": owner_id},
    )
    db.commit()
    return res.rowcount == 1


def run_sla_sweep_with_lock(
    session_factory: Optional[Callable[[], Session]] = None,
    predictor: Any = None,
    webhook_dispatcher: Optional[Callable[..., Any]] = None,
    auto_close_fn: Optional[Callable[[Session], Any]] = None,
    lock_name: str = DEFAULT_LOCK_NAME,
    owner_id: Optional[str] = None,
    lease_seconds: float = DEFAULT_LEASE_SECONDS,
    as_of: Optional[datetime] = None,
    lock_now: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Runs one SLA sweep while holding the database lease lock.
    If another worker or API call holds an unexpired lock, skips immediately.
    """
    sf = session_factory or database.SessionLocal
    lock_db = sf()
    try:
        ensure_scheduler_lock_table(lock_db.get_bind())
        acquired_owner = try_acquire_scheduler_lock(
            lock_db,
            lock_name=lock_name,
            owner_id=owner_id,
            lease_seconds=lease_seconds,
            now=lock_now,
        )
    finally:
        lock_db.close()

    if not acquired_owner:
        return {
            "status": "SKIPPED_LOCKED",
            "lock_name": lock_name,
            "reason": "Another SLA scheduler sweep is currently running.",
            "timestamp": (as_of or datetime.now()).strftime("%Y-%m-%d %H:%M:%S"),
            "live_tickets_evaluated": 0,
            "alerts_dispatched_count": 0,
            "deduplicated_count": 0,
            "alerts": [],
        }

    sweep_db = sf()
    try:
        if auto_close_fn is not None:
            auto_close_fn(sweep_db)
        result = predictor.evaluate_and_escalate_live_tickets(
            db=sweep_db,
            webhook_dispatcher=webhook_dispatcher,
            as_of=as_of,
        )
        try:
            from escalation_engine import evaluate_escalation_ladder
            ladder_res = evaluate_escalation_ladder(sweep_db, as_of=as_of)
            if isinstance(result, dict):
                result["ladder_escalations_count"] = ladder_res.get("escalations_count", 0)
                result["ladder_transitions"] = ladder_res.get("transitions", [])
                result["as_of"] = ladder_res.get("as_of")
        except Exception as _lad_err:
            print(f"[SLAWorker] Escalation ladder note: {_lad_err}")
        try:
            from agents.action_agent import ActionAgent as _SchedActionAgent
            no_off_res = _SchedActionAgent().realert_unassigned_department_tickets(sweep_db)
            if isinstance(result, dict):
                result["no_officer_realerted_count"] = no_off_res.get("realerted_count", 0)
        except Exception as _no_off_err:
            print(f"[SLAWorker] No-officer realert note: {_no_off_err}")
        try:
            from notifications import process_background_queue
            process_background_queue(sweep_db)
        except Exception as _bg_err:
            print(f"[SLAWorker] Background queue note: {_bg_err}")
        return result
    finally:
        sweep_db.close()
        rel_db = sf()
        try:
            release_scheduler_lock(rel_db, acquired_owner, lock_name=lock_name)
        finally:
            rel_db.close()


async def periodic_sla_scheduler(
    interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
    lease_seconds: float = DEFAULT_LEASE_SECONDS,
    lock_name: str = DEFAULT_LOCK_NAME,
    session_factory: Optional[Callable[[], Session]] = None,
    predictor: Any = None,
    webhook_dispatcher: Optional[Callable[..., Any]] = None,
    auto_close_fn: Optional[Callable[[Session], Any]] = None,
    run_immediately: bool = False,
) -> None:
    """
    Periodic worker loop running each DB sweep off the event loop via asyncio.to_thread.
    Protected by an in-process singleton guard AND the cross-process DB lease lock.
    """
    global _is_scheduler_loop_active
    if _is_scheduler_loop_active:
        print("[SLAWorker] Singleton guard: Loop already active in this process, ignoring duplicate spawn.")
        return

    _is_scheduler_loop_active = True
    print(f"[SLAWorker] Standalone SLA scheduler loop started (interval={interval_seconds}s, lease={lease_seconds}s).")
    try:
        first_iteration = True
        while True:
            try:
                if not (first_iteration and run_immediately):
                    await asyncio.sleep(interval_seconds)
                first_iteration = False
                res = await asyncio.to_thread(
                    run_sla_sweep_with_lock,
                    session_factory=session_factory,
                    predictor=predictor,
                    webhook_dispatcher=webhook_dispatcher,
                    auto_close_fn=auto_close_fn,
                    lock_name=lock_name,
                    lease_seconds=lease_seconds,
                )
                print(
                    f"[SLAWorker] Sweep result: status={res.get('status')} "
                    f"evaluated={res.get('live_tickets_evaluated', 0)} "
                    f"alerts={res.get('alerts_dispatched_count', 0)}"
                )
            except asyncio.CancelledError:
                print("[SLAWorker] Shutdown signal received; exiting scheduler loop.")
                break
            except Exception as e:
                print(f"[SLAWorker] Unexpected sweep error: {e}")
                await asyncio.sleep(min(60.0, interval_seconds))
    finally:
        _is_scheduler_loop_active = False
        print("[SLAWorker] Standalone SLA scheduler loop exited.")


def _init_worker_runtime():
    """Lazily initializes DB schema and shared runtime dependencies for standalone execution."""
    from action_models import Base as ActionBase
    import main as api_main

    database.Base.metadata.create_all(bind=database.engine)
    ActionBase.metadata.create_all(bind=database.engine)
    api_main.ensure_schema_migrations()
    ensure_scheduler_lock_table(database.engine)
    return (
        database.SessionLocal,
        api_main.sla_predictor,
        api_main.dispatch_sla_escalation_via_action_agent,
        api_main._auto_close_expired_confirmations,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone SLA Scheduler Worker")
    parser.add_argument(
        "--interval",
        type=float,
        default=DEFAULT_INTERVAL_SECONDS,
        help="Seconds between SLA sweeps (default: 900).",
    )
    parser.add_argument(
        "--lease-seconds",
        type=float,
        default=DEFAULT_LEASE_SECONDS,
        help="DB lock lease duration in seconds before expiry (default: 1800).",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single locked SLA sweep and exit.",
    )
    args = parser.parse_args()

    sf, predictor, dispatcher, auto_close_fn = _init_worker_runtime()

    if args.once:
        res = asyncio.run(
            asyncio.to_thread(
                run_sla_sweep_with_lock,
                session_factory=sf,
                predictor=predictor,
                webhook_dispatcher=dispatcher,
                auto_close_fn=auto_close_fn,
                lease_seconds=args.lease_seconds,
            )
        )
        print(f"[SLAWorker] Single sweep complete: {res}")
        return

    try:
        asyncio.run(
            periodic_sla_scheduler(
                interval_seconds=args.interval,
                lease_seconds=args.lease_seconds,
                session_factory=sf,
                predictor=predictor,
                webhook_dispatcher=dispatcher,
                auto_close_fn=auto_close_fn,
            )
        )
    except KeyboardInterrupt:
        print("[SLAWorker] Interrupted by user; stopped.")


if __name__ == "__main__":
    main()
