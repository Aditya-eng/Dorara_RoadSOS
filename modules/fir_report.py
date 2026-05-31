"""
FIR Report Generator — ROADSoS
================================
Generates a First Information Report (FIR) PDF ready for submission to
a police station. Falls back to a plain-text file if ReportLab is not installed.

The layout follows the standard fields used by Indian traffic police, but
includes a 'Country / Jurisdiction' section so it can be adapted globally.

Output directory
----------------
All files are written to  outputs/fir_reports/
Filenames pattern: FIR_<session_id>_<unix_ts>.pdf   (or .txt)

Dependencies (optional for PDF, required for plain text)
---------------------------------------------------------
    pip install reportlab
"""

import logging
import os
import time
import uuid
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

OUTPUT_DIR = os.path.join("outputs", "fir_reports")


class FIRReportGenerator:
    """
    Generates FIR reports.

    Call ``generate(data)`` — it returns the absolute path to the output file.
    The caller is responsible for serving the file (e.g. via FastAPI FileResponse).
    """

    def __init__(self) -> None:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        self._pdf_ok = self._check_reportlab()

    # ── Public ─────────────────────────────────────────────────────────────────

    def generate(self, data: dict) -> str:
        """
        Generate and return path to the FIR document.

        Expected keys in ``data``
        -------------------------
        session_id      : str
        location        : {lat, lng, accuracy, address?}
        accident_time   : str  (ISO or human-readable)
        description     : str
        injuries        : list[str]
        vehicles        : list[{type, registration, make_model, driver_name?}]
        witnesses       : int
        reporter_name   : str  (optional)
        reporter_phone  : str  (optional)
        """
        report_id = (
            f"FIR_{data.get('session_id', uuid.uuid4().hex[:8])}"
            f"_{int(time.time())}"
        )
        if self._pdf_ok:
            return self._pdf(data, report_id)
        return self._txt(data, report_id)

    # ── PDF ────────────────────────────────────────────────────────────────────

    def _pdf(self, data: dict, report_id: str) -> str:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import (
            HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table,
            TableStyle,
        )

        filepath = os.path.join(OUTPUT_DIR, f"{report_id}.pdf")
        doc = SimpleDocTemplate(
            filepath, pagesize=A4,
            rightMargin=2 * cm, leftMargin=2 * cm,
            topMargin=2 * cm, bottomMargin=2 * cm,
        )

        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("h1", parent=styles["Title"], fontSize=15,
                             textColor=colors.HexColor("#1a1a2e"), alignment=TA_CENTER)
        sub = ParagraphStyle("sub", parent=styles["Normal"], fontSize=9,
                             textColor=colors.HexColor("#555555"), alignment=TA_CENTER,
                             spaceAfter=10)
        sec = ParagraphStyle("sec", parent=styles["Heading3"], fontSize=10,
                             textColor=colors.white, backColor=colors.HexColor("#2c3e50"),
                             spaceBefore=12, spaceAfter=4, leftIndent=-4, rightIndent=-4,
                             borderPad=5)
        body = ParagraphStyle("body", parent=styles["Normal"], fontSize=9,
                              textColor=colors.HexColor("#222222"), leading=14)
        footer_s = ParagraphStyle("footer", parent=styles["Normal"], fontSize=7,
                                  textColor=colors.HexColor("#888888"), alignment=TA_CENTER)

        def table(rows, header=False):
            t = Table(rows, repeatRows=1 if header else 0)
            ts = [
                ("FONTSIZE",  (0, 0), (-1, -1), 8),
                ("GRID",      (0, 0), (-1, -1), 0.25, colors.HexColor("#dddddd")),
                ("PADDING",   (0, 0), (-1, -1), 5),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1),
                 [colors.HexColor("#f7f7f7"), colors.white]),
            ]
            if header:
                ts += [
                    ("BACKGROUND",  (0, 0), (-1, 0), colors.HexColor("#2c3e50")),
                    ("TEXTCOLOR",   (0, 0), (-1, 0), colors.white),
                    ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
                ]
            t.setStyle(TableStyle(ts))
            return t

        now = datetime.now()
        story = []

        # ── Header ────────────────────────────────────────────────────────────
        story += [
            Paragraph("FIRST INFORMATION REPORT (FIR)", h1),
            Paragraph("Road Traffic Accident — Generated by ROADSoS Emergency Platform", sub),
            HRFlowable(width="100%", thickness=2, color=colors.HexColor("#cc0000")),
            Spacer(1, 0.3 * cm),
        ]

        # Report meta
        story.append(table([
            ["Report ID:", report_id,
             "Date:", now.strftime("%d %B %Y")],
            ["Time of Report:", now.strftime("%H:%M:%S"),
             "Accident Time:", data.get("accident_time", "—")],
        ]))
        story.append(Spacer(1, 0.4 * cm))

        # ── 1. Location ───────────────────────────────────────────────────────
        loc = data.get("location", {})
        story += [
            Paragraph("1. ACCIDENT LOCATION", sec),
            table([
                ["Latitude",  str(loc.get("lat", "—")),
                 "Longitude", str(loc.get("lng", "—"))],
                ["Accuracy",  f"{loc.get('accuracy', '—')} m",
                 "Address",   loc.get("address", "Not provided")],
            ]),
            Spacer(1, 0.2 * cm),
        ]

        # ── 2. Description ────────────────────────────────────────────────────
        story += [
            Paragraph("2. NATURE OF ACCIDENT", sec),
            Paragraph(data.get("description", "No description provided."), body),
            Spacer(1, 0.2 * cm),
        ]

        # ── 3. Vehicles ───────────────────────────────────────────────────────
        story.append(Paragraph("3. VEHICLES INVOLVED", sec))
        vehicles = data.get("vehicles") or []
        if vehicles:
            rows = [["#", "Type", "Registration", "Make / Model", "Driver"]]
            rows += [
                [str(i + 1), v.get("type", "—"), v.get("registration", "—"),
                 v.get("make_model", "—"), v.get("driver_name", "Unknown")]
                for i, v in enumerate(vehicles)
            ]
            story.append(table(rows, header=True))
        else:
            story.append(Paragraph("No vehicle details provided.", body))
        story.append(Spacer(1, 0.2 * cm))

        # ── 4. Injuries ───────────────────────────────────────────────────────
        story.append(Paragraph("4. INJURIES REPORTED", sec))
        for inj in (data.get("injuries") or []):
            story.append(Paragraph(f"• {inj}", body))
        if not data.get("injuries"):
            story.append(Paragraph("No injury details provided.", body))
        story.append(Spacer(1, 0.2 * cm))

        # ── 5. Witnesses ──────────────────────────────────────────────────────
        story += [
            Paragraph("5. WITNESSES", sec),
            Paragraph(f"Number of witnesses present at the scene: {data.get('witnesses', 0)}", body),
            Spacer(1, 0.2 * cm),
        ]

        # ── 6. Reporter ───────────────────────────────────────────────────────
        story += [
            Paragraph("6. REPORTER INFORMATION", sec),
            table([
                ["Name:", data.get("reporter_name", "Not provided"),
                 "Phone:", data.get("reporter_phone", "Not provided")],
            ]),
            Spacer(1, 0.5 * cm),
        ]

        # ── Footer ────────────────────────────────────────────────────────────
        story += [
            HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cccccc")),
            Spacer(1, 0.2 * cm),
            Paragraph(
                f"Auto-generated by ROADSoS. Present at nearest police station. "
                f"Report ID: {report_id}",
                footer_s,
            ),
        ]

        doc.build(story)
        logger.info("PDF FIR generated: %s", filepath)
        return filepath

    # ── Plain-text fallback ────────────────────────────────────────────────────

    def _txt(self, data: dict, report_id: str) -> str:
        filepath = os.path.join(OUTPUT_DIR, f"{report_id}.txt")
        loc  = data.get("location", {})
        now  = datetime.now().strftime("%d %B %Y %H:%M:%S")
        sep  = "=" * 62

        lines = [
            sep,
            "        FIRST INFORMATION REPORT (FIR) — ROADSoS",
            sep,
            f"Report ID    : {report_id}",
            f"Generated At : {now}",
            f"Accident Time: {data.get('accident_time', '—')}",
            "",
            "--- ACCIDENT LOCATION ---",
            f"Latitude  : {loc.get('lat', '—')}",
            f"Longitude : {loc.get('lng', '—')}",
            f"Accuracy  : {loc.get('accuracy', '—')} m",
            f"Address   : {loc.get('address', 'Not provided')}",
            "",
            "--- DESCRIPTION ---",
            data.get("description", "No description provided."),
            "",
            "--- VEHICLES INVOLVED ---",
        ]
        for i, v in enumerate(data.get("vehicles") or []):
            lines.append(
                f"  {i+1}. {v.get('type','')} | {v.get('registration','')} "
                f"| {v.get('make_model','')} | Driver: {v.get('driver_name','Unknown')}"
            )
        if not data.get("vehicles"):
            lines.append("  None provided.")

        lines += ["", "--- INJURIES ---"]
        for inj in (data.get("injuries") or []):
            lines.append(f"  - {inj}")
        if not data.get("injuries"):
            lines.append("  None provided.")

        lines += [
            "",
            f"Witnesses   : {data.get('witnesses', 0)}",
            "",
            "--- REPORTER ---",
            f"Name  : {data.get('reporter_name', 'Not provided')}",
            f"Phone : {data.get('reporter_phone', 'Not provided')}",
            "",
            sep,
            "Submit this report at the nearest police station.",
            sep,
        ]

        with open(filepath, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))

        logger.info("TXT FIR generated: %s", filepath)
        return filepath

    # ── Internal ──────────────────────────────────────────────────────────────

    @staticmethod
    def _check_reportlab() -> bool:
        try:
            from reportlab.lib.pagesizes import A4  # noqa: F401
            return True
        except ImportError:
            logger.warning(
                "ReportLab not installed — FIR will be plain text. "
                "Install: pip install reportlab"
            )
            return False
