from __future__ import annotations

import re

from .models import GenerationResult, SourceDocument, TestCaseStep
from .rules import (
    ACTION_STARTERS,
    DATA_KEYWORDS,
    EXPECTED_RESULT_KEYWORDS,
    FUNCTIONAL_BEHAVIOR_KEYWORDS,
    INSUFFICIENT_INFORMATION,
    MISSING_DATA,
    MISSING_EXPECTED_RESULT,
    VERSION_ACTION,
    VERSION_DATA,
    VERSION_EXPECTED_RESULT,
)
from .text_utils import (
    EXPLICIT_BLOCK_PATTERN,
    contains_any,
    extract_label_value,
    meaningful_lines,
    normalize_line,
)


def generate_test_cases(document: SourceDocument, include_recommendations: bool = True) -> GenerationResult:
    warnings: list[str] = []
    explicit_steps = _extract_explicit_steps(document)
    if explicit_steps:
        return GenerationResult(
            title=document.title,
            steps=_with_version_step(document, explicit_steps),
            warnings=warnings,
        )

    lines = meaningful_lines(document.text)
    requirements = [
        (line_number, line)
        for line_number, line in lines
        if _is_functional_requirement(line)
    ]
    steps = _build_qa_steps(document, requirements, lines)

    if not steps:
        return GenerationResult(title=document.title, steps=[], warnings=[INSUFFICIENT_INFORMATION])

    if include_recommendations:
        steps.extend(_recommendations(document, lines))

    return GenerationResult(title=document.title, steps=_with_version_step(document, steps), warnings=_unique(warnings))


def _extract_explicit_steps(document: SourceDocument) -> list[TestCaseStep]:
    steps: list[TestCaseStep] = []
    for index, match in enumerate(EXPLICIT_BLOCK_PATTERN.finditer(document.text), start=1):
        body = match.group("body")
        action = extract_label_value(body, "Action")
        data = extract_label_value(body, "Data") or MISSING_DATA
        expected_result = extract_label_value(body, "Expected Result")
        if not action:
            continue
        if not expected_result:
            continue
        if expected_result.casefold() == MISSING_EXPECTED_RESULT.casefold():
            continue
        steps.append(
            TestCaseStep(
                action=action,
                data=data,
                expected_result=expected_result,
                source_reference=_source_reference(document, index),
            )
        )
    return steps


def _with_version_step(document: SourceDocument, steps: list[TestCaseStep]) -> list[TestCaseStep]:
    if not steps:
        return []
    return [
        TestCaseStep(
            action=VERSION_ACTION,
            data=VERSION_DATA,
            expected_result=VERSION_EXPECTED_RESULT,
            source_reference=_source_reference(document, 1),
        ),
        *steps,
    ]


def _is_functional_requirement(line: str) -> bool:
    if MISSING_EXPECTED_RESULT.casefold() in line.casefold():
        return False
    return contains_any(line, FUNCTIONAL_BEHAVIOR_KEYWORDS) and contains_any(line, DATA_KEYWORDS)


def detect_functional_requirements(text: str) -> list[tuple[int, str]]:
    return [
        (line_number, line)
        for line_number, line in meaningful_lines(text)
        if _is_functional_requirement(line)
    ]


def _build_qa_steps(
    document: SourceDocument,
    requirements: list[tuple[int, str]],
    lines: list[tuple[int, str]],
) -> list[TestCaseStep]:
    steps: list[TestCaseStep] = []
    seen: set[tuple[str, str, str]] = set()

    for line_number, requirement in requirements:
        for action, data, expected_result in _qa_checks_for_requirement(
            line_number,
            requirement,
            lines,
        ):
            key = (normalize_line(action), normalize_line(data), normalize_line(expected_result))
            if key in seen:
                continue
            seen.add(key)
            steps.append(
                TestCaseStep(
                    action=action,
                    data=data,
                    expected_result=expected_result,
                    source_reference=_source_reference(document, line_number),
                )
            )
    return steps


