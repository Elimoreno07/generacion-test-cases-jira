"""Local review artifacts; no Jira writes and no interpretation of requirements."""

import csv
import json
from pathlib import Path

from .desktop_core import save_project, validate_steps
from .project_pdf import export_project_pdf


def export_review(project: dict, output: Path) -> Path:
    validate_steps(project)
    source = Path(project["source_pdf"]).resolve() if project.get("source_pdf") else None
    targets = [
        output,
        output.with_suffix(".json"),
        output.with_suffix(".md"),
        output.with_suffix(".csv"),
    ]
    if source and source in [p.resolve() for p in targets]:
        raise ValueError("No se puede sobrescribir el PDF funcional con una salida del test case.")
    export_project_pdf(project, output)
    save_project(project, output.with_suffix(".json"))
    saved = json.loads(output.with_suffix(".json").read_text(encoding="utf-8"))
    lines = [
        f"# {project['title']}",
        "",
        "PENDIENTE REVISIÓN QA",
        "",
        f"Versión: {project['version']}",
        "",
    ]
    with output.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Action", "Data", "Expected Result"])
        for n, step in enumerate(saved["steps"], 1):
            writer.writerow([step["action"], step["data"], step["expected_result"]])
            lines += [f"## Paso {n}: {step['action']}", "", "### Data", "", step["data"], ""]
            for field in ("data", "expected_result"):
                if field == "expected_result":
                    lines += ["### Expected Result", "", step["expected_result"], ""]
                for image in step.get("images", []):
                    if image.get("target", "expected_result") == field:
                        lines += [f"![{field}]({image['file']})", ""]
            if step.get("source_reference"):
                lines += ["Origen: " + step["source_reference"], ""]
    lines += ["Revisión QA: Pendiente", ""]
    output.with_suffix(".md").write_text("\n".join(lines), encoding="utf-8")
    return output
