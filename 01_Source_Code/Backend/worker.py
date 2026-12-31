"""
Dedicated SLA Escalation & Auto-Close Background Worker.

Run this in a separate container/process (or alongside single/multi-worker API pods
with DISABLE_EMBEDDED_SCHEDULER=true on API servers) so periodic jobs run exactly once.
"""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DISABLE_EMBEDDED_SCHEDULER", "true")

import database  # noqa: E402
import main  # noqa: E402

_RUNNING = True


def _handle_stop(signum, frame):
    global _RUNNING
    print(f"[Worker] Received signal {signum}, shutting down cleanly...")
    _RUNNING = False


def _drain_background_queue(db) -> None:
    from notifications import process_background_queue
    for _ in range(20):
        res = process_background_queue(db, limit=200)
        if res.get("processed", 0) == 0:
            break


def run_worker_once() -> None:
    with database.SessionLocal() as db:
        try:
            _drain_background_queue(db)
        except Exception as exc:
            print(f"[Worker] Background queue note: {exc}")
        main._auto_close_expired_confirmations(db)
        main.sla_predictor.evaluate_and_escalate_live_tickets(
            db=db,
            webhook_dispatcher=main.dispatch_sla_escalation_via_action_agent,
        )
        try:
            from escalation_engine import evaluate_escalation_ladder
            evaluate_escalation_ladder(db)
        except Exception as exc:
            print(f"[Worker] Escalation ladder note: {exc}")
        try:
            from agents.action_agent import ActionAgent
            ActionAgent().realert_unassigned_department_tickets(db)
        except Exception as exc:
            print(f"[Worker] No-officer realert note: {exc}")
        try:
            _drain_background_queue(db)
        except Exception as exc:
            print(f"[Worker] Post-cycle background queue note: {exc}")


def main_loop() -> int:
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    main.ensure_schema_migrations()
    poll_secs = max(15, int(os.getenv("WORKER_POLL_SECONDS", "900") or 900))
    print(f"[Worker] Started SLA & Auto-Close worker (interval={poll_secs}s).")

    while _RUNNING:
        try:
            run_worker_once()
        except Exception as exc:
            print(f"[Worker] Cycle note: {exc}")
        slept = 0
        while _RUNNING and slept < poll_secs:
            step = min(5, poll_secs - slept)
            time.sleep(step)
            slept += step

    print("[Worker] Exited.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_loop())
