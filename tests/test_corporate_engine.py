import copy
import hashlib
import json
from pathlib import Path
import sys
import types
import zipfile

import pytest

from generacion_test_cases_jira.corporate_engine import (
    accept_response,
    build_request,
    export_request,
    generate,
    import_response,
)
from generacion_test_cases_jira.demo_project import create_demo
from generacion_test_cases_jira.desktop_core import fingerprint, prepare_upload, load_project
from generacion_test_cases_jira.review_exports import export_review
from generacion_test_cases_jira.jira_publish import contents


def fixture(tmp_path):
    project = create_demo(tmp_path / "demo")
    pdf = Path(project["source_pdf"])
    response = json.loads((pdf.parent / "respuesta_ejemplo.json").read_text(encoding="utf-8"))
    return project, pdf, response


def test_missing_provider_never_starts_a_model_or_sends_a_document(tmp_path, monkeypatch):
    monkeypatch.delenv("TESTCASES_QA_PROVIDER", raising=False)
    monkeypatch.setattr(
        "subprocess.Popen", lambda *a, **kw: pytest.fail("No se debe arrancar ningún servicio")
    )
    with pytest.raises(ValueError, match="pendiente de configuración"):
        generate(tmp_path / "unread.pdf", "Caso", "1", tmp_path / "images")


def test_request_contains_all_pages_and_no_credentials(tmp_path):
    project, pdf, _ = fixture(tmp_path)
    request = build_request(pdf, project["title"], project["version"])
    assert len(request["pages"]) == 2
    assert all(p["image_png_base64"] and p["text"] for p in request["pages"])
    assert request["source_sha256"] == hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert not {"api_key", "password", "cookies", "source_path"} & request.keys()
    output = export_request(pdf, project["title"], project["version"], tmp_path / "request.zip")
    with zipfile.ZipFile(output) as archive:
        assert set(archive.namelist()) == {
            "solicitud.json",
            "funcional.pdf",
            "paginas/pagina-001.png",
            "paginas/pagina-002.png",
        }
        assert archive.read("funcional.pdf") == pdf.read_bytes()


@pytest.mark.parametrize("change", ["pdf", "title", "version", "request_id", "protocol"])
def test_response_must_belong_to_the_selected_document(tmp_path, change):
    project, pdf, response = fixture(tmp_path)
    title, version = project["title"], project["version"]
    if change == "pdf":
        pdf.write_bytes(pdf.read_bytes() + b"\n%changed")
    elif change == "title":
        title += " otro"
    elif change == "version":
        version = "OTRA"
    elif change == "protocol":
        response["protocol_version"] = True
    else:
        response["request_id"] = "wrong"
    with pytest.raises(ValueError, match="no corresponde"):
        accept_response(pdf, title, version, response, tmp_path / "cache")


@pytest.mark.parametrize(
    "change", ["quote", "placeholder", "page", "box", "path", "missing", "empty"]
)
def test_invalid_drafts_fail_before_acceptance(tmp_path, change):
    project, pdf, response = fixture(tmp_path)
    step = response["draft"]["steps"][0]
    if change == "quote":
        step["sources"][0]["quote"] = "Esta regla no existe."
    elif change == "placeholder":
        step["expected_result"] = "PENDIENTE VALIDAR"
    elif change == "page":
        step["sources"][0]["page"] = 0
    elif change == "box":
        step["images"][0]["box"] = [0, 0, 5, 1]
    elif change == "path":
        step["images"][0] = {"file": "../../private.png"}
    elif change == "empty":
        response["draft"]["steps"] = []
    else:
        del step["data"]
    with pytest.raises(ValueError):
        accept_response(pdf, project["title"], project["version"], response, tmp_path / "cache")


