"""FastAPI route for E6 recurring hotspots."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from hotspots import detect_recurring_hotspots
from models import LiveGrievance

router = APIRouter(prefix="/api", tags=["Recurring Hotspots (E6)"])


@router.get("/hotspots/recurring")
def api_recurring_hotspots(min_episodes: int = 2, db: Session = Depends(get_db)):
    rows = db.query(LiveGrievance).filter(
        LiveGrievance.sensitive.isnot(True),
        LiveGrievance.identity_hiding.isnot(True),
    ).all()
    payload = [
        {
            "grievance_id": r.grievance_id,
            "category_id": r.category_id,
            "broad_location_locality": r.broad_location_locality,
            "broad_location_taluka": r.broad_location_taluka,
            "submission_date": r.submission_date,
            "resolution_date": r.resolution_date,
            "status": r.status,
            "incident_group_id": getattr(r, "incident_group_id", None),
        }
        for r in rows
    ]
    hotspots = detect_recurring_hotspots(payload, min_episodes=min_episodes)
    return {"count": len(hotspots), "hotspots": hotspots}
