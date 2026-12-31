import os
import io
import base64
import urllib.parse
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable, KeepTogether
)
from reportlab.graphics.shapes import Drawing, Rect, String, Line
from reportlab.graphics.barcode import qr
from reportlab.graphics import renderSVG
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from models import LiveGrievance, Department, Category

# Register Unicode / Devanagari font if available on host, else fallback cleanly
FONT_NAME = "Helvetica"
FONT_BOLD = "Helvetica-Bold"

try:
    nirmala_path = "C:/Windows/Fonts/Nirmala.ttc"
    if os.path.exists(nirmala_path):
        pdfmetrics.registerFont(TTFont("Nirmala", nirmala_path, subfontIndex=0))
        FONT_NAME = "Nirmala"
        FONT_BOLD = "Nirmala"
    elif os.path.exists("C:/Windows/Fonts/arial.ttf"):
        pdfmetrics.registerFont(TTFont("Arial", "C:/Windows/Fonts/arial.ttf"))
        FONT_NAME = "Arial"
        FONT_BOLD = "Arial"
except Exception as e:
    print(f"[ReceiptGenerator] Font registration notice: {e}, using default {FONT_NAME}")


def build_qr_drawing(data_text: str, size: float = 110) -> Drawing:
    """Generates a ReportLab Drawing containing a crisp QR code widget."""
    d = Drawing(size, size)
    qr_code = qr.QrCodeWidget(data_text)
    qr_code.barWidth = size
    qr_code.barHeight = size
    qr_code.qrVersion = 2
    d.add(qr_code)
    return d


def resolve_tracking_url(grievance_id: str, base_url: str = "") -> str:
    """Resolve the public citizen tracking URL from env settings or request fallback."""
    configured = (
        os.getenv("PUBLIC_TRACKING_URL")
        or os.getenv("PUBLIC_BASE_URL")
        or os.getenv("PUBLIC_APP_URL")
        or os.getenv("APP_PUBLIC_URL")
        or os.getenv("FRONTEND_ORIGIN")
        or ""
    ).strip()
    if configured:
        # Handle comma-separated FRONTEND_ORIGIN values cleanly by picking the first URL
        first_url = configured.split(",")[0].strip().rstrip("/")
        if first_url:
            if first_url.endswith("/track"):
                return f"{first_url}/{grievance_id}"
            return f"{first_url}/track/{grievance_id}"
    root = (base_url or "").strip().rstrip("/")
    return f"{root}/track/{grievance_id}" if root else f"http://localhost:8000/track/{grievance_id}"


