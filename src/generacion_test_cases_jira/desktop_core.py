"""Portable project files and input readers for the desktop application."""

from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import re
import shutil
from pathlib import Path

from .generator import detect_functional_requirements
from .source_loaders import load_from_file


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-") or "test-case"


def fingerprint(project: dict) -> str:
    payload = copy.deepcopy({k: project.get(k) for k in ("title", "version", "steps")})
    source = project.get("source_pdf")
    if source:
        if not Path(source).is_file():
            raise ValueError("No se encuentra el PDF funcional. Vuelve a seleccionarlo.")
        payload["source_sha256"] = hashlib.sha256(Path(source).read_bytes()).hexdigest()
    payload["demo"] = bool(project.get("demo"))
    for step in payload.get("steps", []):
        for im in step.get("images", []):
            p = Path(im["file"])
            if not p.is_file():
                raise ValueError(f"No se encuentra la imagen: {p.name}")
            im["file"] = "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def new_project() -> dict:
    return {
        "title": "",
        "version": "",
        "steps": [],
        "source": "",
        "source_text": "",
        "source_pdf": "",
        "approved_hash": "",
        "pdf_hash": "",
        "pdf_path": "",
        "jira_url": "",
        "qa_status": "PENDIENTE REVISIÓN QA",
        "qa_review": "Revisión QA: Pendiente",
    }


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError("No se reconoce la codificación del archivo.")


def read_csv_steps(path: Path) -> list[dict] | None:
    raw = read_text(path)
    try:
        dialect = csv.Sniffer().sniff(raw[:16384], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(raw), dialect=dialect)
    names = {str(h).strip().casefold(): h for h in reader.fieldnames or []}
    expected = names.get("expected result") or names.get("expected_result")
    if not {"action", "data"} <= names.keys() or not expected:
        return None
    rows = []
    for number, row in enumerate(reader, 2):
        action = (row.get(names["action"]) or "").strip()
        data = (row.get(names["data"]) or "").strip()
        result = (row.get(expected) or "").strip()
        if not any((action, data, result)):
            continue
        # Preserve Jira wiki text exactly. Missing required fields stay visible.
        rows.append(
            {
                "action": action,
                "data": data,
                "expected_result": result,
                "images": [],
                "source_reference": f"{path.name}, fila {number}",
            }
        )
    return rows


def load_project(path: Path) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw.get("steps"), list):
        raise ValueError("El archivo no contiene una lista de pasos.")
    project = new_project()
    project.update(raw)
    for step in project["steps"]:
        for key in ("action", "data", "expected_result"):
            if not isinstance(step.get(key), str):
                raise ValueError(f"Falta el campo {key} en un paso.")
        step.setdefault("images", [])
        for image in step["images"]:
            file = Path(image["file"])
            image["file"] = str(file if file.is_absolute() else (path.parent / file).resolve())
    source_pdf = project.get("source_pdf")
    if source_pdf and not Path(source_pdf).is_absolute():
        project["source_pdf"] = str((path.parent / source_pdf).resolve())
    project["approved_hash"] = ""
    project["pdf_hash"] = ""
    project["generated_hash"] = ""
    project["pdf_path"] = ""
    return project


def save_project(project: dict, path: Path) -> None:
    stored = copy.deepcopy(project)
    assets = path.parent / (path.stem + "_imagenes")
    for step in stored["steps"]:
        for image in step["images"]:
            src = Path(image["file"]).resolve()
            assets.mkdir(parents=True, exist_ok=True)
            name = hashlib.sha256(src.read_bytes()).hexdigest()[:12] + src.suffix.lower()
            dest = assets / name
            if src != dest.resolve():
                shutil.copy2(src, dest)
            image["file"] = dest.relative_to(path.parent).as_posix()
    if stored.get("source_pdf") and Path(stored["source_pdf"]).is_file():
        src = Path(stored["source_pdf"])
        assets.mkdir(parents=True, exist_ok=True)
        dest = assets / "funcional.pdf"
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        stored["source_pdf"] = dest.relative_to(path.parent).as_posix()
    stored["approved_hash"] = ""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8")


