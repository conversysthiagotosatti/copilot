"""PDF export for business reports (ReportLab)."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.report_schemas import BusinessReport, ReportSection


def _fmt_dt(dt: datetime | None) -> str:
    if not dt:
        return "—"
    if isinstance(dt, str):
        return dt[:19].replace("T", " ")
    return dt.strftime("%d/%m/%Y %H:%M UTC")


def _table_from_items(items: list[dict[str, Any]], max_rows: int = 30) -> Table | None:
    if not items:
        return None
    keys: list[str] = []
    for row in items[:max_rows]:
        for k in row:
            if k not in keys:
                keys.append(k)
    if not keys:
        return None
    header = [k.replace("_", " ").title() for k in keys]
    data = [header]
    for row in items[:max_rows]:
        data.append([str(row.get(k, "")) for k in keys])
    t = Table(data, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6f8")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return t


def report_to_pdf(report: BusinessReport) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=report.title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=16,
        spaceAfter=6,
        textColor=colors.HexColor("#0b1f33"),
    )
    sub_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#4a5568"),
        spaceAfter=12,
    )
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, leading=12)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11, spaceBefore=10, spaceAfter=6)

    story: list[Any] = []
    story.append(Paragraph(report.title, title_style))
    story.append(Paragraph(report.subtitle or "", sub_style))
    meta = (
        f"Período: {report.period_label} | "
        f"De {_fmt_dt(report.date_from)} até {_fmt_dt(report.date_to)} | "
        f"Gerado em {_fmt_dt(report.generated_at)}"
    )
    if report.tenant_id:
        meta += f" | Tenant: {report.tenant_id}"
    meta += f" | Escopo: {report.scope}"
    story.append(Paragraph(meta, sub_style))

    if report.kpis:
        story.append(Paragraph("KPIs principais", h2))
        kpi_rows = [["Indicador", "Valor"]]
        for k, v in report.kpis.items():
            kpi_rows.append([k.replace("_", " ").title(), str(v)])
        kt = Table(kpi_rows, colWidths=[8 * cm, 8 * cm])
        kt.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3d8bfd")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ]
            )
        )
        story.append(kt)
        story.append(Spacer(1, 0.4 * cm))

    if report.executive_summary:
        story.append(Paragraph("Resumo executivo", h2))
        story.append(Paragraph(report.executive_summary.replace("\n", "<br/>"), body))
        story.append(Spacer(1, 0.3 * cm))

    for section in report.sections:
        story.append(Paragraph(section.title, h2))
        if section.narrative:
            story.append(Paragraph(section.narrative, body))
        tbl = _table_from_items(section.items)
        if tbl:
            story.append(tbl)
        else:
            story.append(Paragraph("Sem dados.", body))
        story.append(Spacer(1, 0.25 * cm))

    if report.recommendations:
        story.append(Paragraph("Recomendações", h2))
        for i, rec in enumerate(report.recommendations, 1):
            story.append(Paragraph(f"{i}. {rec}", body))

    story.append(Spacer(1, 0.5 * cm))
    story.append(
        Paragraph(
            "<i>Conversys AI Observability — relatório gerado automaticamente a partir de telemetria e dados do marketplace.</i>",
            ParagraphStyle("Footer", parent=styles["Normal"], fontSize=7, textColor=colors.grey),
        )
    )

    doc.build(story)
    return buf.getvalue()
