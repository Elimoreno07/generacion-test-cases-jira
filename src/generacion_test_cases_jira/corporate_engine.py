"""Offline exchange contract and an explicit, IT-owned analysis extension point."""

from __future__ import annotations

import base64
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import zipfile

from .pdf_qa_engine import PROMPT, SCHEMA, materialize_draft

PROTOCOL = 1
PROVIDER_ENV = "TESTCASES_QA_PROVIDER"
MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_PAGES = 80


def provider_name() -> str:
    return os.environ.get(PROVIDER_ENV, "").strip()


def build_request(pdf: Path, title: str, version: str) -> dict:
    import pymupdf

    if not title.strip() or not version.strip():
        raise ValueError("Indica el título y la versión solicitada por QA.")
    if pdf.suffix.lower() != ".pdf" or not pdf.is_file():
        raise ValueError("Selecciona un PDF funcional existente.")
    raw = pdf.read_bytes()
    if len(raw) > MAX_PDF_BYTES:
        raise ValueError("El PDF supera 100 MB. No se ha enviado ni recortado.")
    sha = hashlib.sha256(raw).hexdigest()
    pages = []
    with pymupdf.open(stream=raw, filetype="pdf") as document:
        if document.needs_pass:
            raise ValueError("El PDF está protegido. Solicita una copia autorizada sin contraseña.")
        if not 1 <= len(document) <= MAX_PAGES:
            raise ValueError("Se admiten de 1 a 80 páginas. No se analiza un documento parcial.")
        for n, page in enumerate(document, 1):
            scale = min(1.4, 1800 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            pages.append(
                {
                    "number": n,
                    "text": page.get_text(),
                    "image_png_base64": base64.b64encode(pix.tobytes("png")).decode("ascii"),
                }
            )
    identity = {
        "protocol_version": PROTOCOL,
        "title": title.strip(),
        "version": version.strip(),
        "source_sha256": sha,
    }
    request_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return {
        **identity,
        "request_id": request_id,
        "source_name": pdf.name,
        "source_bytes": len(raw),
        "pages": pages,
        "instructions": PROMPT,
        "draft_schema": SCHEMA,
        "constraints": {
            "qa_review_required": True,
            "sage_read_only": True,
            "no_credentials_in_response": True,
        },
    }


def export_request(pdf: Path, title: str, version: str, output: Path) -> Path:
    request = build_request(pdf, title, version)
    if output.resolve() == pdf.resolve():
        raise ValueError("La solicitud no puede sustituir el PDF funcional.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("solicitud.json", json.dumps(request, ensure_ascii=False, indent=2))
        raw = pdf.read_bytes()
        if hashlib.sha256(raw).hexdigest() != request["source_sha256"]:
            raise ValueError("El PDF cambió durante la preparación. Repite la operación.")
        archive.writestr("funcional.pdf", raw)
        for page in request["pages"]:
            archive.writestr(
                f"paginas/pagina-{page['number']:03d}.png",
                base64.b64decode(page["image_png_base64"]),
            )
    return output


def _validate_shape(value, schema, location="borrador"):
    kind = schema["type"]
    types = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float)}
    if not isinstance(value, types[kind]) or (
        kind in ("integer", "number") and isinstance(value, bool)
    ):
        raise ValueError(f"Formato no válido en {location}: se esperaba {kind}.")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"Valor no permitido en {location}.")
    if kind == "object":
        if set(schema.get("required", [])) - value.keys():
            raise ValueError(f"Faltan campos en {location}.")
        if (
            schema.get("additionalProperties") is False
            and value.keys() - schema["properties"].keys()
        ):
            raise ValueError(f"Campos no admitidos en {location}.")
        for key, item in value.items():
            _validate_shape(item, schema["properties"][key], location + "." + key)
    elif kind == "array":
        if len(value) > 2000:
            raise ValueError(f"Demasiados elementos en {location}.")
        for n, item in enumerate(value):
            _validate_shape(item, schema["items"], f"{location}[{n}]")
    elif kind == "string" and len(value) > 100000:
        raise ValueError(f"Texto excesivo en {location}.")


def accept_response(pdf: Path, title: str, version: str, response: dict, cache: Path) -> dict:
    request = build_request(pdf, title, version)
    if (
        not isinstance(response, dict)
        or type(response.get("protocol_version")) is not int
        or response.get("protocol_version") != PROTOCOL
        or response.get("request_id") != request["request_id"]
        or response.get("source_sha256") != request["source_sha256"]
    ):
        raise ValueError(
            "El borrador no corresponde al PDF, título y versión actuales. No se importa."
        )
    draft = copy.deepcopy(response.get("draft"))
    _validate_shape(draft, SCHEMA)
    if not draft["requirements"] or not draft["steps"]:
        raise ValueError(
            "Información insuficiente para generar el test case. Es necesario el contenido funcional."
        )
    for step in draft["steps"]:
        if re.search(r"pendiente\s+(?:de\s+)?validar", step["expected_result"], re.I):
            raise ValueError(
                "Un Expected Result usa PENDIENTE VALIDAR en lugar de un resultado documentado."
            )
        if any(not str(item).strip() for item in step["requirement_ids"]):
            raise ValueError("Hay referencias de requisito vacías.")
    text = [" ".join(p["text"].split()) for p in request["pages"]]
    image_quotes = {
        (r["page"], " ".join(r["quote"].split()))
        for step in draft["steps"]
        for r in step["sources"]
        if r["kind"] == "image"
    }
    for requirement in draft["requirements"]:
        page, quote = requirement["page"], " ".join(requirement["quote"].split())
        if (
            not requirement["id"].strip()
            or not requirement["name"].strip()
            or not 1 <= page <= len(text)
            or not quote
        ):
            raise ValueError("Un requisito no tiene identificación ni origen suficientes.")
        if quote not in text[page - 1] and (page, quote) not in image_quotes:
            raise ValueError(
                "Una cita de requisito no aparece en la página ni tiene referencia visual verificable."
            )
    result = materialize_draft(pdf, draft, [p["text"] for p in request["pages"]], version, cache)
    result["warnings"].append(
        "La trazabilidad automática no acredita cobertura ni exactitud semántica. Revisar todas las reglas y capturas antes de aprobar."
    )
    result["source_sha256"] = request["source_sha256"]
    return result


def import_response(pdf: Path, title: str, version: str, path: Path, cache: Path) -> dict:
    if path.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("El borrador supera el tamaño máximo de 20 MB.")
    try:
        response = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("El archivo no contiene un borrador JSON válido.") from None
    return accept_response(pdf, title, version, response, cache)


def generate(pdf: Path, title: str, version: str, cache: Path) -> dict:
    provider = provider_name()
    if not provider:
        raise ValueError(
            "Motor corporativo pendiente de configuración por Informática. No se ha enviado el PDF ni generado pasos. Puedes exportar una solicitud e importar un borrador revisado."
        )
    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*", provider):
        raise ValueError("La integración corporativa configurada no tiene formato módulo:función.")
    module, function = provider.split(":")
    request = build_request(pdf, title, version)
    try:
        adapter = getattr(importlib.import_module(module), function)
        response = adapter(request)
    except Exception:
        raise ValueError(
            "El adaptador corporativo no ha completado el análisis. Informática debe revisar disponibilidad, permisos y límites de tiempo. No se ha aceptado un borrador parcial."
        ) from None
    return accept_response(pdf, title, version, response, cache)