def analyze_source(path: Path) -> dict:
    if path.suffix.lower() == ".pdf":
        import pymupdf

        with pymupdf.open(path) as doc:
            pages = [page.get_text() for page in doc]
        text = "\n".join(pages)
    elif path.suffix.lower() == ".csv":
        # Use a CSV parser so embedded line breaks and delimiters are preserved.
        raw = read_text(path)
        try:
            dialect = csv.Sniffer().sniff(raw[:16384], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        text = "\n".join(" | ".join(row) for row in csv.reader(io.StringIO(raw), dialect))
        pages = []
    else:
        loaded = load_from_file(path)
        if not loaded.found:
            raise ValueError(loaded.error)
        text, pages = loaded.text, []
    return {
        "path": str(path.resolve()),
        "bytes": path.stat().st_size,
        "lines": len(text.splitlines()),
        "pages": pages,
        "text": text,
        "requirements": detect_functional_requirements(text),
    }


def draft_source(analysis: dict, title: str, version: str) -> list[dict]:
    """Extract review blocks. Preserve source behavior; never infer absent rules."""
    text = analysis["text"]
    requirements = analysis["requirements"]
    if not requirements:
        raise ValueError(
            "Información insuficiente para generar el test case. Es necesario el contenido funcional."
        )
    # Source paragraphs and named sections are reviewed together, not one row per line.
    rows, heading, collected, first_line = [], "", [], 1

    def flush():
        if not collected:
            return
        content = "\n".join(collected).strip()
        if not detect_functional_requirements(content):
            return
        action = heading.strip().rstrip(":")
        if not action:
            # A group without a named subject is evidence to review, not an executable step.
            return
        page_number = None
        if analysis["pages"]:
            for n, page in enumerate(analysis["pages"], 1):
                if collected[0] in page:
                    page_number = n
                    break
        rows.append(
            {
                "action": action,
                "data": f"Se revisa {action}.\nSe comprueban los puntos del resultado esperado y se adjuntan las evidencias de cada comprobación.",
                "expected_result": content,
                "images": [],
                "source_page": page_number,
                "source_reference": f"{Path(analysis['path']).name}, línea {first_line}",
            }
        )

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        is_heading = (
            bool(line)
            and len(line) < 100
            and (
                line.endswith(":")
                or line.startswith("#")
                or line in ("Modificaciones funcionales", "Funcionamiento")
            )
        )
        if is_heading:
            flush()
            heading, collected, first_line = line.lstrip("# ").strip(), [], n
        elif line:
            collected.append(line)
    flush()
    if not rows:
        raise ValueError(
            "Se ha leído el documento, pero no se pueden construir bloques QA con título y resultado suficientes. Revisa el texto en Análisis o importa un CSV de pasos."
        )
    return [
        {
            "action": "Versión " + version,
            "data": "Se revisa la versión instalada en el entorno de pruebas y se adjunta evidencia.",
            "expected_result": "La versión instalada coincide con la versión indicada para las pruebas: "
            + version
            + ".",
            "images": [],
            "source_reference": "Versión indicada por QA.",
        },
        *rows,
    ]


def validate_steps(project: dict) -> None:
    if project.get("source_sha256"):
        pdf = Path(project.get("source_pdf", ""))
        if (
            not pdf.is_file()
            or hashlib.sha256(pdf.read_bytes()).hexdigest() != project["source_sha256"]
        ):
            raise ValueError("El PDF funcional ha cambiado desde el análisis. Vuelve a analizarlo.")
    if not project.get("title", "").strip() or not project.get("version", "").strip():
        raise ValueError("Indica el título y la versión del test case.")
    if not project.get("steps"):
        raise ValueError("El test case no tiene pasos.")
    for n, step in enumerate(project["steps"], 1):
        for key, label in [
            ("action", "Action"),
            ("data", "Data"),
            ("expected_result", "Expected Result"),
        ]:
            if not step.get(key, "").strip():
                raise ValueError(f"El paso {n} tiene {label} vacío.")
        for image in step.get("images", []):
            if image.get("target", "expected_result") not in ("data", "expected_result"):
                raise ValueError(f"El paso {n} tiene una imagen sin campo de destino válido.")
    if not re.search(r"versi[oó]n", project["steps"][0]["action"], re.I):
        raise ValueError(
            "El primer paso debe ser la revisión de versión. Añádelo o muévelo al inicio."
        )


def prepare_upload(project: dict, folder: Path) -> Path:
    if project.get("demo"):
        raise ValueError("La demostración ficticia no puede publicarse en Jira.")
    validate_steps(project)
    if project.get("approved_hash") != fingerprint(project):
        raise ValueError("Revisa y aprueba el PDF actual antes de cargar Jira.")
    pdf = Path(project.get("pdf_path", ""))
    if not pdf.is_file() or hashlib.sha256(pdf.read_bytes()).hexdigest() != project.get("pdf_hash"):
        raise ValueError("El PDF aprobado no existe o ha cambiado. Vuelve a generarlo y revisarlo.")
    # An immutable bundle per content revision allows safe resume of the same upload.
    dest = folder / fingerprint(project)[:16]
    dest.mkdir(parents=True, exist_ok=True)
    result = {k: project[k] for k in ("title", "version", "qa_status", "qa_review")}
    result["attachment_prefix"] = "tc-" + fingerprint(project)[:10] + "-"
    result["steps"] = copy.deepcopy(project["steps"])
    for step in result["steps"]:
        for im in step["images"]:
            src = Path(im["file"])
            name = hashlib.sha256(src.read_bytes()).hexdigest()[:16] + src.suffix.lower()
            target = dest / name
            if not target.exists():
                shutil.copy2(src, target)
            im["file"] = name
    path = dest / "steps.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
