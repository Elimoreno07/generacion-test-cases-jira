# Verificación de la entrega

Comprobaciones locales del 26/11/2026, con datos ficticios o mocks. No se ha utilizado un motor corporativo real, ni se ha publicado en Jira, ni se han consultado o modificado datos de Sage durante estas pruebas del programa.

## Pruebas automáticas

- Suite del árbol de desarrollo: 50 pruebas superadas.
- La entrega excluye las cinco pruebas del motor local antiguo y su módulo; sus 45 pruebas restantes han superado la ejecución en una carpeta extraída independiente.
- Se comprueban identidad del PDF, título y versión; citas y páginas; recortes válidos; ausencia de motor configurado; importación y adaptador simulado; rechazo de respuestas ajenas o incompletas; cambios de fuente; aprobación; protección del funcional original y separación de imágenes Data / Expected Result.
- Los fallos del adaptador no muestran sus mensajes internos con posibles secretos.
- La demostración ficticia no puede publicarse, incluso con el PDF aprobado.

## Interfaz y PDF

- Prueba de interfaz local `tests/smoke_it_delivery.py`, sin conexiones externas.
- Revisada visualmente en 1380 x 880 y 1040 x 720: controles, texto e imágenes visibles en sus paneles.
- Lectura de las dos páginas del funcional ficticio; edición de tres pasos, incluido versión; adjunto ficticio en Data y recorte en Expected Result.
- Exportados y comprobados PDF, Markdown, CSV y proyecto portable.
- PDF renderizado a imágenes, no vacío, con marcas de revisión QA y ambos tipos de imagen en el campo correspondiente.
- Se comprueba que un cambio posterior invalida la aprobación.

## Privacidad y entrega

- ZIP construido con lista permitida; no recorre carpetas de evidencias o sesiones.
- Sin PDFs, capturas, CSV, funcionales reales, fuentes de Sage, datos de empresa, configuración privada ni perfiles de navegador dentro del ZIP.
- Manifiesto de tamaño y SHA-256 de cada archivo de programa y documentación, comprobado contra el ZIP.
- El programa genera una demostración ficticia al pulsar su botón; no usa como demo un caso legal real.

## Lo que no está acreditado

No se acredita calidad semántica de un motor real ni automatización de la revisión de fuente, SQL o programa. Tampoco compatibilidad garantizada con cualquier instalación de Jira/Xray. Esas verificaciones, la autenticación corporativa del análisis y la prueba de carga en un ticket autorizado forman parte de la revisión pendiente de Informática.
