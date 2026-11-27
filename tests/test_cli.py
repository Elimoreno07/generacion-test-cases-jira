from generacion_test_cases_jira import cli


def test_generate_overwrites_existing_outputs_by_default(tmp_path, monkeypatch, capsys):
    source = tmp_path / "funcional.md"
    output_dir = tmp_path / "output"
    source.write_text(
        'Se muestra la casilla "Entidad INCN < 1 millon de EUR" en la pantalla Reserva de Capitalizacion.',
        encoding="utf-8",
    )

    args = [
        "generar-test-cases-jira",
        "generate",
        "--file",
        str(source),
        "--title",
        "Caso prueba",
        "--output-dir",
        str(output_dir),
    ]

    monkeypatch.setattr("sys.argv", args)
    assert cli.main() == 0

    markdown_path = output_dir / "caso-prueba.md"
    csv_path = output_dir / "caso-prueba.csv"
    original_markdown = markdown_path.read_text(encoding="utf-8")
    markdown_path.write_text("contenido anterior", encoding="utf-8")

    monkeypatch.setattr("sys.argv", args)
    assert cli.main() == 0

    captured = capsys.readouterr()
    assert "Archivos existentes sobrescritos: Si" in captured.out
    assert markdown_path.read_text(encoding="utf-8") == original_markdown
    assert csv_path.exists()
