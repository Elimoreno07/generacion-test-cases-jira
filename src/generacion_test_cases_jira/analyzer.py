from __future__ import annotations

from .generator import detect_functional_requirements
from .models import SourceAnalysis, SourceDocument
from .rules import INSUFFICIENT_INFORMATION
from .text_utils import meaningful_lines


def analyze_document(document: SourceDocument, first_lines_limit: int = 12) -> SourceAnalysis:
    raw_lines = document.text.splitlines()
    useful_lines = meaningful_lines(document.text)
    requirements = detect_functional_requirements(document.text)
    blocking_reason = _blocking_reason(document, useful_lines, requirements)

    return SourceAnalysis(
        document=document,
        line_count=len(raw_lines),
        first_lines=list(enumerate(raw_lines[:first_lines_limit], start=1)),
        useful_lines=useful_lines[:first_lines_limit],
        functional_requirements=requirements,
        can_generate=blocking_reason is None,
        blocking_reason=blocking_reason,
    )


def _blocking_reason(
    document: SourceDocument,
    useful_lines: list[tuple[int, str]],
    requirements: list[tuple[int, str]],
) -> str | None:
    if not document.found:
        return document.error or "La pagina o archivo no se ha podido recuperar."
    if not document.text.strip():
        return "No se ha recuperado contenido de la fuente."
    if _contains_only_title(document, useful_lines):
        return "Solo se ha recuperado el titulo. Es necesario el contenido funcional."
    if not requirements:
        return INSUFFICIENT_INFORMATION
    return None


def _contains_only_title(document: SourceDocument, useful_lines: list[tuple[int, str]]) -> bool:
    if len(useful_lines) != 1:
        return False
    only_line = useful_lines[0][1].lstrip("# ").strip().casefold()
    return bool(document.title) and only_line == document.title.strip().casefold()
