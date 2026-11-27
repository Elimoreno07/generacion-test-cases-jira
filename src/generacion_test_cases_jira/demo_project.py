"""Explicit fictional fixture, never evidence of a Sage functional requirement."""

from pathlib import Path
import json

from .corporate_engine import build_request, accept_response
from .desktop_core import new_project


def create_demo(folder: Path) -> dict:
    from reportlab.pdfgen import canvas

    folder.mkdir(parents=True, exist_ok=True)
    pdf = folder / "funcional_ficticio.pdf"
    c = canvas.Canvas(str(pdf))
    c.setTitle("DEMOSTRACION FICTICIA: no utilizar en pruebas reales")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, 790, "DEMOSTRACION FICTICIA - SIN DATOS DE SAGE")
    c.setFont("Helvetica", 11)
    c.drawString(40, 735, "El campo Nombre de revision es de solo lectura.")
    c.drawString(40, 710, "La lista Estado contiene Borrador y Revisado.")
    c.showPage()
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, 790, "PANTALLA FICTICIA PARA REVISAR EL FORMATO")
    c.setFont("Helvetica", 11)
    c.rect(40, 620, 500, 120)
    c.drawString(55, 710, "Nombre de revision: Revision de ejemplo")
    c.drawString(55, 670, "Estado: Borrador")
    c.save()
    title, version = "DEMOSTRACION FICTICIA: revision de documento", "DEMO"
    request = build_request(pdf, title, version)
    requirements = [
        {
            "id": "r1",
            "name": "Nombre de revision",
            "page": 1,
            "quote": "El campo Nombre de revision es de solo lectura.",
        },
        {
            "id": "r2",
            "name": "Estado",
            "page": 1,
            "quote": "La lista Estado contiene Borrador y Revisado.",
        },
    ]
    steps = []
    for requirement in requirements:
        steps.append(
            {
                "action": requirement["name"],
                "data": "Se comprueba " + requirement["name"] + " según el documento ficticio.",
                "expected_result": requirement["quote"],
                "requirement_ids": [requirement["id"]],
                "sources": [{"page": 1, "quote": requirement["quote"], "kind": "text"}],
                "images": [{"page": 2, "box": [0.05, 0.08, 0.95, 0.35]}],
            }
        )
    response = {key: request[key] for key in ["protocol_version", "request_id", "source_sha256"]}
    response["draft"] = {
        "requirements": requirements,
        "steps": steps,
        "warnings": ["Ejemplo ficticio. Publicación en Jira bloqueada."],
    }
    (folder / "respuesta_ejemplo.json").write_text(
        json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    result = accept_response(pdf, title, version, response, folder / "imagenes")
    project = new_project()
    project.update(
        result, title=title, version=version, source_pdf=str(pdf), source=str(pdf), demo=True
    )
    return project
