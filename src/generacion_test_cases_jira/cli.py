from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from .analyzer import analyze_document
from .exporters import export_csv, export_markdown
from .generator import generate_test_cases
from .models import SourceDocument
from .source_loaders import load_from_confluence_url, load_from_file, load_from_text


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="generar-test-cases-jira",
        description="Genera test cases Jira conservadores desde texto de Confluence.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Crea la estructura de carpetas necesaria")
    init_parser.add_argument("--base-dir", default=".", help="Carpeta base del proyecto")

    generate_parser = subparsers.add_parser("generate", help="Analiza la fuente y genera los test cases")
    _add_source_arguments(generate_parser)
    generate_parser.add_argument("--output-dir", default="data/output", help="Carpeta de salida")
    generate_parser.add_argument(
        "--no-recommendations",
        action="store_true",
        help="No anade recomendaciones separadas",
    )
    generate_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Compatibilidad: la sobrescritura ya esta activada por defecto",
    )
    generate_parser.add_argument(
        "--no-overwrite",
        action="store_true",
        help="Bloquea la generacion si ya existen archivos de salida",
    )

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Muestra lectura y requisitos detectados sin generar test cases",
    )
    _add_source_arguments(analyze_parser)

    debug_parser = subparsers.add_parser("debug", help="Alias de analyze para compatibilidad")
    _add_source_arguments(debug_parser)

    args = parser.parse_args()
    if args.command == "init":
        _create_structure(Path(args.base_dir))
        return 0
    if args.command == "generate":
        return _generate(args)
    if args.command in {"analyze", "debug"}:
        return _analyze(args)
    return 1


def _add_source_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("source", nargs="?", help="Archivo local de entrada, para compatibilidad")
    parser.add_argument("--file", help="Archivo local .md, .txt, .html, .pdf o .docx")
    parser.add_argument("--confluence-url", help="URL de Confluence a recuperar")
    parser.add_argument("--text", help="Contenido pegado manualmente")
    parser.add_argument("--stdin", action="store_true", help="Lee contenido pegado desde stdin")
    parser.add_argument("--title", help="Titulo del test case")
    parser.add_argument("--url", default=None, help="URL de trazabilidad de Confluence")
    parser.add_argument(
        "--first-lines",
        type=int,
        default=12,
        help="Numero de primeras lineas a mostrar en el analisis",
    )


def _create_structure(base_dir: Path) -> None:
    for relative in ("data/input", "data/output", "config"):
        (base_dir / relative).mkdir(parents=True, exist_ok=True)


def _generate(args: argparse.Namespace) -> int:
    document = _load_document(args)
    analysis = analyze_document(document, first_lines_limit=args.first_lines)
    _print_analysis(analysis)
    if not analysis.can_generate:
        print("No se genera el test case.")
        print(f"Motivo: {analysis.blocking_reason}")
        return 3

    result = generate_test_cases(
        document,
        include_recommendations=not args.no_recommendations,
    )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(document.title)
    csv_path = output_dir / f"{slug}.csv"
    md_path = output_dir / f"{slug}.md"
    existing_paths = [path for path in (csv_path, md_path) if path.exists()]
    if args.no_overwrite and existing_paths:
        print("No se ha generado la salida porque ya existen archivos:")
        for path in existing_paths:
            print(f"- {path}")
        print("Ejecuta sin --no-overwrite para sobrescribirlos.")
        return 2

    export_csv(result, csv_path)
    export_markdown(result, md_path)

    print(f"Generado Markdown: {md_path}")
    print(f"Generado CSV: {csv_path}")
    print(f"Archivos existentes sobrescritos: {'Si' if existing_paths else 'No'}")
    if result.warnings:
        print("Avisos:")
        for warning in result.warnings:
            print(f"- {warning}")
    return 0


def _analyze(args: argparse.Namespace) -> int:
    document = _load_document(args)
    analysis = analyze_document(document, first_lines_limit=args.first_lines)
    _print_analysis(analysis)
    return 0 if analysis.can_generate else 3


def _load_document(args: argparse.Namespace) -> SourceDocument:
    selected_sources = [
        value
        for value in (args.file, args.confluence_url, args.text, args.stdin, args.source)
        if value
    ]
    if len(selected_sources) != 1:
        raise SystemExit(
            "Indica una unica fuente: archivo posicional, --file, --confluence-url, --text o --stdin."
        )

    if args.confluence_url:
        return load_from_confluence_url(args.confluence_url, title=args.title)
    if args.text:
        if not args.title:
            raise SystemExit("Para --text debes indicar --title.")
        return load_from_text(args.text, title=args.title, url=args.url)
    if args.stdin:
        if not args.title:
            raise SystemExit("Para --stdin debes indicar --title.")
        return load_from_text(sys.stdin.read(), title=args.title, url=args.url)

    file_path = Path(args.file or args.source)
    return load_from_file(file_path, title=args.title, url=args.url)


def _print_analysis(analysis) -> None:
    document = analysis.document
    print(f"URL utilizada: {document.url or '(no informada)'}")
    print(f"Fuente leida: {document.origin or '(no informada)'}")
    print(f"Pagina/archivo encontrado: {'Si' if document.found else 'No'}")
    print(f"Titulo detectado: {document.title or '(no detectado)'}")
    print(f"Tamano del contenido recuperado: {document.size_bytes} bytes")
    print(f"Numero de lineas procesadas: {analysis.line_count}")
    print("Primeras lineas detectadas:")
    if analysis.first_lines:
        for index, line in analysis.first_lines:
            print(f"{index}: {line}")
    else:
        print("(sin contenido)")

    print("Lineas utiles detectadas:")
    if analysis.useful_lines:
        for line_number, line in analysis.useful_lines:
            print(f"{line_number}: {line}")
    else:
        print("(ninguna)")

    print("Requisitos funcionales detectados:")
    if analysis.functional_requirements:
        for line_number, requirement in analysis.functional_requirements:
            print(f"{line_number}: {requirement}")
    else:
        print("(ninguno)")
    print(f"Generacion permitida: {'Si' if analysis.can_generate else 'No'}")
    if analysis.blocking_reason:
        print(f"Motivo bloqueo: {analysis.blocking_reason}")


def _slugify(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "test-case"


if __name__ == "__main__":
    raise SystemExit(main())
