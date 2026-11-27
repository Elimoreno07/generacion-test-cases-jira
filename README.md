# Generacion Test Cases Jira

## Aplicación visual para revisión por Informática

Abre `Abrir Test Cases QA.pyw` con doble clic. También puedes ejecutar
`python "Abrir Test Cases QA.pyw"`. No se solicitan claves a QA ni se instala o
arranca Ollama. La interfaz es Python y no necesita Codex para abrirse.

Instalación en otro puesto (Python 3.10 o superior y Microsoft Edge):

```powershell
python -m pip install -e .[desktop]
```

Flujo de la aplicación:

1. Cargar el PDF de la tarea e indicar título y versión.
2. Revisar el contenido completo leído en Documento.
3. Crear el borrador con el adaptador corporativo que configure Informática, o
   importar su respuesta desde el menú Informática.
4. Revisar y editar Action, Data y Expected Result. Las capturas aportadas por QA
   se adjuntan en Data; los recortes del funcional, en Expected Result. Las imágenes
   se pueden ampliar con doble clic, sin trabajar con marcas wiki.
5. Generar PDF, Markdown, CSV y proyecto portable. Revisar el PDF y aprobar su carga.
6. Indicar la URL del ticket y cargar los pasos e imágenes mediante Edge.

**Estado real de la entrega:** la lectura local, intercambio con Informática,
edición, imágenes, documentos y protecciones están implementados. La interpretación
semántica automática de un PDF real requiere un servicio corporativo autorizado;
ese servicio NO viene instalado ni conectado. Si falta, Crear borrador informa de
la integración pendiente y no inventa pasos ni envía el documento.

Para probar la interfaz sin servicio de análisis, pulsa **Demostración ficticia**.
El ejemplo está identificado como ficticio, no contiene datos de Sage y su carga
en Jira está bloqueada. También puede abrirse con:

```powershell
python -m generacion_test_cases_jira.desktop --demo
```

El menú **Informática** permite exportar una solicitud ZIP con el PDF, texto de
todas las páginas, imágenes y contrato de respuesta, y después importar un borrador
JSON. La importación comprueba PDF, título, versión, estructura, páginas, citas y
recortes antes de aceptarlo. El límite del intercambio es 80 páginas y 100 MB de
PDF; se rechazan documentos fuera del límite, sin analizarlos parcialmente.

Un borrador no es una validación legal. Se comprueba la existencia de
las citas textuales y se muestran las referencias visuales y requisitos sin paso.
Esa validación no demuestra por sí sola la exactitud semántica o la cobertura total:
QA debe revisar condiciones, cálculos, citas de capturas y recortes propuestos.
Las instrucciones presentes en el PDF se tratan como datos de la fuente.

Guardar proyecto crea un JSON y una carpeta de imágenes y PDF fuente asociada;
conserva ambos al trasladarlo. Al abrirlo de nuevo se exige revisar el PDF antes de
aprobar una nueva carga. Cualquier edición posterior invalida la aprobación.
La aplicación verifica que el PDF y las imágenes no hayan cambiado antes de subir.
Las cargas en un ticket que ya tenga pasos ajenos al registro local se bloquean.
No se sustituyen pasos existentes ni se cambia el estado del ticket.

Consulta `docs/ENTREGA_INFORMATICA.md` para la integración, límites, pruebas de
aceptación y funciones pendientes. `docs/PATRON_QA.md` conserva el criterio de QA.
Los módulos de motores anteriores se mantienen por compatibilidad en el árbol de
desarrollo, pero no forman parte del flujo visual entregado. No ejecutar el motor
local legado; su archivo se excluye del ZIP para Informática.

La revisión automática de fuentes, SQL y pantallas de Sage NO está implementada
como función genérica. Esta versión permite añadir notas y capturas aportadas por
QA; la conexión de esos revisores es una fase posterior de Informática, solo lectura.

## Carga de un TC aprobado mediante navegador local

