from generacion_test_cases_jira.analyzer import analyze_document
from generacion_test_cases_jira.models import SourceDocument
from generacion_test_cases_jira.source_loaders import load_from_file, load_from_text


def test_analysis_blocks_title_only_content():
    document = SourceDocument(
        title="Nuevo check en Reserva de Capitalizacion",
        url="https://confluence.example/page",
        text="# Nuevo check en Reserva de Capitalizacion",
        origin="https://confluence.example/page",
        found=True,
        size_bytes=42,
    )

    analysis = analyze_document(document)

    assert not analysis.can_generate
    assert "Solo se ha recuperado el titulo" in analysis.blocking_reason


def test_analysis_allows_functional_content():
    document = load_from_text(
        'Se muestra la casilla "Entidad INCN < 1 millon de EUR" en la pantalla Reserva de Capitalizacion.',
        title="Caso",
    )

    analysis = analyze_document(document)

    assert analysis.can_generate
    assert analysis.functional_requirements


def test_missing_file_is_controlled_failure(tmp_path):
    document = load_from_file(tmp_path / "no_existe.md", title="Caso")

    analysis = analyze_document(document)

    assert not analysis.can_generate
    assert not analysis.document.found
    assert analysis.document.error == "Archivo no encontrado."
