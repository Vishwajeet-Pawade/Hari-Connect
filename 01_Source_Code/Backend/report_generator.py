import io
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc

from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable, KeepTogether
)

from models import LiveGrievance, Department, Category

def generate_weekly_pdf_report(
    db: Session,
    district_name: str = "Nanded District",
    department_id: Optional[str] = None,
    period: str = "weekly",
) -> bytes:
    norm_period = (period or "weekly").strip().lower()
    if norm_period not in ("weekly", "monthly", "yearly"):
        norm_period = "weekly"
    period_days = {"weekly": 7, "monthly": 30, "yearly": 365}[norm_period]
    period_label = {"weekly": "Weekly", "monthly": "Monthly", "yearly": "Yearly"}[norm_period]
    cutoff_str = (datetime.now() - timedelta(days=period_days)).strftime("%Y-%m-%d %H:%M:%S")
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=18,
        leading=22,
        textColor=colors.HexColor('#0f172a')
    )
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#475569')
    )
    heading_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=16,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=12,
        spaceAfter=6
    )
    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        textColor=colors.HexColor('#334155')
    )
    table_cell_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#1e293b')
    )
    table_cell_bold = ParagraphStyle(
        'TableCellBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#0f172a')
    )

    # 1. Fetch pre-aggregated KPI, category, hotspot area & department metrics via SQL GROUP BY
    from sqlalchemy import case, false, func
    from performance_router import sql_days_diff

    resolved_statuses = ("Resolved", "Closed", "AUTO_RESOLVED")
    total_count = 0
    resolved_count = 0
    total_res_days = 0.0
    res_days_count = 0
    cat_counts: Dict[str, int] = {}
    area_counts: Dict[str, int] = {}

    depts_q = db.query(Department)
    if department_id:
        depts_q = depts_q.filter(Department.department_id == department_id)
    depts = depts_q.all()
    dept_stats = {
        d.department_id: {"name": d.department_name, "assigned": 0, "resolved": 0, "breached": 0}
        for d in depts
    }

    for model in (LiveGrievance,):
        dept_filter = [model.submission_date >= cutoff_str]
        if department_id:
            dept_filter.append(model.department_id == department_id)
        is_resolved = model.status.in_(resolved_statuses)
        raw_days = sql_days_diff(db, model.submission_date, model.resolution_date)
        kpi_row = (
            db.query(
                func.count().label("total"),
                func.sum(case((is_resolved, 1), else_=0)).label("resolved"),
                func.coalesce(
                    func.sum(case((is_resolved & raw_days.isnot(None) & (raw_days >= 0), raw_days), else_=0.0)),
                    0.0,
                ).label("sum_days"),
                func.sum(case((is_resolved & raw_days.isnot(None) & (raw_days >= 0), 1), else_=0)).label("cnt_days"),
            )
            .filter(*dept_filter)
            .one()
        )
        total_count += int(kpi_row.total or 0)
        resolved_count += int(kpi_row.resolved or 0)
        total_res_days += float(kpi_row.sum_days or 0.0)
        res_days_count += int(kpi_row.cnt_days or 0)

        cat_expr = func.coalesce(func.nullif(model.category, ""), "General")
        for cat_name, cnt in db.query(cat_expr, func.count()).filter(*dept_filter).group_by(cat_expr).all():
            cat_counts[cat_name] = cat_counts.get(cat_name, 0) + int(cnt or 0)

        area_expr = func.coalesce(
            func.nullif(model.broad_location_taluka, ""),
            func.nullif(model.broad_location_locality, ""),
            "District Center",
        )
        for area_name, cnt in db.query(area_expr, func.count()).filter(*dept_filter).group_by(area_expr).all():
            area_counts[area_name] = area_counts.get(area_name, 0) + int(cnt or 0)

        breach_expr = (model.sla_breach_risk == True) if hasattr(model, "sla_breach_risk") else false()  # noqa: E712
        dept_rows = (
            db.query(
                model.department_id,
                func.count().label("assigned"),
                func.sum(case((is_resolved, 1), else_=0)).label("resolved"),
                func.sum(case((breach_expr, 1), else_=0)).label("breached"),
            )
            .filter(model.department_id.isnot(None), *dept_filter)
            .group_by(model.department_id)
            .all()
        )
        for d_id, assigned_n, resolved_n, breached_n in dept_rows:
            if d_id in dept_stats:
                dept_stats[d_id]["assigned"] += int(assigned_n or 0)
                dept_stats[d_id]["resolved"] += int(resolved_n or 0)
                dept_stats[d_id]["breached"] += int(breached_n or 0)

    open_count = total_count - resolved_count
    avg_resolution_days = round(total_res_days / res_days_count, 1) if res_days_count > 0 else 0.0
    sorted_cats = sorted(cat_counts.items(), key=lambda x: x[1], reverse=True)
    top_areas = sorted(area_counts.items(), key=lambda x: x[1], reverse=True)[:5]

    story = []

    # Header Banner
    now_str = datetime.now().strftime("%d %B %Y, %I:%M %p")
    header_data = [
        [
            Paragraph("<b>District Grievance AI · Demo Prototype</b><br/>Nanded District Grievance Cell (Demo - not an official government service)", subtitle_style),
            Paragraph(f"<b>Generated:</b> {now_str}<br/><b>Jurisdiction:</b> {district_name}", subtitle_style)
        ]
    ]
    t_header = Table(header_data, colWidths=[320, 200])
    t_header.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('ALIGN', (1,0), (1,0), 'RIGHT'),
    ]))
    story.append(t_header)
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#1e3a8a'), spaceAfter=10))

    # Title
    scope_label = f"Department {department_id}" if department_id else "All Departments"
    story.append(Paragraph(f"{period_label} Administrative Grievance Redressal Audit Report", title_style))
    story.append(Paragraph(f"Demo prototype {norm_period} summary (last {period_days} days) · {district_name} · {scope_label} (not an official government service)", subtitle_style))
    story.append(Spacer(1, 14))

    # Summary KPI Cards Table
    kpi_data = [
        [
            Paragraph("<b>TOTAL COMPLAINTS</b>", table_cell_bold),
            Paragraph("<b>RESOLVED DOSSIERS</b>", table_cell_bold),
            Paragraph("<b>ACTIVE / OPEN CASES</b>", table_cell_bold),
            Paragraph("<b>AVG REDRESSAL TIME</b>", table_cell_bold)
        ],
        [
            Paragraph(f"<font size=14 color='#0f172a'><b>{total_count}</b></font>", table_cell_style),
            Paragraph(f"<font size=14 color='#059669'><b>{resolved_count}</b></font>", table_cell_style),
            Paragraph(f"<font size=14 color='#b45309'><b>{open_count}</b></font>", table_cell_style),
            Paragraph(f"<font size=14 color='#1d4ed8'><b>{avg_resolution_days} Days</b></font>", table_cell_style)
        ]
    ]
    t_kpi = Table(kpi_data, colWidths=[130, 130, 130, 130])
    t_kpi.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_kpi)
    story.append(Spacer(1, 14))

    # Section 1: Breakdown by Category
    story.append(Paragraph("1. Grievance Distribution by Category", heading_style))
    cat_table_data = [
        [Paragraph("<b>Category</b>", table_cell_bold), Paragraph("<b>Recorded Complaints</b>", table_cell_bold), Paragraph("<b>Share of Total</b>", table_cell_bold)]
    ]
    if not sorted_cats:
        cat_table_data.append([
            Paragraph("<i>No live grievances recorded in this reporting scope.</i>", table_cell_style),
            Paragraph("0", table_cell_style),
            Paragraph("0%", table_cell_style),
        ])
    for cat, count in sorted_cats[:6]:
        share = round((count / total_count * 100), 1) if total_count > 0 else 0
        cat_table_data.append([
            Paragraph(cat, table_cell_style),
            Paragraph(str(count), table_cell_style),
            Paragraph(f"{share}%", table_cell_style),
        ])
    t_cat = Table(cat_table_data, colWidths=[260, 130, 130])
    t_cat.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f1f5f9')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(t_cat)
    story.append(Spacer(1, 12))

    # Section 2: Top 5 Problem Areas
    story.append(Paragraph("2. Top 5 Civic Incident Hotspot Areas", heading_style))
    area_table_data = [
        [Paragraph("<b>Rank</b>", table_cell_bold), Paragraph("<b>Administrative Area / Taluka</b>", table_cell_bold), Paragraph("<b>Incident Density</b>", table_cell_bold)]
    ]
    if not top_areas:
        area_table_data.append([
            Paragraph("-", table_cell_bold),
            Paragraph("<i>No live hotspot areas recorded yet.</i>", table_cell_style),
            Paragraph("0 complaints registered", table_cell_style),
        ])
    for rank, (area, count) in enumerate(top_areas, 1):
        area_table_data.append([
            Paragraph(f"#{rank}", table_cell_bold),
            Paragraph(area, table_cell_style),
            Paragraph(f"{count} complaints registered", table_cell_style),
        ])
    t_area = Table(area_table_data, colWidths=[60, 260, 200])
    t_area.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f1f5f9')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(t_area)
    story.append(Spacer(1, 12))

    # Section 3: Department Performance Table
    story.append(Paragraph("3. Department Redressal Velocity & SLA Compliance", heading_style))
    dept_table_data = [
        [
            Paragraph("<b>Department</b>", table_cell_bold),
            Paragraph("<b>Assigned</b>", table_cell_bold),
            Paragraph("<b>Resolved</b>", table_cell_bold),
            Paragraph("<b>SLA Breached</b>", table_cell_bold),
            Paragraph("<b>Resolution Rate</b>", table_cell_bold)
        ]
    ]
    # Filter active departments
    active_depts = [s for s in dept_stats.values() if s["assigned"] > 0]
    sorted_depts = sorted(active_depts, key=lambda x: x["assigned"], reverse=True)[:8]

    if not sorted_depts:
        dept_table_data.append([
            Paragraph("<i>No live department grievances assigned yet.</i>", table_cell_style),
            Paragraph("0", table_cell_style),
            Paragraph("0", table_cell_style),
            Paragraph("0", table_cell_style),
            Paragraph("0%", table_cell_style),
        ])
    for d in sorted_depts:
        rate = round((d["resolved"] / d["assigned"] * 100), 1) if d["assigned"] > 0 else 0
        rate_color = "#059669" if rate >= 70 else "#b45309" if rate >= 50 else "#dc2626"
        dept_table_data.append([
            Paragraph(d["name"], table_cell_style),
            Paragraph(str(d["assigned"]), table_cell_style),
            Paragraph(str(d["resolved"]), table_cell_style),
            Paragraph(str(d["breached"]), table_cell_style),
            Paragraph(f"<font color='{rate_color}'><b>{rate}%</b></font>", table_cell_style),
        ])

    t_dept = Table(dept_table_data, colWidths=[200, 80, 80, 80, 80])
    t_dept.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f1f5f9')),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(t_dept)
    story.append(Spacer(1, 16))

    # Footer note
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#cbd5e1'), spaceAfter=8))
    footer_text = (
        "Confidential Administrative Document · Generated by District Grievance AI Management System.<br/>"
        "Data is synchronized with the operational datastore."
    )
    story.append(Paragraph(footer_text, ParagraphStyle('Footer', parent=styles['Normal'], fontSize=7.5, leading=10, textColor=colors.HexColor('#94a3b8'), alignment=1)))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def _safe_csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def generate_audit_log_csv(rows: List[Dict[str, Any]]) -> bytes:
    """Exports audit log records to UTF-8 CSV with spreadsheet formula neutralization."""
    import csv

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "log_id",
        "timestamp",
        "actor",
        "grievance_id",
        "tool_action",
        "policy_rule",
        "confidence",
        "reasoning",
    ])
    for r in rows:
        writer.writerow([
            _safe_csv_cell(r.get("log_id")),
            _safe_csv_cell(r.get("timestamp")),
            _safe_csv_cell(r.get("actor")),
            _safe_csv_cell(r.get("grievance_id") or ""),
            _safe_csv_cell(r.get("tool_action")),
            _safe_csv_cell(r.get("policy_rule") or ""),
            _safe_csv_cell(r.get("confidence") if r.get("confidence") is not None else ""),
            _safe_csv_cell(r.get("reasoning") or ""),
        ])
    return buf.getvalue().encode("utf-8")


