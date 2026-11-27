from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceDocument:
    title: str
    url: str | None
    text: str
    origin: str | None = None
    found: bool = True
    size_bytes: int = 0
    error: str | None = None


@dataclass(frozen=True)
class TestCaseStep:
    action: str
    data: str
    expected_result: str
    source_reference: str
    is_recommendation: bool = False


@dataclass(frozen=True)
class GenerationResult:
    title: str
    steps: list[TestCaseStep]
    warnings: list[str]


@dataclass(frozen=True)
class SourceAnalysis:
    document: SourceDocument
    line_count: int
    first_lines: list[tuple[int, str]]
    useful_lines: list[tuple[int, str]]
    functional_requirements: list[tuple[int, str]]
    can_generate: bool
    blocking_reason: str | None
