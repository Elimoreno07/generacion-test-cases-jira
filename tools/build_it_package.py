"""Create a source-only IT handoff using a strict allowlist, never workspace data."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

BASE = Path(__file__).resolve().parents[1]
OUTPUT = BASE / "entrega-informatica" / "TestCasesQA_RevisionInformatica.zip"
PREFIX = "TestCasesQA_RevisionInformatica/"


def allowed_files():
    files = [
        BASE / name
        for name in [
            "Abrir Test Cases QA.pyw",
            "README.md",
            "LICENSE.md",
            "pyproject.toml",
            ".gitignore",
        ]
    ]
    files += list((BASE / "src/generacion_test_cases_jira").glob("*.py"))
    files = [p for p in files if p.name != "local_engine.py"]
    files += [p for p in (BASE / "tests").glob("test_*.py") if p.name != "test_local_engine.py"]
    files += [
        BASE / "tests/smoke_it_delivery.py",
        BASE / "tools/build_it_package.py",
        BASE / "integraciones/empresa_adapter.py.example",
        BASE / "docs/ENTREGA_INFORMATICA.md",
        BASE / "docs/PATRON_QA.md",
        BASE / "docs/VERIFICACION_ENTREGA.md",
        BASE / ".github/workflows/python.yml",
    ]
    if not all(p.is_file() for p in files):
        raise RuntimeError("Falta un archivo de la entrega; no se prepara un paquete incompleto.")
    return sorted(set(files), key=str)


def main():
    files = allowed_files()
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "Revision por Informatica; motor corporativo pendiente",
        "contains_real_functionals_or_sessions": False,
        "files": [],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            name = path.relative_to(BASE).as_posix()
            if not path.resolve().is_relative_to(BASE.resolve()):
                raise ValueError("No se admite un enlace fuera del proyecto.")
            raw = path.read_bytes()
            archive.writestr(PREFIX + name, raw)
            manifest["files"].append(
                {"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            )
        archive.writestr(
            PREFIX + "MANIFIESTO_ENTREGA.json", json.dumps(manifest, ensure_ascii=False, indent=2)
        )
    with zipfile.ZipFile(OUTPUT) as archive:
        assert archive.testzip() is None
        names = archive.namelist()
        assert len(names) == len(files) + 1
        assert not any(
            part in name
            for name in names
            for part in ["/.local/", "/data/", "/config/", "/__pycache__/", "local_engine.py"]
        )
        assert not any(name.lower().endswith((".pdf", ".png", ".jpg", ".csv")) for name in names)
        for record in manifest["files"]:
            assert (
                hashlib.sha256(archive.read(PREFIX + record["path"])).hexdigest()
                == record["sha256"]
            )
    print(f"Entrega preparada y verificada: {len(files)} archivos de programa y documentación.")
    print(OUTPUT)


if __name__ == "__main__":
    main()