def generate_audit_log_pdf(rows: List[Dict[str, Any]], scope_label: str = "All Departments") -> bytes:
    """Exports governance audit log rows into an administrative PDF table."""
    from html import escape as html_escape

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=28,
        leftMargin=28,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "AuditTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        textColor=colors.HexColor("#0f172a"),
    )
    meta_style = ParagraphStyle(
        "AuditMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#475569"),
    )
    cell_style = ParagraphStyle(
        "AuditCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#1e293b"),
    )
    head_style = ParagraphStyle(
        "AuditHead",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#0f172a"),
    )

    story: List[Any] = [
        Paragraph("District Grievance Redressal · Audit Log Export", title_style),
        Spacer(1, 4),
        Paragraph(
            f"Scope: <b>{html_escape(scope_label)}</b> · Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · Records: {len(rows)}",
            meta_style,
        ),
        Spacer(1, 10),
    ]

    table_data: List[List[Any]] = [[
        Paragraph("ID", head_style),
        Paragraph("Timestamp", head_style),
        Paragraph("Actor / Ticket", head_style),
        Paragraph("Action", head_style),
        Paragraph("Summary / Details", head_style),
    ]]
    for r in rows[:250]:
        actor_ticket = f"{r.get('actor', '')}"
        if r.get("grievance_id"):
            actor_ticket += f"<br/>{r.get('grievance_id')}"
        table_data.append([
            Paragraph(html_escape(str(r.get("log_id", ""))), cell_style),
            Paragraph(html_escape(str(r.get("timestamp", ""))), cell_style),
            Paragraph(html_escape(actor_ticket).replace("&lt;br/&gt;", "<br/>"), cell_style),
            Paragraph(html_escape(str(r.get("tool_action", ""))), cell_style),
            Paragraph(html_escape(str(r.get("reasoning") or "")[:240]), cell_style),
        ])

    tbl = Table(table_data, colWidths=[34, 82, 86, 105, 228], repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(tbl)
    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
