"""
E6: Recurring hotspot detection.
- Groups by same area and category over time AFTER earlier repairs.
- Multiple reports of ONE incident (same incident_group_id or within 7 days) count ONCE.
- Cites case IDs, dates, locations, uncertainty, and proposes inspection for officer review.
"""

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    s = str(val).strip().replace("T", " ").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[: len(fmt) + 2], fmt)
        except Exception:
            continue
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def detect_recurring_hotspots(
    tickets: List[Dict[str, Any]],
    min_episodes: int = 2,
    incident_window_days: int = 7,
) -> List[Dict[str, Any]]:
    groups: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for t in tickets:
        area = str(t.get("broad_location_locality") or t.get("broad_location_taluka") or "").strip().lower()
        cat = str(t.get("category_id") or "").strip().upper()
        if not area or not cat:
            continue
        groups[(area, cat)].append(t)

    hotspots: List[Dict[str, Any]] = []
    for (area, cat), items in groups.items():
        items_sorted = sorted(items, key=lambda x: _parse_dt(x.get("submission_date")) or datetime.min)
        episodes: List[List[Dict[str, Any]]] = []
        seen_group_ids: Dict[str, int] = {}

        for item in items_sorted:
            ig = str(item.get("incident_group_id") or "").strip()
            dt = _parse_dt(item.get("submission_date"))
            if ig and ig in seen_group_ids:
                episodes[seen_group_ids[ig]].append(item)
                continue
            placed = False
            if episodes and dt:
                last_dt = _parse_dt(episodes[-1][0].get("submission_date"))
                if last_dt and abs((dt - last_dt).days) <= incident_window_days:
                    episodes[-1].append(item)
                    placed = True
            if not placed:
                idx = len(episodes)
                episodes.append([item])
                if ig:
                    seen_group_ids[ig] = idx

        if len(episodes) < min_episodes:
            continue

        had_prior_repair = any(
            str(x.get("status") or "").lower() in ("resolved", "closed") or bool(x.get("resolution_date"))
            for ep in episodes[:-1]
            for x in ep
        )
        case_ids = [str(x.get("grievance_id") or "") for ep in episodes for x in ep if x.get("grievance_id")]
        dates = [str(ep[0].get("submission_date") or "")[:10] for ep in episodes]
        display_loc = str(
            items_sorted[0].get("broad_location_locality")
            or items_sorted[0].get("broad_location_taluka")
            or area
        )

        hotspots.append(
            {
                "area": display_loc,
                "category_id": cat,
                "episode_count": len(episodes),
                "total_reports": len(items_sorted),
                "after_prior_repair": had_prior_repair,
                "case_ids": case_ids,
                "episode_dates": dates,
                "uncertainty": (
                    "Moderate — based on report dates and location strings; verify root cause on site."
                    if had_prior_repair
                    else "Higher — recurring reports logged, but prior repair completion not confirmed."
                ),
                "proposed_action": "Propose preventive site inspection for officer review.",
            }
        )

    hotspots.sort(key=lambda h: h["episode_count"], reverse=True)
    return hotspots
