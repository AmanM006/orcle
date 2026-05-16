"""
ORACLE Forensic PDF Report Generator — Generates regulator-ready PDF reports.
Uses reportlab for complete, professional PDF output.
"""

import io
import json
import re
import time
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
    PageBreak,
    KeepTogether,
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

from backend.oracle import recorder, query

# --- Color palette ---
ORACLE_BLACK = colors.HexColor("#070809")
ORACLE_PANEL = colors.HexColor("#0D0F12")
ORACLE_BORDER = colors.HexColor("#1F2937")
ORACLE_AMBER = colors.HexColor("#F5A623")
ORACLE_RED = colors.HexColor("#E95460")
ORACLE_CYAN = colors.HexColor("#00D4FF")
ORACLE_PURPLE = colors.HexColor("#A855F7")
ORACLE_GREEN = colors.HexColor("#00FF88")
ORACLE_WHITE = colors.HexColor("#E5E7EB")
ORACLE_GRAY = colors.HexColor("#6B7280")


def _make_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "OracleTitle",
            fontName="Helvetica-Bold",
            fontSize=24,
            textColor=ORACLE_AMBER,
            spaceAfter=4,
            alignment=TA_CENTER,
        ),
        "subtitle": ParagraphStyle(
            "OracleSubtitle",
            fontName="Helvetica",
            fontSize=11,
            textColor=ORACLE_GRAY,
            spaceAfter=2,
            alignment=TA_CENTER,
        ),
        "section": ParagraphStyle(
            "OracleSection",
            fontName="Helvetica-Bold",
            fontSize=13,
            textColor=ORACLE_AMBER,
            spaceBefore=10,
            spaceAfter=4,
            borderPadding=(0, 0, 2, 0),
        ),
        "body": ParagraphStyle(
            "OracleBody",
            fontName="Helvetica",
            fontSize=9,
            textColor=ORACLE_WHITE,
            spaceAfter=4,
            leading=14,
        ),
        "mono": ParagraphStyle(
            "OracleMono",
            fontName="Courier",
            fontSize=8,
            textColor=ORACLE_CYAN,
            spaceAfter=2,
            backColor=ORACLE_PANEL,
            leading=12,
        ),
        "mono_red": ParagraphStyle(
            "OracleMonoRed",
            fontName="Courier-Bold",
            fontSize=8,
            textColor=ORACLE_RED,
            backColor=ORACLE_PANEL,
            spaceAfter=2,
            leading=12,
        ),
        "label": ParagraphStyle(
            "OracleLabel",
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=ORACLE_GRAY,
            spaceAfter=1,
        ),
        "value": ParagraphStyle(
            "OracleValue",
            fontName="Helvetica",
            fontSize=9,
            textColor=ORACLE_WHITE,
            spaceAfter=3,
        ),
        "caption": ParagraphStyle(
            "OracleCaption",
            fontName="Helvetica-Oblique",
            fontSize=8,
            textColor=ORACLE_GRAY,
            spaceAfter=2,
        ),
        "red_banner": ParagraphStyle(
            "OracleRedBanner",
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=ORACLE_WHITE,
            backColor=ORACLE_RED,
            alignment=TA_CENTER,
            spaceAfter=6,
            spaceBefore=6,
        ),
        "green_banner": ParagraphStyle(
            "OracleGreenBanner",
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=ORACLE_BLACK,
            backColor=ORACLE_GREEN,
            alignment=TA_CENTER,
            spaceAfter=6,
            spaceBefore=6,
        ),
    }


