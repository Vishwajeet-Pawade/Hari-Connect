"""Tests for E6: recurring hotspots vs single-incident burst."""

from hotspots import detect_recurring_hotspots


def test_several_reports_of_one_leak_count_once():
    tickets = [
        {"grievance_id": "G1", "category_id": "C002", "broad_location_locality": "Shivaji Nagar", "submission_date": "2026-12-01", "status": "In Progress"},
        {"grievance_id": "G2", "category_id": "C002", "broad_location_locality": "Shivaji Nagar", "submission_date": "2026-12-02", "status": "In Progress"},
        {"grievance_id": "G3", "category_id": "C002", "broad_location_locality": "Shivaji Nagar", "submission_date": "2026-12-03", "status": "In Progress"},
    ]
    assert detect_recurring_hotspots(tickets, min_episodes=2) == []


def test_leaks_months_apart_after_repair_flagged_as_hotspot():
    tickets = [
        {"grievance_id": "G10", "category_id": "C002", "broad_location_locality": "Station Road", "submission_date": "2026-08-01", "resolution_date": "2026-08-05", "status": "Resolved"},
        {"grievance_id": "G11", "category_id": "C002", "broad_location_locality": "Station Road", "submission_date": "2026-08-02", "status": "Resolved"},
        {"grievance_id": "G12", "category_id": "C002", "broad_location_locality": "Station Road", "submission_date": "2026-11-15", "status": "In Progress"},
    ]
    hotspots = detect_recurring_hotspots(tickets, min_episodes=2)
    assert len(hotspots) == 1
    h = hotspots[0]
    assert h["episode_count"] == 2
    assert h["total_reports"] == 3
    assert h["after_prior_repair"] is True
    assert set(h["case_ids"]) == {"G10", "G11", "G12"}
    assert "inspection" in h["proposed_action"].lower()
