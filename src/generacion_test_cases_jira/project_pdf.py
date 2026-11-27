"""Render the reviewed desktop project, keeping source images in Expected Result."""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

from .desktop_core import validate_steps


def plain_wiki(text: str) -> str:
    text = re.sub(r"\{color(?::[^}]+)?\}", "", text)
    text = re.sub(r"^h[1-6]\.\s*", "", text, flags=re.M)
    text = re.sub(r"!([^!\n]+)!", r"[Referencia de imagen del CSV: \1]", text)
    return text


def export_project_pdf(project: dict, output: Path) -> Path:
    validate_steps(project)
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import (
        Image,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    # Built-in fonts keep the renderer portable; Spanish characters are supported.
    body = ParagraphStyle(
        "Body",
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#23312E"),
        spaceAfter=8,
    )
    title = ParagraphStyle("Title", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17)
    small = ParagraphStyle("Small", parent=body, fontSize=8, leading=10)
    green = colors.HexColor("#17664D")

    def paragraph(text, style=body):
        return Paragraph(escape(plain_wiki(text)).replace("\n", "<br/>"), style)

    story = []
    width, height = landscape(A4)
    for n, step in enumerate(project["steps"], 1):
        if n > 1:
            story.append(PageBreak())
        story.extend([paragraph(f"Step {n:02d} / {len(project['steps'])}", small), Spacer(1, 6)])
        expected = [paragraph(step["expected_result"])]
        data = [paragraph(step["data"])]
        for im in step.get("images", []):
            image_path = Path(im["file"])
            if not image_path.is_file():
                raise ValueError(f"Falta la imagen {image_path.name}.")
            graphic = Image(str(image_path))
            max_width = 220 if im.get("target") == "data" else 370
            scale = min(max_width / graphic.imageWidth, 275 / graphic.imageHeight, 1)
            graphic.drawWidth = graphic.imageWidth * scale
            graphic.drawHeight = graphic.imageHeight * scale
            graphic.hAlign = "LEFT"
            target = data if im.get("target", "expected_result") == "data" else expected
            target.extend([Spacer(1, 5), graphic])
            caption = (
                "Evidencia aportada por QA" if im.get("target") == "data" else "Documento origen"
            )
            target.append(
                paragraph(
                    caption
                    + (f", página {im['source_page']}" if im.get("source_page") else "")
                    + ".",
                    small,
                )
            )
        if step.get("source_reference"):
            expected.append(paragraph("Origen: " + step["source_reference"], small))
        data.extend(
            [
                Spacer(1, 12),
                paragraph("Evidencias / resultado de ejecución:", small),
                paragraph(
                    "________________________________________________\n\n________________________________________________",
                    small,
                ),
            ]
        )
        table = Table(
            [
                [
                    paragraph("Action", title),
                    paragraph("Data", title),
                    paragraph("Expected Result", title),
                ],
                [[paragraph(step["action"], title)], data, expected],
            ],
            colWidths=[143, 240, width - 48 - 383],
            repeatRows=1,
            splitByRow=1,
            splitInRow=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EFEB")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), green),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CDD8D2")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ]
            )
        )
        story.append(table)

    def page_frame(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(green)
        canvas.rect(0, height - 62, width, 62, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        headline = paragraph(
            project["title"],
            ParagraphStyle("Header", parent=title, textColor=colors.white, fontSize=12, leading=14),
        )
        _, hh = headline.wrap(width - 250, 40)
        headline.drawOn(canvas, 24, height - 18 - hh)
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(width - 24, height - 25, "PENDIENTE REVISIÓN QA")
        canvas.drawRightString(width - 24, height - 44, "Versión " + project["version"])
        canvas.setFillColor(colors.HexColor("#53635D"))
        canvas.setFont("Helvetica", 8)
        canvas.drawString(24, 22, "Revisión QA: Pendiente | Comprobaciones pendientes de ejecución")
        canvas.drawRightString(width - 24, 22, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(output),
        pagesize=(width, height),
        leftMargin=24,
        rightMargin=24,
        topMargin=80,
        bottomMargin=43,
        title=project["title"],
        author="QA",
    )
    doc.build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    return output
