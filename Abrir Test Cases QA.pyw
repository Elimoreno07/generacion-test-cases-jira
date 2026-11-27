from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base / 'src'))
try:
    import PIL
    import pymupdf
    import reportlab
    import playwright
except ImportError as exc:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror('Test Cases QA',
        'Falta instalar un componente de la aplicación.\n\n'
        'Desde la carpeta del proyecto ejecuta:\n'
        'python -m pip install -e .[desktop]\n\n'
        'Componente: ' + str(exc))
    root.destroy()
    raise SystemExit(1)

try:
    from generacion_test_cases_jira.desktop import main
    main()
except Exception:
    import traceback
    log = base / '.local/desktop/startup-error.txt'
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(traceback.format_exc(), encoding='utf-8')
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror('Test Cases QA', 'No se ha podido iniciar la aplicación.\nDetalle guardado en:\n' + str(log))
    root.destroy()
