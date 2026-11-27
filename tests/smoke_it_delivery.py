"""Local GUI/PDF check using fictional data only; no model, Jira or Sage access."""

import ctypes
from pathlib import Path
import sys
import time

if sys.platform == "win32":
    ctypes.windll.user32.SetProcessDPIAware()
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
from generacion_test_cases_jira import desktop
from generacion_test_cases_jira.desktop_core import fingerprint, prepare_upload, save_project
from PIL import Image, ImageDraw, ImageGrab
import pymupdf

OUTPUT = BASE / ".local/revision-informatica"
OUTPUT.mkdir(parents=True, exist_ok=True)
errors = []
desktop.messagebox.showerror = lambda title, text: errors.append(title + ": " + str(text))
app = desktop.App()
app.geometry("1380x880+30+30")
app.open_demo()
deadline = time.monotonic() + 45
stage = 0


def capture(name):
    app.update_idletasks()
    app.lift()
    app.attributes("-topmost", True)
    app.update()
    x, y = app.winfo_rootx(), app.winfo_rooty()
    ImageGrab.grab(
        bbox=(x, y, x + app.winfo_width(), y + app.winfo_height()), all_screens=True
    ).save(OUTPUT / name)
    app.attributes("-topmost", False)


def check():
    global stage
    try:
        if errors:
            raise AssertionError(errors)
        if time.monotonic() > deadline:
            raise TimeoutError("No terminó la prueba de interfaz")
        if app.busy:
            app.after(150, check)
            return
        if stage == 0:
            assert app.project.get("demo") and len(app.project["steps"]) == 3
            labels = []

            def walk(widget):
                for child in widget.winfo_children():
                    try:
                        labels.append(str(child.cget("text")))
                    except Exception:
                        pass
                    walk(child)

            walk(app)
            assert not any(
                "Ollama" in text or "Clave de API" in text or "Preparar análisis local" in text
                for text in labels
            )
            app.tree.selection_set("1")
            app.select_step()
            evidence = OUTPUT / "captura_ficticia.png"
            im = Image.new("RGB", (700, 220), "#F0F5F2")
            draw = ImageDraw.Draw(im)
            draw.text((25, 30), "EVIDENCIA FICTICIA - SOLO PRUEBA DE INTERFAZ", fill="#164B3C")
            draw.text((25, 65), "No representa una ejecucion en Sage.", fill="black")
            im.save(evidence)
            original = desktop.filedialog.askopenfilename
            desktop.filedialog.askopenfilename = lambda **kwargs: str(evidence)
            app.attach_screenshot()
            desktop.filedialog.askopenfilename = original
            app.update()
            assert app.data_image_list.size() == 1 and app.image_list.size() == 1
            app.status_var.set("DEMOSTRACIÓN FICTICIA · imágenes separadas · publicación bloqueada")
            capture("interfaz-pasos.png")
            app.geometry("1040x720+30+30")
            app.update()
            capture("interfaz-compacta.png")
            bottom = app.review_tab.winfo_rooty() + app.review_tab.winfo_height()
            for widget in [app.data_image_preview, app.image_preview]:
                assert widget.winfo_ismapped() and widget.winfo_height() > 30
                assert widget.winfo_rooty() + widget.winfo_height() <= bottom
            app.geometry("1380x880+30+30")
            app.tabs.select(app.document_tab)
            capture("interfaz-documento.png")
            app.tabs.select(app.jira_tab)
            capture("interfaz-pdf-jira.png")
            original = desktop.filedialog.asksaveasfilename
            desktop.filedialog.asksaveasfilename = lambda **kwargs: str(
                OUTPUT / "DEMO_test_case.pdf"
            )
            app.export_pdf()
            desktop.filedialog.asksaveasfilename = original
            stage = 1
            app.after(150, check)
            return
        assert app.project.get("pdf_path")
        app.approved.set(True)
        app.approve()
        assert app.project["approved_hash"] == fingerprint(app.project)
        assert str(app.publish_button.cget("state")) == "disabled"
        try:
            prepare_upload(app.project, OUTPUT / "never_published")
        except ValueError as error:
            assert "demostración ficticia" in str(error)
        else:
            raise AssertionError("Se ha permitido publicar la demostración")
        app.data_text.insert("end", "\nCambio ficticio posterior a la aprobación.")
        app.update()
        assert not app.approved.get()
        assert str(app.publish_button.cget("state")) == "disabled"
        for suffix in ["pdf", "md", "csv", "json"]:
            assert (OUTPUT / f"DEMO_test_case.{suffix}").is_file()
        with pymupdf.open(OUTPUT / "DEMO_test_case.pdf") as doc:
            assert len(doc) >= 3
            for n, page in enumerate(doc):
                pix = page.get_pixmap(matrix=pymupdf.Matrix(1, 1))
                pix.save(OUTPUT / f"pdf-pagina-{n + 1}.png")
                assert len(set(pix.samples[::500])) > 2
            assert "PENDIENTE REVISIÓN QA" in doc[0].get_text()
        save_project(app.project, OUTPUT / "proyecto_ficticio.json")
        print(
            "GUI verificada: borrador ficticio, imágenes Data/Expected, exportaciones, aprobación invalidable y bloqueo de publicación.",
            flush=True,
        )
        print("Capturas y PDF ficticios: " + str(OUTPUT), flush=True)
        app.destroy()
    except Exception as error:
        errors.append(str(error))
        app.destroy()


app.after(150, check)
app.mainloop()
if errors:
    raise SystemExit("\n".join(errors))