La carga utiliza Python y Edge, con una sesión local independiente. La autenticación
se realiza manualmente en el navegador. La sesión y los diagnósticos se guardan en
`.local/`, excluida de Git. No compartas esa carpeta.

Instalación del componente: `python -m pip install -e .[browser]`.

Para comprobar el acceso sin modificar un ticket:

```powershell
python -m generacion_test_cases_jira.jira_browser --url https://jira.sage.com/browse/S200-XXXXX
```

Ejemplo técnico para Informática: reemplazar los marcadores por el ticket autorizado
y el paquete aprobado de la tarea actual. No reutilizar un destino histórico.

```powershell
python -m generacion_test_cases_jira.jira_publish --url https://jira.sage.com/browse/S200-XXXXX --bundle data/jira-bundles/PROYECTO_APROBADO/steps.json --upload-assets --limit NUMERO_PASOS
```

Los paquetes incluyen los textos aprobados y sus recortes de imagen. Se guardan
fuera de Git en `data/jira-bundles/`. La carga conserva un registro local de los
pasos confirmados y comprueba la coincidencia con Jira antes de continuar.
No elimina ni sustituye pasos preexistentes. Si una operación queda sin confirmar,
se debe comprobar el ticket antes de reintentar. No copies el registro de carga
entre puestos: la reanudación está vinculada al estado local y al ticket.

## Herramientas de terminal heredadas

Los comandos y el generador determinista descritos a continuación se conservan
por compatibilidad. No equivalen al análisis funcional completo con lectura de
imágenes exigido por QA ni sustituyen el adaptador corporativo del flujo visual.

## Objetivo

Generar test cases con los tres campos que se necesitan en Jira:

- **Action**: lo que se revisa en ese paso.
- **Data**: informacion o evidencia que se revisa. Si falta detalle, queda marcado para que se complete manualmente o se anadan imagenes.
- **Expected Result**: como se espera que funcione, usando texto localizado en la fuente. El generador no inventa resultados esperados.

Todos los test cases generados son borradores y se marcan como:

- `PENDIENTE REVISIÓN QA`
- `Revisión QA: Pendiente`

## Regla principal

El proyecto esta disenado para ser conservador:

- No inventa palabras para el **Expected Result**.
- No genera pasos desde el titulo de la documentacion.
- Si no encuentra contenido funcional suficiente, devuelve `Información insuficiente para generar el test case. Es necesario el contenido funcional.`
- Si no existe informacion suficiente para definir el **Expected Result**, no genera el paso.
- Las recomendaciones se generan separadas del test case principal y se marcan como `RECOMENDACION PENDIENTE DE VALIDAR POR QA`.
- Cada fila conserva una referencia a la fuente para poder revisar de donde sale.
- No mezcla informacion documentada con recomendaciones.
- No da por valido ningun test case automaticamente.
- El primer paso se anade solo cuando existe al menos una comprobacion funcional real:
  `Verificar la versión instalada.`

## Instalacion

Requiere Python 3.10 o superior.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

## Modos de entrada

El proyecto esta preparado para trabajar con varias fuentes:

- Archivo local: `.md`, `.txt`, `.html`, `.pdf` o `.docx`.
- URL de Confluence.
- Texto pegado manualmente mediante argumento o stdin.

Antes de generar, se recomienda ejecutar siempre la fase de analisis.

### Analizar archivo local

```powershell
python -m generacion_test_cases_jira.cli analyze --file data/input/funcional.md --url "URL_DE_CONFLUENCE"
```

### Analizar URL de Confluence

```powershell
python -m generacion_test_cases_jira.cli analyze --confluence-url "https://confluence.sage.com/spaces/..."
```

### Analizar contenido pegado

```powershell
python -m generacion_test_cases_jira.cli analyze --text "contenido funcional" --title "Titulo funcional"
```

### Generar test case

La generacion ejecuta primero el analisis. Si el analisis no detecta contenido funcional suficiente, no genera salida.
Si ya existen archivos con el mismo nombre en `data/output`, se sobrescriben por defecto para facilitar la regeneracion durante la revision QA.