def test_provider_extension_and_offline_import_produce_version_step(tmp_path, monkeypatch):
    project, pdf, response = fixture(tmp_path)
    module = types.ModuleType("company_test_provider")
    received = []

    def analyze(request):
        received.append(request)
        return copy.deepcopy(response)

    module.analyze = analyze
    monkeypatch.setitem(sys.modules, "company_test_provider", module)
    monkeypatch.setenv("TESTCASES_QA_PROVIDER", "company_test_provider:analyze")
    result = generate(pdf, project["title"], project["version"], tmp_path / "provider")
    assert len(result["steps"]) == 3 and result["steps"][0]["action"] == "Versión DEMO"
    assert len(received) == 1 and len(received[0]["pages"]) == 2
    imported = import_response(
        pdf,
        project["title"],
        project["version"],
        pdf.parent / "respuesta_ejemplo.json",
        tmp_path / "imported",
    )
    assert imported["steps"][1]["expected_result"] == result["steps"][1]["expected_result"]
    assert Path(imported["steps"][1]["images"][0]["file"]).is_file()


def test_provider_errors_do_not_reveal_credentials(tmp_path, monkeypatch):
    project, pdf, _ = fixture(tmp_path)
    module = types.ModuleType("failing_test_provider")

    def analyze(request):
        raise RuntimeError("password=private-example-secret")

    module.analyze = analyze
    monkeypatch.setitem(sys.modules, "failing_test_provider", module)
    monkeypatch.setenv("TESTCASES_QA_PROVIDER", "failing_test_provider:analyze")
    with pytest.raises(ValueError) as error:
        generate(pdf, project["title"], project["version"], tmp_path / "cache")
    assert "private-example-secret" not in str(error.value)


def test_demo_cannot_be_published(tmp_path):
    project, _, _ = fixture(tmp_path)
    with pytest.raises(ValueError, match="demostración ficticia"):
        prepare_upload(project, tmp_path / "bundle")


def test_functional_pdf_changes_invalidate_approval_and_export(tmp_path):
    project, pdf, _ = fixture(tmp_path)
    previous = fingerprint(project)
    pdf.write_bytes(pdf.read_bytes() + b"\n%changed")
    assert fingerprint(project) != previous
    with pytest.raises(ValueError, match="funcional ha cambiado"):
        export_review(project, tmp_path / "case.pdf")


def test_images_in_data_stay_in_data_in_pdf_exports_and_jira(tmp_path):
    import pymupdf
    from PIL import Image

    project, pdf, _ = fixture(tmp_path)
    image = tmp_path / "evidence.png"
    Image.new("RGB", (400, 200), "#137E6E").save(image)
    project["steps"][0]["images"] = [{"file": str(image), "target": "data"}]
    output = export_review(project, tmp_path / "review/case.pdf")
    assert all(output.with_suffix(suffix).is_file() for suffix in [".pdf", ".md", ".csv", ".json"])
    with pymupdf.open(output) as document:
        text = "\n".join(p.get_text() for p in document)
        assert "PENDIENTE REVISIÓN QA" in text and "Revisión QA: Pendiente" in text
        assert "Evidencia aportada por QA" in text
        rects = [r for im in document[0].get_images() for r in document[0].get_image_rects(im[0])]
        assert rects and all(160 < r.x0 < 410 and r.x1 < 410 for r in rects)
    action, data, expected = contents(project["steps"][0], 0, 3, {"attachment_prefix": "test-"})
    assert "!test-" + str(image) + "|width=700!" in data
    assert "evidence.png" not in expected
    restored = load_project(output.with_suffix(".json"))
    assert restored["steps"][0]["images"][0]["target"] == "data"
    assert restored["pdf_path"] == "" and restored["approved_hash"] == ""


def test_existing_input_pdf_is_never_replaced_by_review_export(tmp_path):
    project, pdf, _ = fixture(tmp_path)
    before = pdf.read_bytes()
    with pytest.raises(ValueError, match="PDF funcional"):
        export_review(project, pdf)
    assert pdf.read_bytes() == before