def _qa_checks_for_requirement(
    line_number: int,
    requirement: str,
    lines: list[tuple[int, str]],
) -> list[tuple[str, str, str]]:
    lowered = requirement.casefold()
    data = _data_for_line(line_number, requirement, lines)

    if "marcar y desmarcar" in lowered:
        target = _extract_quoted(requirement) or "check documentado"
        return [
            (
                f"Validar que se permite marcar {target}.",
                _state_data(target, "Estado marcado.", data),
                requirement,
            ),
            (
                f"Validar que se permite desmarcar {target}.",
                _state_data(target, "Estado desmarcado.", data),
                requirement,
            ),
        ]

    if "desmarcar" in lowered and ("se permite" in lowered or "permite" in lowered):
        target = _extract_quoted(requirement) or "check documentado"
        return [(f"Validar que se permite desmarcar {target}.", _state_data(target, "Estado desmarcado.", data), requirement)]

    if "marcar" in lowered and ("se permite" in lowered or "permite" in lowered):
        target = _extract_quoted(requirement) or "check documentado"
        return [(f"Validar que se permite marcar {target}.", _state_data(target, "Estado marcado.", data), requirement)]

    if "marcado por defecto" in lowered:
        target = _extract_quoted(requirement) or "check documentado"
        return [(f"Validar que {target} se presenta marcado por defecto.", f"{target}. Estado marcado por defecto.", requirement)]

    if "desmarcado por defecto" in lowered:
        target = _extract_quoted(requirement) or "check documentado"
        return [(f"Validar que {target} se presenta desmarcado por defecto.", f"{target}. Estado desmarcado por defecto.", requirement)]

    if _is_visibility_requirement(lowered):
        target = _extract_quoted(requirement) or _extract_after_keywords(requirement)
        return [(f"Validar que se muestra {target}.", data, requirement)]

    if _is_calculation_requirement(lowered):
        return [("Validar el cálculo aplicado según la regla documentada.", _calculation_data(requirement, data), requirement)]

    if "comprobacion" in lowered or "comprobación" in lowered or "mensaje" in lowered:
        return [("Validar la comprobación o mensaje mostrado.", data, requirement)]

    return [(f"Validar {requirement}", data, requirement)]


def _is_visibility_requirement(lowered: str) -> bool:
    return any(
        keyword in lowered
        for keyword in (
            "se muestra",
            "muestra",
            "incorporar",
            "se incorpora",
            "se añade",
            "se anade",
        )
    )


def _is_calculation_requirement(lowered: str) -> bool:
    return any(
        keyword in lowered
        for keyword in (
            "calculo",
            "cálculo",
            "calcula",
            "aplica el limite",
            "aplicando el limite",
            "límite",
            "limite",
            "porcentaje",
        )
    )


def _calculation_data(requirement: str, fallback: str) -> str:
    quoted = _extract_quoted(requirement)
    parts = []
    if quoted:
        parts.append(quoted)
    if contains_any(requirement, ("calculo", "cálculo")):
        parts.append("Cálculo documentado.")
    if contains_any(requirement, ("porcentaje",)):
        parts.append("Porcentaje documentado.")
    if contains_any(requirement, ("base imponible", "bi previa")):
        parts.append("Base imponible / BI previa documentada.")
    return " ".join(parts) if parts else fallback


def _state_data(target: str, state: str, fallback: str) -> str:
    base = f"{target}. {state}"
    if target != "check documentado" or fallback == MISSING_DATA:
        return base
    return f"{base} {fallback}"


def _extract_quoted(text: str) -> str | None:
    match = re.search(r'"([^"]+)"|“([^”]+)”|`([^`]+)`', text)
    if not match:
        return None
    value = next(group for group in match.groups() if group)
    return f'`{value}`'


def _extract_after_keywords(text: str) -> str:
    for keyword in ("check", "casilla", "opcion", "opción"):
        index = text.casefold().find(keyword)
        if index >= 0:
            return text[index:].strip().rstrip(".")
    return "la funcionalidad documentada"


def _expected_candidates(lines: list[tuple[int, str]]) -> list[tuple[int, str]]:
    candidates: list[tuple[int, str]] = []
    for line_number, line in lines:
        if contains_any(line, EXPECTED_RESULT_KEYWORDS) and not _looks_like_action(line):
            candidates.append((line_number, line))
    return candidates


def _nearest_expected(
    action_line_number: int,
    candidates: list[tuple[int, str]],
    max_distance: int = 8,
) -> tuple[int, str] | None:
    nearby = [
        candidate
        for candidate in candidates
        if 0 <= candidate[0] - action_line_number <= max_distance
    ]
    if nearby:
        return nearby[0]
    return None


def _looks_like_action(line: str) -> bool:
    lowered = line.casefold()
    return lowered.startswith(ACTION_STARTERS)


def _data_for_line(
    action_line_number: int,
    action_line: str,
    lines: list[tuple[int, str]],
    max_distance: int = 4,
) -> str:
    candidates: list[str] = []
    for line_number, line in lines:
        if abs(line_number - action_line_number) > max_distance:
            continue
        if contains_any(line, DATA_KEYWORDS) and line != action_line:
            candidates.append(line)

    if candidates:
        return " | ".join(_unique(candidates[:3]))
    if contains_any(action_line, DATA_KEYWORDS):
        return f"Informacion documentada en la accion: {action_line}"
    return MISSING_DATA


def _recommendations(
    document: SourceDocument,
    lines: list[tuple[int, str]],
) -> list[TestCaseStep]:
    return []


def _source_reference(document: SourceDocument, line_number: int) -> str:
    if document.url:
        return f"{document.url} | linea {line_number}"
    return f"{document.title} | linea {line_number}"


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        normalized = normalize_line(item)
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(item)
    return result