def get_receipt_data(db: Session, grievance_id: str, base_url: str = "") -> Dict[str, Any]:
    """
    Fetches grievance details and compiles structured receipt data,
    including an SVG/base64 scannable QR code.
    """
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise ValueError(f"Grievance {grievance_id} not found in database.")

    dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
    dept_name = dept_obj.department_name if dept_obj else "District Public Works & Civic Services"

    cat_obj = db.query(Category).filter(Category.category_id == ticket.category_id).first()
    cat_name = cat_obj.category if cat_obj else (ticket.category or "Civic Infrastructure")
    subcat_name = cat_obj.subcategory if cat_obj else (ticket.subcategory or "General")

    # Tracking URL
    tracking_url = resolve_tracking_url(grievance_id, base_url=base_url)

    # Generate QR Code SVG Data URL for frontend display
    d = build_qr_drawing(tracking_url, size=140)
    svg_str = renderSVG.drawToString(d)
    b64_svg = base64.b64encode(svg_str.encode("utf-8")).decode("ascii")
    qr_data_url = f"data:image/svg+xml;base64,{b64_svg}"

    # Receipts never expose citizen GPS coordinates or photo attachments
    c_name = ticket.citizen_name or "Registered Citizen"
    c_contact = ticket.citizen_contact or "On file"
    gps_lat = None
    gps_lon = None
    gps_addr = None
    desc_text = ticket.complaint_text
    ai_sum = ticket.ai_summary or (ticket.complaint_text[:200] if ticket.complaint_text else "")
    if ticket.identity_hiding or ticket.sensitive:
        c_name = "[ANONYMOUS_CITIZEN]"
        c_contact = "[CONFIDENTIAL_PROTECTED]"
        gps_addr = "[CONFIDENTIAL - LOCATION PROTECTED]"
        desc_text = "[CONFIDENTIAL GRIEVANCE DETAILS MASKED]"
        ai_sum = f"Confidential {cat_name} ({subcat_name}) grievance held for mandatory human review."

    formatted_date = ticket.submission_date or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return {
        "portal_name": "Demo District Public Grievance Redressal Portal",
        "act_name": "Demo Prototype · Target Response Window",
        "sub_heading": "Demo Prototype · District Grievance Cell",
        "is_demo": True,
        "grievance_id": ticket.grievance_id,
        "submission_date": formatted_date,
        "citizen_name": c_name,
        "citizen_contact": c_contact,
        "category": cat_name,
        "subcategory": subcat_name,
        "department": dept_name,
        "department_id": ticket.department_id,
        "taluka": "[PROTECTED]" if (ticket.identity_hiding or ticket.sensitive) else (ticket.broad_location_taluka or "Nanded"),
        "locality": "[PROTECTED]" if (ticket.identity_hiding or ticket.sensitive) else (ticket.broad_location_locality or "District Area"),
        "district": ticket.district or "Nanded",
        "gps_latitude": gps_lat,
        "gps_longitude": gps_lon,
        "gps_address": gps_addr,
        "priority": ticket.priority or "MEDIUM",
        "status": ticket.status or "Pending Review",
        "sla_days": ticket.sla_days or 7,
        "sla_due_date": ticket.sla_due_date or "Target 7 Working Days (Demo)",
        "sla_breach_risk": "HIGH" if ticket.sla_breach_risk else "LOW",
        "description": desc_text,
        "ai_summary": ai_sum,
        "incident_group_id": None if (ticket.identity_hiding or ticket.sensitive) else ticket.incident_group_id,
        "qr_data_url": qr_data_url,
        "tracking_url": tracking_url,
        "receipt_issued_at": datetime.now().strftime("%d-%b-%Y %I:%M %p")
    }


