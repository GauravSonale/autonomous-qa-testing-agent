"""PDF and CSV QA report generators."""

import csv
from pathlib import Path

from app.core.config import get_settings
from app.db.models import Bug, Project, TestExecution, TestResult

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    _REPORTLAB_AVAILABLE = True
except ImportError:  # pragma: no cover - fallback when native PIL._imaging DLL is blocked
    _REPORTLAB_AVAILABLE = False


def _write_pure_python_pdf(pdf_file: Path, lines: list[str]) -> None:
    """Generate a valid PDF 1.4 document using pure Python when ReportLab/PIL DLLs are unavailable."""
    safe_lines = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")[:95] for ln in lines[:45]]
    stream_cmds = ["BT", "/F1 10 Tf", "50 750 Td", "14 TL"]
    for idx, line in enumerate(safe_lines):
        if idx == 0:
            stream_cmds.append(f"({line}) Tj")
        else:
            stream_cmds.append(f"T* ({line}) Tj")
    stream_cmds.append("ET")
    stream_data = "\n".join(stream_cmds).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("ascii") + stream_data + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    pdf_file.write_bytes(bytes(buf))


def generate_pdf_report(
    project: Project,
    execution: TestExecution,
    results: list[TestResult],
    bugs: list[Bug],
) -> str:
    """Create a structured executive QA execution report in PDF format."""
    settings = get_settings()
    reports_dir = settings.artifacts_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    pdf_file = reports_dir / f"qa_report_exec_{execution.id}.pdf"

    if not _REPORTLAB_AVAILABLE:
        lines = [
            f"Autonomous QA Testing Report - {project.name}",
            f"Target URL: {project.base_url}",
            f"Execution ID: #{execution.id} | Status: {execution.status}",
            f"Summary: {execution.ai_summary}",
            f"Metrics: Total={execution.total_tests}, Passed={execution.passed_tests}, Failed={execution.failed_tests}, Duration={execution.duration_ms}ms",
            "--- Test Results ---",
        ]
        for r in results:
            lines.append(f"TC #{r.test_case_id}: {r.status.upper()} ({r.duration_ms}ms) - {r.error_message or 'OK'}")
        if bugs:
            lines.append("--- Detected Bugs ---")
            for b in bugs[:15]:
                lines.append(f"[{b.severity.upper()}] {b.title} | Fix: {b.suggested_fix}")
        _write_pure_python_pdf(pdf_file, lines)
        return str(pdf_file)

    doc = SimpleDocTemplate(str(pdf_file), pagesize=letter)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"Autonomous QA Testing Report - {project.name}", styles["Title"]))
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(f"Target URL: {project.base_url}", styles["Normal"]))
    elements.append(Paragraph(f"Execution ID: #{execution.id} | Status: {execution.status}", styles["Normal"]))
    elements.append(Paragraph(f"Summary: {execution.ai_summary}", styles["Normal"]))
    elements.append(Spacer(1, 14))

    summary_data = [
        ["Total Tests", "Passed", "Failed", "Duration (ms)", "Bugs Linked"],
        [
            str(execution.total_tests),
            str(execution.passed_tests),
            str(execution.failed_tests),
            str(execution.duration_ms),
            str(len(bugs)),
        ],
    ]
    summary_table = Table(summary_data, colWidths=[100, 90, 90, 110, 100])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 18))

    elements.append(Paragraph("Test Case Results", styles["Heading2"]))
    result_rows = [["Test Case ID", "Status", "Duration (ms)", "Error / Notes"]]
    for r in results:
        result_rows.append(
            [
                str(r.test_case_id),
                r.status.upper(),
                str(r.duration_ms),
                (r.error_message or "OK")[:90],
            ]
        )
    res_table = Table(result_rows, colWidths=[80, 75, 85, 260])
    res_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(res_table)
    elements.append(Spacer(1, 18))

    if bugs:
        elements.append(Paragraph("Detected Bugs & AI Root Cause Analysis", styles["Heading2"]))
        for b in bugs[:15]:
            elements.append(
                Paragraph(
                    f"<b>[{b.severity.upper()}] {b.title}</b><br/>"
                    f"Root Cause: {b.root_cause}<br/>"
                    f"Suggested Fix: {b.suggested_fix}",
                    styles["Normal"],
                )
            )
            elements.append(Spacer(1, 8))

    doc.build(elements)
    return str(pdf_file)


def generate_csv_report(
    project: Project,
    execution: TestExecution,
    results: list[TestResult],
) -> str:
    """Export granular test execution results to CSV."""
    settings = get_settings()
    reports_dir = settings.artifacts_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    csv_file = reports_dir / f"qa_report_exec_{execution.id}.csv"

    with open(csv_file, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "project_name",
                "execution_id",
                "test_result_id",
                "test_case_id",
                "status",
                "duration_ms",
                "console_errors_count",
                "network_failures_count",
                "error_message",
            ]
        )
        for r in results:
            writer.writerow(
                [
                    project.name,
                    execution.id,
                    r.id,
                    r.test_case_id,
                    r.status,
                    r.duration_ms,
                    len(r.console_errors or []),
                    len(r.network_failures or []),
                    r.error_message,
                ]
            )
    return str(csv_file)