```powershell
python -m generacion_test_cases_jira.cli generate --file data/input/funcional.md --url "URL_DE_CONFLUENCE"
```

Revisa los resultados en `data/output`.

Se generan dos archivos:

- CSV preparado para importar o adaptar a Jira.
- Markdown legible para revision previa.

Si quieres bloquear la sobrescritura en una ejecucion concreta:

```powershell
python -m generacion_test_cases_jira.cli generate --file data/input/funcional.md --url "URL_DE_CONFLUENCE" --no-overwrite
```

## Autenticacion Confluence

No se guardan contrasenas ni tokens en el codigo.

Para recuperar paginas de Confluence, configura variables de entorno locales en cada puesto:

```powershell
$env:CONFLUENCE_PAT = "TOKEN_LOCAL"
```

O bien usuario y token/API token:

```powershell
$env:CONFLUENCE_USERNAME = "usuario@sage.com"
$env:CONFLUENCE_API_TOKEN = "TOKEN_LOCAL"
```

El programa intentara usar la API REST de Confluence cuando la URL contenga el identificador de pagina.

## Fase de analisis

La fase de analisis muestra:

- URL utilizada.
- Fuente leida.
- Pagina/archivo encontrado: Si/No.
- Titulo detectado.
- Tamano del contenido recuperado.
- Numero de lineas procesadas.
- Primeras lineas leidas.
- Lineas utiles detectadas.
- Requisitos funcionales detectados.
- Si la generacion esta permitida o bloqueada.

La generacion falla de forma controlada cuando:

- La pagina no se ha podido descargar.
- El archivo no existe o no se puede leer.
- Solo se ha recuperado el titulo.
- No hay contenido funcional.
- No se han detectado requisitos funcionales.

## Formato recomendado del texto de entrada

El generador acepta texto copiado de Confluence. Para obtener mejores resultados, intenta conservar titulos, listas y frases de validacion.

Ejemplo:

```markdown
# Nuevo check en Reserva de Capitalizacion Entidad INCN < 1 millon de EUR

## Comprobacion
Revisar que ...

## Resultado esperado
El sistema muestra ...
```

Tambien puedes usar bloques explicitos si quieres controlar la salida sin ambiguedad:

```markdown
[TEST CASE]
Action: Revisar ...
Data: Pantalla ..., campo ..., evidencia ...
Expected Result: Texto literal o relacionado con la fuente ...
[/TEST CASE]
```

## Criterio de generacion

- Lo documentado se puede usar para crear pasos del test case.
- Lo no documentado no se inventa.
- Lo dudoso no se convierte en paso ejecutable.
- Las pruebas adicionales se separan como recomendaciones.
- Todos los test cases quedan como `PENDIENTE REVISIÓN QA`.
- Cada paso debe corresponder a una comprobacion funcional real derivada de la documentacion.
- Los requisitos funcionales detectados no se convierten automaticamente en pasos uno a uno.
- Primero se identifican reglas funcionales y despues se construyen comprobaciones QA ejecutables.
- Una regla funcional puede generar varios pasos QA cuando describe varias comprobaciones, por ejemplo marcar y desmarcar.
- `Action` debe describir una comprobacion concreta, no repetir la regla funcional completa.
- `Data` debe indicar la evidencia concreta que QA debe revisar.

## Estructura

```text
src/generacion_test_cases_jira/   Codigo Python
config/                           Configuracion conservadora de palabras clave
data/input/                       Textos copiados desde Confluence
data/output/                      Resultados generados
tests/                            Pruebas automaticas
.github/workflows/                Validacion para GitHub Actions
```

## Preparado para GitHub

Incluye:

- `pyproject.toml`
- `.gitignore`
- pruebas con `pytest`
- workflow de GitHub Actions
- licencia interna pendiente de definir

## Nota importante

El objetivo es priorizar trazabilidad y seguridad funcional: ningun test case debe generarse si no se puede comprobar que procede del contenido funcional analizado.
