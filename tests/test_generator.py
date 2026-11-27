from generacion_test_cases_jira.generator import detect_functional_requirements, generate_test_cases
from generacion_test_cases_jira.models import SourceDocument
from generacion_test_cases_jira.rules import INSUFFICIENT_INFORMATION


def test_explicit_block_generates_jira_fields():
    document = SourceDocument(
        title="Caso",
        url="https://confluence.example/test",
        text="""
[TEST CASE]
Action: Revisar el nuevo check
Data: Pantalla de reserva de capitalizacion
Expected Result: El sistema muestra el aviso documentado
[/TEST CASE]
""",
    )

    result = generate_test_cases(document)

    assert len(result.steps) == 2
    assert result.steps[0].action == "Verificar la versión instalada."
    assert result.steps[1].action == "Revisar el nuevo check"
    assert result.steps[1].data == "Pantalla de reserva de capitalizacion"
    assert result.steps[1].expected_result == "El sistema muestra el aviso documentado"


def test_generic_text_does_not_generate_steps():
    document = SourceDocument(
        title="Caso",
        url=None,
        text="Revisar el campo INCN en la pantalla de reserva de capitalizacion",
    )

    result = generate_test_cases(document, include_recommendations=False)

    assert result.steps == []
    assert result.warnings == [INSUFFICIENT_INFORMATION]


def test_recommendations_are_not_generated_automatically():
    document = SourceDocument(
        title="Caso",
        url=None,
        text='Se muestra la casilla "Entidad INCN < 1 millon de EUR".',
    )

    result = generate_test_cases(document)

    assert not any(step.is_recommendation for step in result.steps)


def test_functional_requirement_generates_executable_step():
    document = SourceDocument(
        title="Caso",
        url=None,
        text="""
Se permite marcar el nuevo check para entidades con caracter 066.
Pantalla Reserva de Capitalizacion.
Casilla INCN < 1 millon de EUR.
""",
    )

    result = generate_test_cases(document, include_recommendations=False)

    assert len(result.steps) == 2
    assert result.steps[0].action == "Verificar la versión instalada."
    assert result.steps[1].action == "Validar que se permite marcar check documentado."
    assert result.steps[1].expected_result == (
        "Se permite marcar el nuevo check para entidades con caracter 066."
    )
    assert "Pantalla Reserva de Capitalizacion" in result.steps[1].data
    assert "Casilla INCN < 1 millon de EUR" in result.steps[1].data


def test_detect_functional_requirements_reports_source_lines():
    text = """
Titulo informativo.
Se permite marcar el nuevo check para entidades con caracter 066.
"""

    requirements = detect_functional_requirements(text)

    assert requirements == [
        (3, "Se permite marcar el nuevo check para entidades con caracter 066.")
    ]


def test_detect_functional_requirements_ignores_document_notes():
    text = """
No debe utilizarse como documentacion funcional real.
Se muestra la casilla "Entidad INCN < 1 millon de EUR" en la pantalla Reserva de Capitalizacion.
"""

    requirements = detect_functional_requirements(text)

    assert requirements == [
        (
            3,
            'Se muestra la casilla "Entidad INCN < 1 millon de EUR" en la pantalla Reserva de Capitalizacion.',
        )
    ]


def test_mark_and_unmark_rule_generates_two_qa_checks():
    document = SourceDocument(
        title="Caso",
        url=None,
        text='El check "Entidad INCN < 1 millon de EUR" sirve para marcar y desmarcar.',
    )

    result = generate_test_cases(document, include_recommendations=False)

    assert len(result.steps) == 3
    assert result.steps[1].action == 'Validar que se permite marcar `Entidad INCN < 1 millon de EUR`.'
    assert result.steps[1].data == "`Entidad INCN < 1 millon de EUR`. Estado marcado."
    assert result.steps[2].action == 'Validar que se permite desmarcar `Entidad INCN < 1 millon de EUR`.'
    assert result.steps[2].data == "`Entidad INCN < 1 millon de EUR`. Estado desmarcado."
    assert result.steps[1].expected_result == (
        'El check "Entidad INCN < 1 millon de EUR" sirve para marcar y desmarcar.'
    )
