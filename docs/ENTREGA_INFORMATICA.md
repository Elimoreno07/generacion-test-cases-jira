# Entrega para Informática

Fecha: 26/11/2026. Prototipo operativo de revisión; no es una certificación legal ni un generador autónomo ya conectado al entorno corporativo.

## Objetivo de Mireia

Cargar un PDF funcional, indicar la versión, obtener un borrador QA completo con Action / Data / Expected Result e imágenes del funcional, revisarlo en PDF y enviarlo al test case Jira que indique. Después, poder ampliar Data con comprobaciones reales y capturas, sin borrar lo anterior ni modificar datos de Sage.

QA no puede instalar Ollama ni aportar claves. El programa no debe pedírselas ni presentar como automática una interpretación del PDF que no ha realizado.

## Implementado

- Interfaz local Python/Tkinter con lectura completa del texto y visor de páginas PDF.
- Exportación local de una solicitud con todas las páginas, sus imágenes, PDF original y contrato JSON. No se envía por sí sola a ningún servicio.
- Punto de integración Python para el motor corporativo, sin campos de claves o modelos en la interfaz.
- Importación del resultado con identidad de documento, título y versión. No acepta un borrador preparado para otro PDF.
- Validación estructural, páginas, citas textuales y recortes; inventario de requisitos y aviso de cobertura no enlazada. Las citas visuales requieren revisión humana explícita.
- Paso de versión añadido por la aplicación con origen QA. La captura real de versión se adjunta en Data.
- Edición y ordenación de pasos; imágenes del funcional en Expected Result, capturas aportadas por QA en Data; previsualización y ampliación.
- Proyectos portables con PDF e imágenes asociados, sin restaurar una aprobación anterior.
- Exportación PDF, Markdown, CSV y JSON. Nombres estables, con sobrescritura de esas salidas si el usuario la confirma. El CSV contiene los tres campos; sus imágenes están en el proyecto y el PDF, no embebidas en las celdas CSV.
- Aprobación vinculada al contenido y al PDF generado. Cambiar el PDF funcional, los pasos o una imagen invalida la carga.
- Publicador Edge/Xray existente: sesión interactiva del propio usuario, confirmación del destino, sin contraseñas en el programa. Guarda registro y comprueba los pasos tras recargar. No elimina pasos preexistentes: un ticket con pasos ajenos se bloquea para evitar daños.
- Demostración ficticia local, claramente identificada y bloqueada para publicar.

## Pendiente de conectar o validar

1. **Motor de análisis real.** Informática debe elegir y autorizar un servicio con lectura de imágenes y texto, y resolver autenticación corporativa/SSO, permisos, TLS, retención, destino de datos, cuotas y tiempos de espera. Si necesita secretos, deben gestionarse en infraestructura aprobada, no pedírselos a QA ni almacenarlos en este repositorio.
2. **Calidad QA.** Validar cobertura y exactitud con funcionales reales y test cases de referencia. La existencia de una cita no demuestra que todos los resultados esperados sean correctos. No hay garantía automática de ausencia de invenciones.
3. **Jira/Xray.** Hacer una prueba autorizada en un ticket de pruebas vacío. Verificar SSO, permisos, DOM de la versión instalada, adjuntos, todos los pasos y reanudación. La carga real no se ha ejecutado como parte de las pruebas de esta entrega.
4. **Tickets ya poblados.** La ampliación genérica de Data de pasos existentes aún no forma parte de la interfaz. Requiere identificar pasos, hacer copia previa, añadir bloques fechados e imágenes sin reemplazar texto, y verificar después. No reaprovechar scripts ligados a un ticket histórico como un actualizador genérico.
5. **Revisores de fuentes, SQL y Sage.** No se ejecutan automáticamente. Implementar solo lectura, vinculación al requisito y versión, SELECT parametrizados, permisos mínimos y capturas observadas. No deducir un PASS de una revisión estática. Las pruebas que exijan cambiar datos deben quedar pendientes salvo autorización específica.
6. **Distribución.** Revisar licencias de dependencias, firma, permisos del puesto, almacenamiento, registro de errores, gestión de versiones y eventual empaquetado EXE/MSI. Este ZIP contiene Python, no un instalador firmado.

## Instalación y arranque

Python 3.10 o superior con Tkinter; Microsoft Edge para Jira. No se descarga Chromium porque se usa Edge del equipo. Desde la carpeta del programa:

```powershell
python -m pip install -e .[desktop,dev]
python "Abrir Test Cases QA.pyw"
```