def generate_complaint_receipt_pdf(db: Session, grievance_id: str, base_url: str = "") -> bytes:
    """
    Generates a printable Demo PDF acknowledgment receipt with embedded QR code
    and redacted fields for protected/sensitive grievances.
    """
    receipt = get_receipt_data(db, grievance_id, base_url)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    styles = getSampleStyleSheet()

    # Define clean, high-contrast civic styles
    hdr_title = ParagraphStyle(
        'GovTitle',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=15,
        leading=18,
        alignment=1, # Center
        textColor=colors.HexColor('#0f172a')
    )
    hdr_subtitle = ParagraphStyle(
        'GovSubtitle',
        parent=styles['Normal'],
        fontName=FONT_NAME,
        fontSize=10,
        leading=14,
        alignment=1,
        textColor=colors.HexColor('#334155')
    )
    badge_style = ParagraphStyle(
        'ReceiptBadge',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=11,
        leading=14,
        alignment=1,
        textColor=colors.HexColor('#1e3a8a')
    )
    cell_label = ParagraphStyle(
        'CellLabel',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#475569')
    )
    cell_val = ParagraphStyle(
        'CellVal',
        parent=styles['Normal'],
        fontName=FONT_NAME,
        fontSize=9,
        leading=12,
        textColor=colors.HexColor('#0f172a')
    )
    cell_val_bold = ParagraphStyle(
        'CellValBold',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=12,
        textColor=colors.HexColor('#0f172a')
    )
    legal_text = ParagraphStyle(
        'LegalText',
        parent=styles['Normal'],
        fontName=FONT_NAME,
        fontSize=7.5,
        leading=10.5,
        alignment=4, # Justify
        textColor=colors.HexColor('#475569')
    )

    story = []

    # 1. Demo Header (no national emblem)
    story.append(Paragraph("DISTRICT GRIEVANCE AI · DEMO PROTOTYPE", hdr_title))
    story.append(Paragraph("DEMO ACKNOWLEDGMENT RECEIPT · NANDED DISTRICT CELL", hdr_subtitle))
    story.append(Paragraph("Demo Mode — Prototype target tracking estimate", hdr_subtitle))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=8))

    story.append(Paragraph("DEMO COMPLAINT REGISTRATION RECEIPT / पोचपावती", badge_style))
    story.append(Spacer(1, 10))

    # 2. Key Identification Bar
    key_info_data = [
        [
            Paragraph(f"<b>Complaint ID / तक्रार क्र.:</b><br/><font size='13' color='#1e3a8a'><b>{receipt['grievance_id']}</b></font>", cell_val),
            Paragraph(f"<b>Lodge Date & Time:</b><br/>{receipt['submission_date']}", cell_val),
            Paragraph(f"<b>Current Status:</b><br/><font color='#047857'><b>{receipt['status']}</b></font>", cell_val),
        ]
    ]
    t_key = Table(key_info_data, colWidths=[200, 160, 160])
    t_key.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f1f5f9')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('LEFTPADDING', (0,0), (-1,-1), 10),
        ('RIGHTPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(t_key)
    story.append(Spacer(1, 12))

    # 3. Main Particulars Table
    details_data = [
        [
            Paragraph("Citizen Name", cell_label),
            Paragraph(receipt["citizen_name"], cell_val_bold),
            Paragraph("Contact No.", cell_label),
            Paragraph(receipt["citizen_contact"], cell_val)
        ],
        [
            Paragraph("Department Assigned", cell_label),
            Paragraph(f"<b>{receipt['department']}</b> ({receipt['department_id']})", cell_val),
            Paragraph("Priority Level", cell_label),
            Paragraph(f"<b>{receipt['priority']}</b>", cell_val)
        ],
        [
            Paragraph("Category & Issue", cell_label),
            Paragraph(f"{receipt['category']} · {receipt['subcategory']}", cell_val),
            Paragraph("Target Date (Demo)", cell_label),
            Paragraph(f"<font color='#b91c1c'><b>{receipt['sla_due_date']}</b></font> ({receipt['sla_days']} days)", cell_val)
        ],
        [
            Paragraph("Taluka / Locality", cell_label),
            Paragraph(f"{receipt['taluka']} Taluka, {receipt['locality']}", cell_val),
            Paragraph("District / State", cell_label),
            Paragraph("Nanded District, Maharashtra", cell_val)
        ],
        [
            Paragraph("GPS Address / Location", cell_label),
            Paragraph(receipt["gps_address"] or "Withheld for privacy", cell_val),
            Paragraph("Incident Group ID", cell_label),
            Paragraph(receipt["incident_group_id"] or "Individual Case", cell_val)
        ]
    ]

    t_details = Table(details_data, colWidths=[120, 145, 120, 135])
    t_details.setStyle(TableStyle([
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#94a3b8')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f8fafc')),
        ('BACKGROUND', (2,0), (2,-1), colors.HexColor('#f8fafc')),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(t_details)
    story.append(Spacer(1, 10))

    # 4. Grievance Description Statement
    clean_desc = (receipt["description"] or receipt["ai_summary"] or "").replace("\n", " ")
    desc_data = [
        [Paragraph("<b>Grievance Statement / तक्रार तपशील:</b>", cell_label)],
        [Paragraph(clean_desc, cell_val)]
    ]
    t_desc = Table(desc_data, colWidths=[520])
    t_desc.setStyle(TableStyle([
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#94a3b8')),
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f8fafc')),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(t_desc)
    story.append(Spacer(1, 12))

    # 5. Bottom Section: QR Code + Demo Notice
    qr_drawing = build_qr_drawing(receipt["tracking_url"], size=105)

    cert_html = (
        "<b>DEMO ACKNOWLEDGMENT NOTICE</b><br/>"
        "1. This receipt is produced by the District Grievance AI <b>Demo</b> application for prototype evaluation.<br/>"
        "2. Demo target resolution window (prototype estimate only): on or before "
        f"<b>{receipt['sla_due_date']}</b>.<br/>"
        "3. If the issue remains unresolved, use the Citizen Portal dispute option to reopen and escalate the case.<br/>"
        f"4. <b>Tracking Reference:</b> Scan the QR code or open <u>{receipt['tracking_url']}</u>.<br/>"
        f"<i>Demo receipt generated on {receipt['receipt_issued_at']}. Not an official legal document.</i>"
    )

    cert_table_data = [
        [
            Paragraph(cert_html, legal_text),
            qr_drawing
        ]
    ]

    t_cert = Table(cert_table_data, colWidths=[395, 125])
    t_cert.setStyle(TableStyle([
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('ALIGN', (1,0), (1,0), 'CENTER'),
    ]))
    story.append(t_cert)

    # Build PDF
    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
