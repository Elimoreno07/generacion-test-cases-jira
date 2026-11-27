"""Visual QA review and Jira workflow; semantic analysis is an IT-owned adapter."""

from __future__ import annotations

import argparse
import copy
import hashlib
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
import uuid

from .desktop_core import (
    analyze_source,
    fingerprint,
    load_project,
    new_project,
    prepare_upload,
    save_project,
    slug,
)
from .corporate_engine import provider_name

BASE = Path(__file__).resolve().parents[2]
LOCAL = BASE / ".local/desktop"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Test Cases QA - revisión informática")
        width = max(960, min(1380, self.winfo_screenwidth() - 80))
        height = max(640, min(880, self.winfo_screenheight() - 100))
        self.geometry(f"{width}x{height}")
        self.minsize(960, 640)
        self.configure(bg="#F3F5F4")
        self.project = new_project()
        self.analysis = None
        self.current = None
        self.suspend = False
        self.busy = False
        self.events = queue.Queue()
        self.preview_photo = None
        self.preview_photos = {}
        LOCAL.mkdir(parents=True, exist_ok=True)
        self.title_var = tk.StringVar()
        self.version_var = tk.StringVar()
        self.action_var = tk.StringVar()
        self.jira_var = tk.StringVar()
        self.source_var = tk.StringVar(value="Ningún PDF seleccionado")
        self.status_var = tk.StringVar(value="Selecciona el PDF de la tarea para comenzar.")
        self.approved = tk.BooleanVar(value=False)
        self._styles()
        self._layout()
        for var in (self.title_var, self.version_var, self.action_var):
            var.trace_add("write", self.changed)
        self.protocol("WM_DELETE_WINDOW", self.close_app)
        self.after(100, self.poll)

    def _styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), background="#F3F5F4", foreground="#24362F")
        style.configure("TButton", padding=(12, 7), background="#E5EBE7", borderwidth=0)
        style.map("TButton", background=[("active", "#D2E2D8")])
        style.configure("Primary.TButton", background="#17664D", foreground="white")
        style.map("Primary.TButton", background=[("active", "#114B39"), ("disabled", "#D5DDD8")])
        style.configure("TNotebook.Tab", padding=(18, 10))
        style.configure("Treeview", background="white", fieldbackground="white", rowheight=32)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), padding=7)
        style.map(
            "Treeview", background=[("selected", "#DCEFE4")], foreground=[("selected", "#114B39")]
        )
        style.configure("Heading.TLabel", font=("Segoe UI", 12, "bold"))

    def _layout(self):
        head = tk.Frame(self, bg="#17664D", height=70)
        head.pack(fill="x")
        tk.Label(
            head, text="Test Cases QA", bg="#17664D", fg="white", font=("Segoe UI", 21, "bold")
        ).pack(side="left", padx=24, pady=16)
        tk.Label(
            head,
            text="PENDIENTE REVISIÓN QA",
            bg="#17664D",
            fg="white",
            font=("Segoe UI", 10, "bold"),
        ).pack(side="right", padx=24)
        bar = ttk.Frame(self, padding=(18, 12))
        bar.pack(fill="x")
        for text, command in [
            ("Cargar PDF", self.load_pdf),
            ("Abrir proyecto", self.open_project),
            ("Guardar proyecto", self.save),
            ("Demostración ficticia", self.open_demo),
        ]:
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=(0, 8))
        integration = ttk.Menubutton(bar, text="Informática")
        integration.pack(side="left")
        menu = tk.Menu(integration, tearoff=False)
        menu.add_command(label="Exportar solicitud de análisis", command=self.export_analysis)
        menu.add_command(label="Importar borrador de análisis", command=self.import_draft)
        integration.configure(menu=menu)
        meta = ttk.Frame(self, padding=(22, 0, 22, 10))
        meta.pack(fill="x")
        ttk.Label(meta, text="Título").grid(row=0, column=0, sticky="w")
        ttk.Entry(meta, textvariable=self.title_var).grid(
            row=0, column=1, sticky="ew", padx=(10, 24)
        )
        ttk.Label(meta, text="Versión").grid(row=0, column=2)
        ttk.Entry(meta, textvariable=self.version_var, width=19).grid(row=0, column=3, padx=(10, 0))
        ttk.Label(meta, textvariable=self.source_var, wraplength=1150).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(9, 0)
        )
        meta.columnconfigure(1, weight=1)
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=18)
        self.document_tab = ttk.Frame(self.tabs, padding=14)
        self.review_tab = ttk.Frame(self.tabs, padding=10)
        self.jira_tab = ttk.Frame(self.tabs, padding=20)
        self.tabs.add(self.document_tab, text="1. Documento")
        self.tabs.add(self.review_tab, text="2. Pasos y evidencias")
        self.tabs.add(self.jira_tab, text="3. PDF y Jira")
        dbar = ttk.Frame(self.document_tab)
        dbar.pack(fill="x")
        ttk.Label(dbar, text="Contenido del funcional", style="Heading.TLabel").pack(side="left")
        ttk.Label(
            dbar, text="Motor: " + (provider_name() or "pendiente de Informática"), wraplength=250
        ).pack(side="left", padx=16)
        ttk.Button(
            dbar, text="Crear borrador de test case", style="Primary.TButton", command=self.generate
        ).pack(side="right")
        ttk.Button(dbar, text="Ver páginas", command=self.view_pages).pack(side="right", padx=8)
        self.source_text = ScrolledText(
            self.document_tab, wrap="word", font=("Segoe UI", 10), relief="flat", padx=12, pady=12
        )
        self.source_text.pack(fill="both", expand=True, pady=(12, 0))
        self.source_text.configure(state="disabled")
        split = ttk.Panedwindow(self.review_tab, orient="horizontal")
        split.pack(fill="both", expand=True)
        left = ttk.Frame(split)
        split.add(left, weight=1)
        self.step_count = ttk.Label(left, text="0 pasos", style="Heading.TLabel")
        self.step_count.pack(anchor="w", pady=(0, 8))
        self.tree = ttk.Treeview(
            left, columns=("number", "title"), show="headings", selectmode="browse", height=5
        )
        self.tree.heading("number", text="#")
        self.tree.heading("title", text="Action")
        self.tree.column("number", width=40, stretch=False)
        self.tree.column("title", width=260)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.select_step)
        row = ttk.Frame(left)
        row.pack(fill="x", pady=8)
        for text, cmd in [
            ("+", self.add_step),
            ("↑", lambda: self.move(-1)),
            ("↓", lambda: self.move(1)),
            ("Eliminar", self.remove_step),
        ]:
            button = ttk.Button(row, text=text, width=6 if len(text) == 1 else 10, command=cmd)
            button.pack(side="left", padx=(0, 4))
            Tooltip(
                button,
                {
                    "+": "Añadir paso",
                    "↑": "Subir paso",
                    "↓": "Bajar paso",
                    "Eliminar": "Eliminar paso",
                }[text],
            )
        editor = ttk.Frame(split, padding=(16, 0, 0, 0))
        split.add(editor, weight=3)
        ttk.Label(editor, text="Action", style="Heading.TLabel").pack(anchor="w")
        ttk.Entry(editor, textvariable=self.action_var).pack(fill="x", pady=(7, 12))
        fields = ttk.Panedwindow(editor, orient="horizontal")
        fields.pack(fill="both", expand=True)
        data_frame, expected_frame = ttk.Frame(fields), ttk.Frame(fields)
        fields.add(data_frame, weight=1)
        fields.add(expected_frame, weight=1)
        ttk.Label(data_frame, text="Data", style="Heading.TLabel").pack(anchor="w")
        self.data_text = ScrolledText(
            data_frame,
            width=30,
            height=5,
            wrap="word",
            font=("Segoe UI", 10),
            relief="flat",
            padx=10,
            pady=10,
        )
        self.data_text.pack(fill="both", expand=True, pady=(7, 0), padx=(0, 8))
        self.data_image_list = tk.Listbox(
            data_frame, height=3, exportselection=False, relief="flat"
        )
        self.data_image_list.pack(fill="x", pady=(8, 0), padx=(0, 8))
        self.data_image_list.bind("<<ListboxSelect>>", lambda event: self.show_image(target="data"))
        self.data_image_list.bind("<Double-1>", lambda event: self.expand_image("data"))
        data_images_bar = ttk.Frame(data_frame)
        data_images_bar.pack(fill="x", pady=5, padx=(0, 8))
        ttk.Button(data_images_bar, text="Adjuntar captura", command=self.attach_screenshot).pack(
            side="left"
        )
        ttk.Button(
            data_images_bar, text="Quitar imagen", command=lambda: self.remove_image("data")
        ).pack(side="right")
        self.data_image_preview = ttk.Label(data_frame, anchor="center")
        self.data_image_preview.pack(fill="x", padx=(0, 8))
        self.data_image_preview.bind("<Double-1>", lambda event: self.expand_image("data"))
        Tooltip(self.data_image_preview, "Doble clic para ampliar")
        ttk.Label(expected_frame, text="Expected Result", style="Heading.TLabel").pack(anchor="w")
        self.result_text = ScrolledText(
            expected_frame,
            width=35,
            height=5,
            wrap="word",
            font=("Segoe UI", 10),
            relief="flat",
            padx=10,
            pady=10,
        )
        self.result_text.pack(fill="both", expand=True, pady=(7, 8))
        for text in (self.data_text, self.result_text):
            text.bind("<<Modified>>", self.text_modified)
        self.image_list = tk.Listbox(expected_frame, height=3, exportselection=False, relief="flat")
        self.image_list.pack(fill="x")
        self.image_list.bind("<<ListboxSelect>>", self.show_image)
        self.image_list.bind("<Double-1>", lambda event: self.expand_image("expected_result"))
        images_bar = ttk.Frame(expected_frame)
        images_bar.pack(fill="x", pady=5)
        ttk.Button(images_bar, text="Recorte del PDF", command=self.add_pdf_image).pack(side="left")
        ttk.Button(images_bar, text="Quitar imagen", command=self.remove_image).pack(side="right")
        self.image_preview = ttk.Label(expected_frame, anchor="center")
        self.image_preview.pack(fill="x")
        self.image_preview.bind("<Double-1>", lambda event: self.expand_image("expected_result"))
        Tooltip(self.image_preview, "Doble clic para ampliar")
        self.ref_label = ttk.Label(editor, text="", wraplength=820, foreground="#52675D")
        self.ref_label.pack(fill="x", pady=(10, 0))
        j = self.jira_tab
        ttk.Label(j, text="PDF para revisión", style="Heading.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w"
        )
        ttk.Button(j, text="Generar PDF", style="Primary.TButton", command=self.export_pdf).grid(
            row=1, column=0, sticky="w", pady=12
        )
        ttk.Button(j, text="Abrir PDF", command=self.open_pdf).grid(
            row=1, column=1, sticky="w", padx=10
        )
        self.approve_check = ttk.Checkbutton(
            j,
            text="He revisado el PDF actual y apruebo su carga en Jira",
            variable=self.approved,
            command=self.approve,
        )
        self.approve_check.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 22))
        ttk.Separator(j).grid(row=3, column=0, columnspan=3, sticky="ew")
        ttk.Label(j, text="Ticket de destino", style="Heading.TLabel").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(20, 10)
        )
        ttk.Entry(j, textvariable=self.jira_var).grid(row=5, column=0, columnspan=3, sticky="ew")
        ttk.Button(j, text="Comprobar acceso", command=lambda: self.browser(False)).grid(
            row=6, column=0, sticky="w", pady=12
        )
        self.publish_button = ttk.Button(
            j,
            text="Cargar pasos e imágenes",
            style="Primary.TButton",
            command=lambda: self.browser(True),
        )
        self.publish_button.grid(row=6, column=1, sticky="w", padx=10)
        self.log = ScrolledText(
            j,
            height=10,
            wrap="word",
            font=("Consolas", 9),
            relief="flat",
            padx=10,
            pady=10,
            state="disabled",
        )
        self.log.grid(row=7, column=0, columnspan=3, sticky="nsew", pady=10)
        j.columnconfigure(2, weight=1)
        j.rowconfigure(7, weight=1)
        footer = ttk.Frame(self, padding=(20, 10))
        footer.pack(side="bottom", fill="x", before=self.tabs)
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=120)
        self.progress.pack(side="right")
        ttk.Label(footer, textvariable=self.status_var, wraplength=1050).pack(side="left")
        self.refresh_approval()

    def text_modified(self, event):
        widget = event.widget
        if widget.edit_modified():
            self.changed()
            widget.edit_modified(False)

    def changed(self, *args):
        if not self.suspend:
            self.approved.set(False)
            self.project["approved_hash"] = ""
            self.refresh_approval()

    def refresh_approval(self):
        if hasattr(self, "publish_button"):
            self.publish_button.configure(
                state="normal"
                if self.approved.get() and not self.busy and not self.project.get("demo")
                else "disabled"
            )

    def commit(self):
        self.project.update(
            title=self.title_var.get().strip(),
            version=self.version_var.get().strip(),
            jira_url=self.jira_var.get().strip(),
        )
        if self.current is not None and self.current < len(self.project["steps"]):
            self.project["steps"][self.current].update(
                action=self.action_var.get().strip(),
                data=self.data_text.get("1.0", "end-1c"),
                expected_result=self.result_text.get("1.0", "end-1c"),
            )

    def refresh_steps(self, selected=0):
        self.suspend = True
        self.current = None
        self.tree.delete(*self.tree.get_children())
        for n, step in enumerate(self.project["steps"]):
            self.tree.insert("", "end", iid=str(n), values=(n + 1, step["action"]))
        self.step_count.configure(text=f"{len(self.project['steps'])} pasos")
        self.suspend = False
        if self.project["steps"]:
            self.tree.selection_set(str(min(selected, len(self.project["steps"]) - 1)))
        else:
            self.action_var.set("")
            for field in (self.data_text, self.result_text):
                field.delete("1.0", "end")
            self.image_list.delete(0, "end")
            self.image_preview.configure(image="")
            self.data_image_list.delete(0, "end")
            self.data_image_preview.configure(image="")

    def select_step(self, event=None):
        if self.busy or self.suspend or not self.tree.selection():
            return
        self.commit()
        self.current = int(self.tree.selection()[0])
        step = self.project["steps"][self.current]
        self.suspend = True
        self.action_var.set(step["action"])
        for field, key in [(self.data_text, "data"), (self.result_text, "expected_result")]:
            field.delete("1.0", "end")
            field.insert("1.0", step[key])
            field.edit_modified(False)
        self.image_list.delete(0, "end")
        self.data_image_list.delete(0, "end")
        for im in step["images"]:
            if im.get("target") == "data":
                self.data_image_list.insert("end", im.get("caption") or Path(im["file"]).name)
            else:
                self.image_list.insert(
                    "end", f"Página {im.get('source_page', '-')} · {Path(im['file']).name}"
                )
        self.image_preview.configure(image="")
        self.data_image_preview.configure(image="")
        self.ref_label.configure(text=step.get("source_reference", "")[:700])
        self.suspend = False
        if self.image_list.size():
            self.image_list.selection_set(0)
            self.show_image()
        if self.data_image_list.size():
            self.data_image_list.selection_set(0)
            self.show_image(target="data")

    def add_step(self):
        self.commit()
        self.project["steps"].append(
            {"action": "", "data": "", "expected_result": "", "images": []}
        )
        self.changed()
        self.refresh_steps(len(self.project["steps"]) - 1)

    def move(self, direction):
        self.commit()
        if self.current is None:
            return
        n, target = self.current, self.current + direction
        if 0 <= target < len(self.project["steps"]):
            self.project["steps"][n], self.project["steps"][target] = (
                self.project["steps"][target],
                self.project["steps"][n],
            )
            self.changed()
            self.refresh_steps(target)

    def remove_step(self):
        if self.current is not None and messagebox.askyesno(
            "Eliminar paso", "¿Quitar este paso del borrador?"
        ):
            n = self.current
            self.project["steps"].pop(n)
            self.changed()
            self.refresh_steps(max(0, n - 1))

    def load_pdf(self):
        path = filedialog.askopenfilename(
            title="PDF de la tarea", filetypes=[("Documento PDF", "*.pdf")]
        )
        if path:
            if self.project["steps"] and not messagebox.askyesno(
                "Abrir otra tarea",
                "Se abrirá un borrador nuevo. Guarda antes el proyecto actual si quieres conservar tus cambios. ¿Continuar?",
            ):
                return

            def loaded(analysis):
                self.analysis = analysis
                self.project = new_project()
                self.project.update(source=path, source_pdf=path, source_text=analysis["text"])
                detected = next(
                    (line.strip() for line in analysis["text"].splitlines() if line.strip()),
                    Path(path).stem,
                )
                self.title_var.set(detected)
                self.version_var.set("")
                self.source_var.set(Path(path).name)
                self.refresh_steps()
                self.set_analysis(analysis)
                self.changed()
                self.tabs.select(self.document_tab)
                self.status_var.set("PDF leído. Indica el título y la versión y crea el borrador.")

            self.work(
                lambda: analyze_source(Path(path)), loaded, "Leyendo todas las páginas del PDF…"
            )

    def set_analysis(self, analysis):
        detail = (
            f"Archivo: {analysis['path']}\nEncontrado: Sí\nTamaño: {analysis['bytes']} bytes\n"
            f"Páginas: {len(analysis['pages'])}\nLíneas: {analysis['lines']}\n\nCONTENIDO COMPLETO LEÍDO\n\n"
        )
        self.source_text.configure(state="normal")
        self.source_text.delete("1.0", "end")
        self.source_text.insert("1.0", detail + analysis["text"])
        self.source_text.configure(state="disabled")

    def open_project(self, path=None):
        path = path or filedialog.askopenfilename(filetypes=[("Proyecto QA", "*.json")])
        if not path:
            return
        try:
            self.project = load_project(Path(path))
            self.suspend = True
            self.title_var.set(self.project["title"])
            self.version_var.set(self.project["version"])
            self.jira_var.set(self.project.get("jira_url", ""))
            self.source_var.set(Path(self.project.get("source_pdf") or path).name)
            pdf = self.project.get("source_pdf")
            if pdf and Path(pdf).is_file():
                self.analysis = analyze_source(Path(pdf))
                self.set_analysis(self.analysis)
            self.suspend = False
            self.approved.set(False)
            self.refresh_steps()
            self.refresh_approval()
            self.tabs.select(self.review_tab)
            self.status_var.set(
                "Proyecto abierto. Revisa los pasos y genera el PDF antes de cargar Jira."
            )
        except Exception as exc:
            messagebox.showerror("No se puede abrir el proyecto", str(exc))

    def save(self):
        self.commit()
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            initialfile=slug(self.project["title"]) + ".json",
            filetypes=[("Proyecto QA", "*.json")],
        )
        if path:
            try:
                save_project(self.project, Path(path))
                self.status_var.set("Proyecto e imágenes guardados.")
            except Exception as exc:
                messagebox.showerror("No se puede guardar", str(exc))

    def view_pages(self):
        pdf = self.project.get("source_pdf")
        if not pdf or not Path(pdf).is_file():
            messagebox.showinfo("Documento", "Carga primero un PDF.")
            return
        CropDialog(self, Path(pdf), lambda *args: None, view_only=True)

    def open_demo(self):
        if self.project["steps"] and not messagebox.askyesno(
            "Demostración ficticia", "Se abrirá otro borrador. Guarda antes el actual. ¿Continuar?"
        ):
            return
        from .demo_project import create_demo

        def loaded(project):
            self.project = project
            self.suspend = True
            self.title_var.set(project["title"])
            self.version_var.set(project["version"])
            self.jira_var.set("")
            self.suspend = False
            self.analysis = analyze_source(Path(project["source_pdf"]))
            self.source_var.set("DEMOSTRACIÓN FICTICIA · no publicable")
            self.set_analysis(self.analysis)
            self.changed()
            self.refresh_steps()
            self.tabs.select(self.review_tab)
            self.status_var.set("Demostración ficticia. La publicación está bloqueada.")

        self.work(
            lambda: create_demo(LOCAL / "demostracion"),
            loaded,
            "Preparando la demostración ficticia…",
        )

    def export_analysis(self):
        self.commit()
        pdf = self.project.get("source_pdf")
        if not pdf or not self.project["title"] or not self.project["version"]:
            messagebox.showinfo("Solicitud", "Carga el PDF e indica título y versión.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".zip",
            initialfile="solicitud-" + slug(self.project["title"]) + ".zip",
            filetypes=[("Solicitud para Informática", "*.zip")],
        )
        if path:
            from .corporate_engine import export_request

            title, version = self.project["title"], self.project["version"]
            self.work(
                lambda: export_request(Path(pdf), title, version, Path(path)),
                lambda p: self.status_var.set(
                    "Solicitud local preparada. No se ha enviado ningún documento."
                ),
                "Preparando texto y todas las páginas…",
            )

    def accept_analysis(self, result):
        self.project.update(
            steps=result["steps"],
            requirements=result["requirements"],
            warnings=result["warnings"],
            source_sha256=result.get("source_sha256", ""),
        )
        self.source_text.configure(state="normal")
        self.source_text.insert("end", "\n\nREQUISITOS DEL BORRADOR\n\n")
        for requirement in result["requirements"]:
            linked = [
                str(n + 1)
                for n, step in enumerate(result["steps"])
                if requirement["id"] in step.get("requirement_ids", [])
            ]
            self.source_text.insert(
                "end",
                f"{requirement['id']} · {requirement['name']}\nPágina {requirement['page']}: {requirement['quote']}\nPasos: {', '.join(linked) or 'Sin paso asociado'}\n\n",
            )
        self.source_text.insert("end", "\nAVISOS DE REVISIÓN\n\n" + "\n\n".join(result["warnings"]))
        self.source_text.configure(state="disabled")
        self.changed()
        self.refresh_steps()
        self.tabs.select(self.review_tab)
        self.status_var.set(f"Borrador: {len(result['steps'])} pasos. Revisión QA pendiente.")

    def import_draft(self):
        self.commit()
        pdf = self.project.get("source_pdf")
        if not pdf or not self.project["title"] or not self.project["version"]:
            messagebox.showinfo(
                "Borrador", "Carga el PDF e indica título y versión antes de importar."
            )
            return
        path = filedialog.askopenfilename(
            title="Borrador devuelto por el análisis", filetypes=[("Borrador JSON", "*.json")]
        )
        if not path:
            return
        if self.project["steps"] and not messagebox.askyesno(
            "Importar borrador",
            "Se sustituirá el borrador abierto. Guarda antes los cambios. ¿Continuar?",
        ):
            return
        from .corporate_engine import import_response

        title, version = self.project["title"], self.project["version"]
        self.work(
            lambda: import_response(
                Path(pdf), title, version, Path(path), LOCAL / "assets" / uuid.uuid4().hex
            ),
            self.accept_analysis,
            "Comprobando origen y referencias del borrador…",
        )

    def generate(self):
        self.commit()
        if not self.project.get("source_pdf") or not Path(self.project["source_pdf"]).is_file():
            messagebox.showinfo("Documento", "Carga primero el PDF de la tarea.")
            return
        if not self.project["title"] or not self.project["version"]:
            messagebox.showinfo("Datos del TC", "Indica el título y la versión que vas a probar.")
            return
        if self.project["steps"] and not messagebox.askyesno(
            "Crear borrador",
            "Se sustituirá la propuesta que está abierta. Guarda el proyecto actual si quieres conservarlo. ¿Continuar?",
        ):
            return
        from .corporate_engine import generate

        if not provider_name():
            messagebox.showinfo(
                "Integración pendiente",
                "El motor corporativo debe configurarlo Informática.\n\nNo se ha enviado el PDF ni generado pasos. Puedes usar Informática → Exportar solicitud de análisis y después importar el borrador correspondiente.\n\nLa demostración ficticia permite revisar el programa sin instalar motores ni introducir claves.",
            )
            return
        if not messagebox.askyesno(
            "Análisis corporativo",
            f"Se entregarán el contenido y las imágenes del PDF al adaptador configurado por Informática:\n\n{provider_name()}\n\n¿Continuar?",
        ):
            return
        project = copy.deepcopy(self.project)
        self.work(
            lambda: generate(
                Path(project["source_pdf"]),
                project["title"],
                project["version"],
                LOCAL / "assets" / uuid.uuid4().hex,
            ),
            self.accept_analysis,
            "Análisis corporativo en curso…",
        )

    def export_pdf(self):
        self.commit()
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            initialfile=slug(self.project["title"]) + ".pdf",
            filetypes=[("Test case PDF", "*.pdf")],
        )
        if not path:
            return
        snapshot = copy.deepcopy(self.project)

        def done(output):
            self.project["pdf_path"] = str(output)
            self.project["pdf_hash"] = hashlib.sha256(output.read_bytes()).hexdigest()
            self.project["generated_hash"] = fingerprint(snapshot)
            self.approved.set(False)
            self.status_var.set("PDF generado. Ábrelo y revísalo antes de aprobar la carga.")
            self.refresh_approval()

        from .review_exports import export_review

        self.work(
            lambda: export_review(snapshot, Path(path)),
            done,
            "Generando PDF, Markdown, CSV y proyecto…",
        )

    def open_pdf(self):
        path = Path(self.project.get("pdf_path", ""))
        if not path.is_file():
            messagebox.showinfo("PDF", "Genera primero el PDF de revisión.")
            return
        if sys.platform == "win32":
            os.startfile(path)
        else:
            import webbrowser

            webbrowser.open(path.resolve().as_uri())

    def approve(self):
        self.commit()
        if self.approved.get():
            try:
                if self.project.get("generated_hash") != fingerprint(self.project):
                    raise ValueError(
                        "Los pasos han cambiado o el PDF aún no se ha generado. Genera y revisa el PDF actual."
                    )
                self.project["approved_hash"] = fingerprint(self.project)
            except Exception as exc:
                self.approved.set(False)
                messagebox.showinfo("Revisión del PDF", str(exc))
        else:
            self.project["approved_hash"] = ""
        self.refresh_approval()

    def image_indices(self, target):
        if self.current is None:
            return []
        return [
            n
            for n, im in enumerate(self.project["steps"][self.current]["images"])
            if im.get("target", "expected_result") == target
        ]

    def show_image(self, event=None, target="expected_result"):
        listing = self.data_image_list if target == "data" else self.image_list
        preview = self.data_image_preview if target == "data" else self.image_preview
        if self.current is None or not listing.curselection():
            return
        from PIL import Image, ImageTk

        try:
            index = self.image_indices(target)[listing.curselection()[0]]
            with Image.open(self.project["steps"][self.current]["images"][index]["file"]) as source:
                im = source.copy()
            im.thumbnail((390, 100))
            self.preview_photos[target] = ImageTk.PhotoImage(im)
            preview.configure(image=self.preview_photos[target])
        except Exception as exc:
            self.status_var.set("No se puede mostrar la imagen: " + str(exc))

    def remove_image(self, target="expected_result"):
        listing = self.data_image_list if target == "data" else self.image_list
        if self.current is not None and listing.curselection():
            self.project["steps"][self.current]["images"].pop(
                self.image_indices(target)[listing.curselection()[0]]
            )
            self.changed()
            self.select_step()

    def attach_screenshot(self):
        if self.current is None:
            return
        path = filedialog.askopenfilename(
            title="Captura de evidencia aportada por QA",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg")],
        )
        if not path:
            return
        try:
            from PIL import Image
            import shutil

            with Image.open(path) as im:
                im.verify()
            dest = LOCAL / "assets" / (uuid.uuid4().hex + Path(path).suffix.lower())
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            self.project["steps"][self.current]["images"].append(
                {"file": str(dest), "target": "data", "kind": "runtime", "caption": Path(path).name}
            )
            self.changed()
            self.select_step()
        except Exception as exc:
            messagebox.showerror("Captura", str(exc))

    def expand_image(self, target):
        listing = self.data_image_list if target == "data" else self.image_list
        if self.current is None or not listing.curselection():
            return
        from PIL import Image, ImageTk

        index = self.image_indices(target)[listing.curselection()[0]]
        window = tk.Toplevel(self)
        window.title("Evidencia - " + target)
        window.geometry("1000x760")
        surface = tk.Canvas(window, highlightthickness=0)
        sy = ttk.Scrollbar(window, orient="vertical", command=surface.yview)
        sx = ttk.Scrollbar(window, orient="horizontal", command=surface.xview)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        surface.pack(fill="both", expand=True)
        surface.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        with Image.open(self.project["steps"][self.current]["images"][index]["file"]) as image:
            window.photo = ImageTk.PhotoImage(image.copy())
        surface.create_image(0, 0, image=window.photo, anchor="nw")
        surface.configure(scrollregion=surface.bbox("all"))

    def add_pdf_image(self):
        if self.current is None:
            return
        pdf = self.project.get("source_pdf")
        if not pdf or not Path(pdf).is_file():
            pdf = filedialog.askopenfilename(
                title="PDF funcional para obtener imágenes", filetypes=[("PDF", "*.pdf")]
            )
            if not pdf:
                return
            self.project["source_pdf"] = pdf
        CropDialog(self, Path(pdf), self.attach_crop)

    def attach_crop(self, page, box):
        import pymupdf

        dest = LOCAL / "assets"
        dest.mkdir(exist_ok=True)
        path = dest / (uuid.uuid4().hex + ".png")
        with pymupdf.open(self.project["source_pdf"]) as doc:
            p = doc[page - 1]
            rect = pymupdf.Rect(
                box[0] * p.rect.width,
                box[1] * p.rect.height,
                box[2] * p.rect.width,
                box[3] * p.rect.height,
            )
            p.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=rect).save(path)
        self.project["steps"][self.current]["images"].append(
            {"file": str(path), "source_page": page, "target": "expected_result"}
        )
        self.changed()
        self.select_step()

    def browser(self, publish):
        self.commit()
        try:
            from .jira_browser import validate_issue_url

            url = validate_issue_url(self.jira_var.get().strip())
            if publish:
                bundle = prepare_upload(self.project, BASE / "data/jira-bundles/desktop")
                if not messagebox.askyesno(
                    "Cargar TC aprobado",
                    f"Se añadirán {len(self.project['steps'])} pasos y sus imágenes en:\n\n{url}\n\nLos pasos existentes no se borrarán. ¿Continuar?",
                ):
                    return
                args = [
                    "-m",
                    "generacion_test_cases_jira.jira_publish",
                    "--url",
                    url,
                    "--bundle",
                    str(bundle),
                    "--upload-assets",
                    "--limit",
                    str(len(self.project["steps"])),
                ]
            else:
                args = ["-m", "generacion_test_cases_jira.jira_browser", "--url", url]
        except Exception as exc:
            messagebox.showinfo("Carga en Jira", str(exc))
            return

        def execute():
            env = dict(os.environ, PYTHONPATH=str(BASE / "src"), PYTHONIOENCODING="utf-8")
            executable = (
                str(Path(sys.executable).with_name("python.exe"))
                if Path(sys.executable).name.lower() == "pythonw.exe"
                else sys.executable
            )
            process = subprocess.Popen(
                [executable, *args],
                cwd=BASE,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
            for line in process.stdout:
                self.events.put(("log", line))
            code = process.wait()
            if code:
                raise ValueError(
                    "El proceso se ha detenido. Consulta el registro antes de reintentar; podría haber pasos ya guardados."
                )
            return "Carga finalizada." if publish else "Acceso a Jira verificado."

        self.work(
            execute,
            lambda message: self.status_var.set(message),
            "Cargando en Jira…"
            if publish
            else "Abriendo Jira. Inicia sesión en Edge si lo solicita…",
        )

    def work(self, task, done, status):
        if self.busy:
            return
        self.busy = True
        self.set_editable(False)
        self.status_var.set(status)
        self.progress.start(12)

        def run():
            try:
                self.events.put(("done", (done, task())))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        threading.Thread(target=run, daemon=True).start()

    def set_editable(self, enabled):
        def visit(widget):
            for child in widget.winfo_children():
                if isinstance(
                    child, (ttk.Button, ttk.Menubutton, ttk.Entry, ttk.Checkbutton, tk.Text)
                ) and child not in (self.source_text, self.log):
                    child.configure(state="normal" if enabled else "disabled")
                visit(child)

        visit(self)
        self.refresh_approval()

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self.log.configure(state="normal")
                    self.log.insert("end", value)
                    self.log.see("end")
                    self.log.configure(state="disabled")
                elif kind == "status":
                    self.status_var.set(value)
                else:
                    self.busy = False
                    self.progress.stop()
                    self.set_editable(True)
                    if kind == "done":
                        callback, result = value
                        callback(result)
                    else:
                        self.status_var.set("El proceso se ha detenido. Revisa el detalle.")
                        messagebox.showerror("No se ha completado", value)
        except queue.Empty:
            pass
        self.after(100, self.poll)

    def close_app(self):
        if self.busy:
            messagebox.showinfo(
                "Proceso en curso", "Espera a que termine el proceso antes de cerrar la aplicación."
            )
            return
        if self.project["steps"] and not messagebox.askyesno(
            "Cerrar", "¿Cerrar la aplicación? Guarda el proyecto para conservar tus cambios."
        ):
            return
        self.destroy()


class Tooltip:
    def __init__(self, widget, text):
        self.popup = None

        def show(event):
            self.popup = tk.Toplevel(widget)
            self.popup.overrideredirect(True)
            self.popup.geometry(
                f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 3}"
            )
            tk.Label(self.popup, text=text, bg="#24362F", fg="white", padx=7, pady=4).pack()

        def hide(event):
            if self.popup:
                self.popup.destroy()
                self.popup = None

        widget.bind("<Enter>", show)
        widget.bind("<Leave>", hide)