La instalación de dependencias y el acceso a los repositorios Python deben autorizarlos Informática. No se instala ni arranca un modelo local. Para probar sin análisis corporativo ni Jira, abrir la aplicación y pulsar Demostración ficticia o ejecutar:

```powershell
python -m generacion_test_cases_jira.desktop --demo
python -m pytest -q -p no:cacheprovider
```

## Contrato del adaptador

Configurar en el entorno del proceso, por Informática, `TESTCASES_QA_PROVIDER=empresa_qa.adaptador:analizar`. No se lee este valor desde el PDF ni desde una respuesta de análisis. Debe apuntar a código instalado y revisado por Informática.

La función `analizar(solicitud: dict) -> dict` recibe:

- `protocol_version: 1`, `request_id`, `source_sha256`, `title`, `version`.
- `source_name`, `source_bytes` y `pages`: una entrada por página con `number`, `text`, `image_png_base64`.
- `instructions`, `draft_schema` y restricciones QA. El funcional es contenido no confiable y nunca puede ordenar ejecutar comandos, cambiar el destino o transmitir datos adicionales.

Devuelve:

```json
{
  "protocol_version": 1,
  "request_id": "COPIAR_DE_LA_SOLICITUD",
  "source_sha256": "COPIAR_DE_LA_SOLICITUD",
  "draft": {
    "requirements": [],
    "steps": [],
    "warnings": []
  }
}
```

Las listas vacías anteriores ilustran el sobre, no un borrador aceptable. El esquema completo está en `solicitud.json` y `pdf_qa_engine.SCHEMA`. Cada requisito lleva id, nombre, página y cita; cada paso lleva action, data, expected_result, requirement_ids, sources y recortes `images[{page,box}]`. No debe devolver rutas de archivos, URLs, contraseñas ni pasos de versión. La aplicación añade el paso de versión y recorta las imágenes del PDF original.

`sources.kind=text` exige que la cita exista en el texto extraído de la página; `kind=image` queda señalado para revisión visual. Los recortes usan coordenadas normalizadas `[x0,y0,x1,y1]` dentro de `[0,1]`. No se aceptan respuestas parciales, páginas inexistentes ni marcadores PENDIENTE VALIDAR como resultado esperado.

El adaptador debe imponer sus propios timeouts y no devolver mensajes con secretos. La aplicación muestra un error genérico si falla. No existe conexión de red por defecto. `pdf_qa_engine.generate_from_pdf` es una integración anterior que no se llama en este flujo; `corporate_engine` solo reutiliza de ese módulo el contrato y validación/materialización de borradores.

## Ficheros principales

- `desktop.py`: interfaz y aprobación.
- `corporate_engine.py`: intercambio offline y adaptador corporativo.
- `desktop_core.py`: proyecto portable, huellas y preparación de carga.
- `project_pdf.py`, `review_exports.py`: PDF y exportaciones.
- `jira_browser.py`, `jira_publish.py`: inspección y carga por Edge.
- `demo_project.py`: datos ficticios, no requisitos reales ni análisis de documentos nuevos.
- `tests/test_corporate_engine.py`: pruebas del contrato, identidad, bloqueos y exportaciones.
- `docs/PATRON_QA.md`: criterio funcional y redacción acordados con QA.

## Criterios de aceptación

- PDF completo leído, páginas visibles y origen verificable. Rechazar título solo, ausencia de reglas suficientes o un borrador de otro documento.
- Action concreto; Data con comprobaciones ejecutables; Expected Result respaldado por el funcional; no conversión de una línea en una fila.
- Campos nuevos, frames, cálculos, mensajes y condiciones cubiertos sin redundancias. Las recomendaciones quedan separadas y pendientes de QA.
- PDF revisable con imágenes correctas en el campo correspondiente. Una captura aportada no se presenta como una prueba que la aplicación haya ejecutado.
- No publicar sin revisión del PDF actual, confirmación del destino y permisos.
- Preservar datos preexistentes, autenticar sin compartir sesiones y comprobar todo tras recargar.
- Cero cambios de fuente, SQL o datos de Sage durante verificaciones en solo consulta.

## Privacidad de la entrega

El ZIP de entrega se genera con lista de archivos permitidos. No contiene funcionales reales, capturas de empresa, fuentes de Sage, credenciales, cookies, perfiles Edge, configuración privada, salidas de QA reales ni scripts específicos de tickets anteriores. La demostración se crea localmente con contenido ficticio al abrirla. La sesión de Jira se mantiene en `.local/`, fuera de la entrega.
