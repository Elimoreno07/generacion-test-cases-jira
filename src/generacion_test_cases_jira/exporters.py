from __future__ import annotations

import csv
from pathlib import Path

from .models import GenerationResult, TestCaseStep
from .rules import QA_REVIEW, QA_STATUS

JIRA_COLUMNS = [
    "Summary",
    "QA Status",
    "Action",
    "Data",
    "Expected Result",
    "Source",
    "Type",
    "QA Review",
]


def export_csv(result: GenerationResult, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=JIRA_COLUMNS, delimiter=";")
        writer.writeheader()
        for index, step in enumerate(result.steps, start=1):
            writer.writerow(
                {
                    "Summary": f"{result.title} - paso {index}",
                    "QA Status": QA_STATUS,
                    "Action": step.action,
                    "Data": step.data,
                    "Expected Result": step.expected_result,
                    "Source": step.source_reference,
                    "Type": "Recommendation" if step.is_recommendation else "Test Step",
                    "QA Review": QA_REVIEW,
                }
            )


def export_markdown(result: GenerationResult, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {result.title}", "", f"**{QA_STATUS}**", "", f"**{QA_REVIEW}**", ""]
    if result.warnings:
        lines.extend(["## Avisos", ""])
        lines.extend(f"- {warning}" for warning in result.warnings)
        lines.append("")
    test_steps = [step for step in result.steps if not step.is_recommendation]
    recommendations = [step for step in result.steps if step.is_recommendation]

    lines.extend(["## Test cases", ""])
    _append_steps_table(lines, test_steps)

    if recommendations:
        lines.extend(["", "## Recomendaciones pendientes de validar por QA", ""])
        _append_steps_table(lines, recommendations)

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _append_steps_table(lines: list[str], steps: list[TestCaseStep]) -> None:
    lines.append("| # | QA Status | Action | Data | Expected Result | Source | QA Review |")
    lines.append("|---|---|---|---|---|---|---|")
    for index, step in enumerate(steps, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    QA_STATUS,
                    _escape_md(step.action),
                    _escape_md(step.data),
                    _escape_md(step.expected_result),
                    _escape_md(step.source_reference),
                    QA_REVIEW,
                ]
            )
            + " |"
        )


def _escape_md(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", "<br>")