class CropDialog(tk.Toplevel):
    def __init__(self, master, pdf, callback, view_only=False):
        super().__init__(master)
        import pymupdf

        self.doc = pymupdf.open(pdf)
        self.callback = callback
        self.page = 0
        self.box = None
        self.title("Recorte del funcional")
        self.geometry("720x840")
        self.transient(master)
        bar = ttk.Frame(self, padding=10)
        bar.pack(fill="x")
        ttk.Button(bar, text="←", command=lambda: self.turn(-1)).pack(side="left")
        self.page_label = ttk.Label(bar)
        self.page_label.pack(side="left", padx=14)
        ttk.Button(bar, text="→", command=lambda: self.turn(1)).pack(side="left")
        if not view_only:
            ttk.Button(bar, text="Usar recorte", style="Primary.TButton", command=self.use).pack(
                side="right"
            )
        self.canvas = tk.Canvas(self, bg="#DCE2DF", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self.begin)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self.render)

    def render(self):
        import pymupdf
        from PIL import Image, ImageTk

        p = self.doc[self.page]
        scale = min(680 / p.rect.width, 720 / p.rect.height)
        pix = p.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
        self.photo = ImageTk.PhotoImage(
            Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        )
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.w, self.h = pix.width, pix.height
        self.box = None
        self.page_label.configure(text=f"Página {self.page + 1} de {len(self.doc)}")

    def turn(self, delta):
        self.page = max(0, min(self.page + delta, len(self.doc) - 1))
        self.render()

    def begin(self, event):
        self.start = (max(0, min(event.x, self.w)), max(0, min(event.y, self.h)))
        self.canvas.delete("selection")

    def drag(self, event):
        x, y = max(0, min(event.x, self.w)), max(0, min(event.y, self.h))
        a, b = self.start
        self.box = (min(a, x) / self.w, min(b, y) / self.h, max(a, x) / self.w, max(b, y) / self.h)
        self.canvas.delete("selection")
        self.canvas.create_rectangle(a, b, x, y, outline="#17664D", width=2, tags="selection")

    def use(self):
        box = self.box or (0, 0, 1, 1)
        if box[2] - box[0] < 0.01 or box[3] - box[1] < 0.01:
            return
        self.callback(self.page + 1, box)
        self.close()

    def close(self):
        self.doc.close()
        self.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path)
    parser.add_argument(
        "--demo", action="store_true", help="Abre una demostración ficticia, no publicable"
    )
    args = parser.parse_args()
    app = App()
    if args.demo and args.project:
        parser.error("Elige --demo o --project, no ambos.")
    if args.demo:
        app.after(100, app.open_demo)
    elif args.project:
        app.after(100, lambda: app.open_project(args.project))
    app.mainloop()


if __name__ == "__main__":
    main()