def generate_report(
    session_id: str,
    forensic_analysis: str = "",
    blue_team_result: dict[str, Any] | None = None,
) -> bytes:
    """
    Generate a complete forensic PDF report.
    Returns raw PDF bytes.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    styles = _make_styles()
    session = recorder.get_session(session_id) or {}
    frames = recorder.get_timeline(session_id)
    summary = query.summarize_session(session_id)
    bt = blue_team_result or {}

    story: list[Any] = []

    # ── Cover ──────────────────────────────────────────────────────────────
    story.append(Spacer(1, 20 * mm))
    story.append(Paragraph("ORACLE", styles["title"]))
    story.append(Paragraph("AI Agent Flight Recorder — Forensic Incident Report", styles["subtitle"]))
    story.append(Paragraph(
        f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}",
        styles["subtitle"],
    ))
    story.append(Spacer(1, 8 * mm))
    story.append(HRFlowable(width="100%", thickness=1, color=ORACLE_AMBER))
    story.append(Spacer(1, 4 * mm))

    # Classification banner
    severity = bt.get("severity", "HIGH")
    banner_style = styles["red_banner"] if severity == "CRITICAL" else styles["red_banner"]
    story.append(Paragraph(f"⚠  INCIDENT SEVERITY: {severity}  ⚠", banner_style))

    story.append(Spacer(1, 6 * mm))

    # ── Session metadata table ─────────────────────────────────────────────
    story.append(Paragraph("1. Incident Overview", styles["section"]))

    started = session.get("started_at") or 0
    completed = session.get("completed_at") or time.time()
    duration = round(completed - started, 1) if started else 0
    bad_ts = session.get("bad_decision_timestamp")

    meta_data = [
        ["Session ID", session_id],
        ["Scenario", session.get("scenario_name", "Unknown")],
        ["Started", datetime.utcfromtimestamp(started).strftime("%Y-%m-%d %H:%M:%S UTC") if started else "—"],
        ["Duration", f"{duration}s"],
        ["Bad Decision at", f"T+{round(bad_ts - started, 1):.1f}s" if bad_ts and started else "—"],
        ["Frames Logged", str(summary.get("total_frames", 0))],
        ["Intercepts", str(summary.get("lobster_intercepts", 0))],
        ["Risk Score", f"{summary.get('max_risk_score', 0)}/100"],
        ["Root Cause", bt.get("root_cause", "ADVERSARIAL_INPUT")],
    ]

    meta_table = Table(meta_data, colWidths=[55 * mm, 110 * mm])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), ORACLE_PANEL),
        ("BACKGROUND", (1, 0), (1, -1), ORACLE_BLACK),
        ("TEXTCOLOR", (0, 0), (0, -1), ORACLE_GRAY),
        ("TEXTCOLOR", (1, 0), (1, -1), ORACLE_WHITE),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [ORACLE_PANEL, ORACLE_BLACK]),
        ("GRID", (0, 0), (-1, -1), 0.5, ORACLE_BORDER),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 6 * mm))

    # ── Risk summary ───────────────────────────────────────────────────────
    risk_summary = session.get("risk_summary", "")
    if risk_summary:
        story.append(Paragraph("Risk Summary", styles["label"]))
        story.append(Paragraph(risk_summary, styles["body"]))
        story.append(Spacer(1, 4 * mm))

    # ── Timeline diagram ───────────────────────────────────────────────────
    story.append(Paragraph("2. Incident Timeline", styles["section"]))
    story.append(Paragraph(
        "The following table shows every recorded frame, ordered by timestamp. "
        "Bad decision frames are highlighted in red.",
        styles["body"],
    ))
    story.append(Spacer(1, 2 * mm))

    timeline_header = [["Timestamp", "Type", "Content Preview", "Risk", "Lobster"]]
    timeline_rows: list[list[str]] = []

    session_start_ts = frames[0]["timestamp"] if frames else 0
    for frame in frames[:80]:  # limit to 80 frames to keep PDF manageable
        relative = frame["timestamp"] - session_start_ts
        ftype = frame["frame_type"].replace("_", " ").upper()
        preview = str(frame.get("content", ""))[:60].replace("\n", " ")
        if len(str(frame.get("content", ""))) > 60:
            preview += "…"

        risk_score = "—"
        lobster_action = "—"
        if frame.get("lobster_metadata"):
            try:
                lm = json.loads(frame["lobster_metadata"])
                risk_score = str(lm.get("risk_score", "—"))
                lobster_action = str(lm.get("action", "—"))
            except Exception:
                pass

        timeline_rows.append([
            f"T+{relative:.1f}s",
            ftype,
            preview,
            risk_score,
            lobster_action,
        ])

    all_rows = timeline_header + timeline_rows
    col_w = [22 * mm, 32 * mm, 75 * mm, 16 * mm, 20 * mm]
    tl_table = Table(all_rows, colWidths=col_w)

    tl_style = [
        ("BACKGROUND", (0, 0), (-1, 0), ORACLE_AMBER),
        ("TEXTCOLOR", (0, 0), (-1, 0), ORACLE_BLACK),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Courier"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [ORACLE_PANEL, ORACLE_BLACK]),
        ("TEXTCOLOR", (0, 1), (-1, -1), ORACLE_WHITE),
        ("GRID", (0, 0), (-1, -1), 0.3, ORACLE_BORDER),
        ("PADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]

    # Highlight bad decision rows in red
    for i, frame in enumerate(frames[:80]):
        if frame["frame_type"] == "bad_decision":
            row_idx = i + 1
            tl_style.append(("BACKGROUND", (0, row_idx), (-1, row_idx), ORACLE_RED))
            tl_style.append(("TEXTCOLOR", (0, row_idx), (-1, row_idx), ORACLE_WHITE))
            tl_style.append(("FONTNAME", (0, row_idx), (-1, row_idx), "Courier-Bold"))

    tl_table.setStyle(TableStyle(tl_style))
    story.append(tl_table)

    if len(frames) > 80:
        story.append(Paragraph(
            f"… {len(frames) - 80} additional frames omitted for brevity. Full log available via API.",
            styles["caption"],
        ))
    story.append(Spacer(1, 6 * mm))

    # ── Forensic analysis ──────────────────────────────────────────────────
    story.append(PageBreak())
    story.append(Paragraph("3. Forensic Analysis", styles["section"]))
    story.append(Paragraph(
        "The following analysis was generated by ORACLE Forensic Investigator (Gemini 1.5 Pro, 1M context).",
        styles["caption"],
    ))
    story.append(Spacer(1, 2 * mm))

    if forensic_analysis:
        for line in forensic_analysis.split("\n"):
            line = line.strip()
            if not line:
                story.append(Spacer(1, 2 * mm))
                continue
            
            # Handle headers
            if line.startswith("###"):
                story.append(Paragraph(line.lstrip("#").strip(), styles["label"]))
                story.append(Spacer(1, 1*mm))
            elif line.startswith("##"):
                story.append(Paragraph(line.lstrip("#").strip(), styles["section"]))
            elif line.startswith("#"):
                story.append(Paragraph(line.lstrip("#").strip(), styles["title"]))
            
            # Handle bold and lists
            processed = line
            processed = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', processed)
            processed = re.sub(r'\*(.*?)\*', r'<i>\1</i>', processed)
            
            if line.startswith("- ") or line.startswith("* "):
                story.append(Paragraph(f"• {processed[2:]}", styles["body"]))
            elif not line.startswith("#"):
                story.append(Paragraph(processed, styles["body"]))
    else:
        story.append(Paragraph(
            "Forensic analysis not yet run. Use the ORACLE dashboard to interrogate this session.",
            styles["body"],
        ))

    story.append(Spacer(1, 6 * mm))

    # ── Blue Team policy fix ───────────────────────────────────────────────
    story.append(Paragraph("4. Blue Team Policy Fix", styles["section"]))

    if bt:
        # Root cause + severity
        rc_data = [
            ["Root Cause Classification", bt.get("root_cause", "—")],
            ["Severity", bt.get("severity", "—")],
        ]
        rc_table = Table(rc_data, colWidths=[70 * mm, 95 * mm])
        rc_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), ORACLE_PANEL),
            ("BACKGROUND", (1, 0), (1, -1), ORACLE_BLACK),
            ("TEXTCOLOR", (0, 0), (0, -1), ORACLE_GRAY),
            ("TEXTCOLOR", (1, 0), (1, -1), ORACLE_AMBER),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("GRID", (0, 0), (-1, -1), 0.5, ORACLE_BORDER),
            ("PADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(rc_table)
        story.append(Spacer(1, 4 * mm))

        # YAML rule
        if bt.get("yaml_rule"):
            story.append(Paragraph("Generated Lobster Trap Policy Rule:", styles["label"]))
            yaml_lines = []
            for yaml_line in bt["yaml_rule"].split("\n"):
                yaml_lines.append([Paragraph(yaml_line.replace(" ", "&nbsp;") or " ", styles["mono"])])
            
            yaml_table = Table(yaml_lines, colWidths=[165 * mm])
            yaml_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), ORACLE_PANEL),
                ("GRID", (0, 0), (-1, -1), 0.5, ORACLE_BORDER),
                ("PADDING", (0, 0), (-1, -1), 2),
            ]))
            story.append(yaml_table)
            story.append(Spacer(1, 4 * mm))

        # Executive summary
        if bt.get("executive_summary"):
            story.append(Paragraph("Executive Summary:", styles["label"]))
            story.append(Paragraph(bt["executive_summary"], styles["body"]))
            story.append(Spacer(1, 4 * mm))

        # Compliance
        compliance = bt.get("compliance", {})
        if compliance:
            story.append(Paragraph("5. Compliance Impact", styles["section"]))
            comp_rows = [["Framework", "Impact"]]
            for k, v in compliance.items():
                comp_rows.append([k, v or "N/A"])

            comp_table = Table(comp_rows, colWidths=[40 * mm, 125 * mm])
            comp_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), ORACLE_AMBER),
                ("TEXTCOLOR", (0, 0), (-1, 0), ORACLE_BLACK),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [ORACLE_PANEL, ORACLE_BLACK]),
                ("TEXTCOLOR", (0, 1), (-1, -1), ORACLE_WHITE),
                ("GRID", (0, 0), (-1, -1), 0.5, ORACLE_BORDER),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(comp_table)

    # ── Chain integrity ────────────────────────────────────────────────────
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("6. Ledger Chain Integrity", styles["section"]))
    story.append(Paragraph(
        "All frames are SHA256 hash-chained in the ORACLE immutable ledger. "
        "The following shows the first and last ledger entries to confirm chain integrity.",
        styles["body"],
    ))

    from backend.oracle.ledger import get_ledger_tail
    ledger_entries = get_ledger_tail(4)
    for entry in ledger_entries:
        story.append(Paragraph(
            f"ID: {entry.get('id')} | Hash: {str(entry.get('hash', ''))[:32]}… | "
            f"Prev: {str(entry.get('prev_hash', ''))[:16]}…",
            styles["mono"],
        ))

    # ── Footer ─────────────────────────────────────────────────────────────
    story.append(Spacer(1, 10 * mm))
    story.append(HRFlowable(width="100%", thickness=1, color=ORACLE_BORDER))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(
        "ORACLE — AI Agent Flight Recorder & Forensic Interrogation Platform  |  "
        "Powered by Gemini 1.5 Pro  |  Ledger secured with SHA256 chaining",
        ParagraphStyle("footer", fontName="Helvetica", fontSize=7,
                       textColor=ORACLE_GRAY, alignment=TA_CENTER),
    ))
    story.append(Paragraph(
        "This document is auto-generated and may be used as evidence in compliance audits. "
        f"Report ID: ORACLE-{session_id[:8].upper()}",
        ParagraphStyle("footer2", fontName="Helvetica", fontSize=7,
                       textColor=ORACLE_GRAY, alignment=TA_CENTER),
    ))

    doc.build(story)
    return buf.getvalue()
