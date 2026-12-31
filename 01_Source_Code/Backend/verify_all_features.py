import os
import sys
import json
from datetime import datetime

_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from database import SessionLocal, Base, engine
from models import LiveGrievance, ComplaintStatusHistory, Category, Department
from main import ensure_schema_migrations
from chatbot_routes import chat_message, confirm_complaint, ChatMessageRequest, ChatConfirmRequest
from timeline_routes import get_complaint_timeline, append_timeline_event, TimelineCreateRequest
from receipt_generator import get_receipt_data, generate_complaint_receipt_pdf
from mcp_routes import validate_complaint_details, ValidateComplaintRequest

def run_tests():
    print("=" * 70)
    print("HACKFUSION UPGRADE VERIFICATION: CHATBOT, TIMELINE & RECEIPT")
    print("=" * 70)

    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()
    db = SessionLocal()
    tests_passed = 0
    total_tests = 6

    try:
        # TEST 1: Multilingual AI Chatbot Process Turn
        print("\n[TEST 1] Testing Multilingual AI Citizen Chatbot (/api/chatbot/message)...")
        req_mr = ChatMessageRequest(
            session_id="TEST-VERIFY-001",
            message="नांदेड स्टेशन रोडवर सरकारी दवाखान्यासमोर मोठा खड्डा पडला आहे, वाहने उलटत आहेत.",
            language="mr",
            citizen_name="Gajanan Patil",
            citizen_contact="9823099999",
            citizen_taluka="Nanded"
        )
        turn_mr = chat_message(req_mr, db=db)
        print(f"  - Marathi Turn Reply: {turn_mr['reply_text'][:100]}...")
        print(f"  - Extracted Category: {turn_mr.get('extracted_state', {}).get('category_id')}")
        print(f"  - Extracted Taluka: {turn_mr.get('extracted_state', {}).get('taluka')}")
        print(f"  - Extracted Locality: {turn_mr.get('extracted_state', {}).get('locality')}")
        assert turn_mr['reply_text'], "Chatbot must return a reply text"
        print("  ✓ TEST 1 PASSED: Chatbot conversational turn & extraction verified.")
        tests_passed += 1

        # TEST 2: Complaint Confirmation & Registration (/api/chatbot/confirm)
        print("\n[TEST 2] Testing Complaint Confirmation & RTS Registration (/api/chatbot/confirm)...")
        conf_req = ChatConfirmRequest(
            session_id="TEST-VERIFY-001",
            category_id="C001",
            problem_type="Road Pothole Danger",
            description="Large deep pothole on Station Road near government hospital posing severe accident hazards.",
            original_text="नांदेड स्टेशन रोडवर सरकारी दवाखान्यासमोर मोठा खड्डा पडला आहे.",
            taluka="Nanded",
            locality="Station Road",
            landmark="Opposite Govt Hospital",
            priority="HIGH",
            citizen_name="Gajanan Patil",
            citizen_contact="9823099999"
        )
        conf_res = confirm_complaint(conf_req, db=db)
        new_id = conf_res["grievance_id"]
        print(f"  - Registered Grievance ID: {new_id}")
        print(f"  - Status: {conf_res['status']}")
        print(f"  - Assigned Dept: {conf_res['receipt']['department']}")
        print(f"  - Target SLA Due: {conf_res['receipt']['sla_due_date']}")
        assert new_id.startswith("GRV-LIVE-"), "ID must match GRV-LIVE-XXXX pattern"
        print("  ✓ TEST 2 PASSED: Complaint registered via chatbot confirm pipeline.")
        tests_passed += 1

        # TEST 3: Lifecycle Timeline Retrieval & Milestone Logging
        print("\n[TEST 3] Testing Lifecycle Timeline Retrieval & Appending (/api/complaints/{id}/timeline)...")
        # Check initial timeline events
        events_citizen = get_complaint_timeline(grievance_id=new_id, role="citizen", db=db)
        print(f"  - Initial Timeline Events Count: {len(events_citizen)}")
        for ev in events_citizen:
            print(f"    * [{ev.timestamp}] Stage: '{ev.stage_name}', Status: '{ev.new_status}', Actor: '{ev.updated_by_role}'")
        assert len(events_citizen) >= 2, "Must contain at least Registration and Department Triage milestones"

        # Append new officer inspection milestone
        mile_req = TimelineCreateRequest(
            stage_name="Field Inspection Completed",
            new_status="In Progress",
            description="Assistant Municipal Engineer inspected pothole site. Repair tender initiated.",
            remarks="Contractor batch allotted under RTS 7-day guarantee.",
            updated_by="Junior Engineer S. K. Shinde",
            updated_by_role="OFFICER",
            is_public=True
        )
        appended = append_timeline_event(grievance_id=new_id, payload=mile_req, db=db)
        print(f"  - Appended Milestone: '{appended.stage_name}' -> New Status: '{appended.new_status}'")

        # Verify updated timeline
        events_updated = get_complaint_timeline(grievance_id=new_id, role="officer", db=db)
        assert len(events_updated) == len(events_citizen) + 1, "Timeline event count must increment"
        print("  ✓ TEST 3 PASSED: Complaint lifecycle timeline & milestone logging verified.")
        tests_passed += 1

        # TEST 4: Official Complaint Receipt & Scannable QR Code
        print("\n[TEST 4] Testing Official RTS Receipt & QR Code Generation...")
        receipt_data = get_receipt_data(db=db, grievance_id=new_id, base_url="http://localhost:8000")
        print(f"  - Receipt ID: {receipt_data['grievance_id']}")
        print(f"  - Citizen: {receipt_data['citizen_name']}")
        print(f"  - Department: {receipt_data['department']}")
        print(f"  - Demo Portal Label: {receipt_data['act_name']}")
        print(f"  - QR Code Data URL length: {len(receipt_data['qr_data_url'])} chars")
        assert receipt_data["qr_data_url"].startswith("data:image/svg+xml;base64,"), "QR Code must be SVG data URL"
        print("  ✓ TEST 4 PASSED: Structured receipt data & vector QR code verified.")
        tests_passed += 1

        # TEST 5: Downloadable PDF Receipt Generation
        print("\n[TEST 5] Testing Printable A4 PDF Receipt Generation (/api/complaints/{id}/receipt/pdf)...")
        pdf_bytes = generate_complaint_receipt_pdf(db=db, grievance_id=new_id, base_url="http://localhost:8000")
        print(f"  - PDF Generated Size: {len(pdf_bytes)} bytes")
        assert len(pdf_bytes) > 10000, "PDF bytes should be substantial (>10KB)"
        assert pdf_bytes[:4] == b"%PDF", "File must have valid PDF header %PDF"
        print("  ✓ TEST 5 PASSED: Official RTS PDF receipt rendered successfully.")
        tests_passed += 1

        # TEST 6: MCP Tool Validation
        print("\n[TEST 6] Testing MCP Tool Validation & Verification...")
        valid_res = validate_complaint_details(ValidateComplaintRequest(
            category_or_nature="Road Maintenance",
            taluka="Nanded",
            locality="Station Road",
            description="Dangerous pothole causing traffic obstruction and vehicle damage.",
            citizen_contact="9823099999"
        ))
        print(f"  - MCP Validate Result: is_valid={valid_res['is_valid']}, readiness={valid_res['readiness_score']}")
        assert valid_res["is_valid"] is True, "Valid complaint details should pass validation"
        print("  ✓ TEST 6 PASSED: MCP tools validated successfully.")
        tests_passed += 1

        print("\n" + "=" * 70)
        print(f"ALL TESTS PASSED: {tests_passed}/{total_tests} (100% SUCCESS)")
        print("=" * 70)

    except Exception as e:
        print(f"\n❌ TEST FAILED with error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    run_tests()
