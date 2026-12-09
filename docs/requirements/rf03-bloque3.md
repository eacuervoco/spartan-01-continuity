# RF03 — Bloque 3: frontend de solicitudes

Referencia inicial: rama `feature/rf03-entrevista-ia`, HEAD
`2bc27019b3db18788ff09105c95202ac89b0a0e0`.
El Product Owner reportó 322 aprobadas, sin omisiones, PostgreSQL validado,
005/006 aplicadas en la BD de pruebas y Ollama real aprobado. Esa evidencia
no se presenta como una ejecución propia de esta sesión.

## Archivos y alcance

Creados:

- `app/templates/requests.html`: listado, conversación, contexto manual,
  propuesta IA, resumen, confirmación, envío, versiones y eventos.
- `app/static/css/requests.css`: presentación responsive, foco, contraste y
  controles con espacio suficiente para interacción.
- `app/static/js/requests.js`: integración de los ocho endpoints RF03 y CSRF,
  revisiones, recuperación y prevención de envíos duplicados.
- `tests/frontend_rf03.test.cjs`: pruebas JavaScript con DOM/API simulados.
- `tests/test_frontend_rf03.py`: estructura HTML, ejecución JS e integración HTTP.
- `tests/test_rf03_browser.py`: E2E de navegador optativo, preparado, no ejecutado.
- Este documento.

Modificados:

- `app/templates/access.html`: únicamente enlace «Mis solicitudes» dentro del
  área autenticada; «Mi empresa» conserva su comportamiento.
- `app/main.py`: ruta de presentación GET `/auth/requests/ui`, protegida por la
  autenticación existente y situada antes del router con UUID. Sin sesión
  redirige a `/login`; el HTML se entrega con Cache-Control: no-store.

La nueva ruta es necesaria para servir el frontend bajo Path=/auth. No cambia
contratos API, servicios, reglas, repositorios, migraciones ni configuración de
seguridad. No se instalaron paquetes, herramientas de compilación o navegadores.

## Recorrido del usuario

1. Entrar a `/login`, ir a «Mi empresa» y registrar/consultar la ficha existente.
2. Abrir «Mis solicitudes». Si falta empresa, se muestra el enlace para registrarla.
3. Crear un título o reanudar una solicitud del listado (20 por página).
4. Conversar o completar directamente el formulario manual; ambas opciones
   permanecen disponibles sin exigir recursos ni presupuesto.
5. Revisar una propuesta IA vigente. Cada botón «Usar este valor» consulta
   nuevamente la revisión, solo rellena un campo vacío y no guarda nada.
6. Corregir los valores y guardar una nueva versión. Los opcionales vacíos se
   envían como null. Un borrador incompleto puede guardarse.
7. Revisar el resumen guardado, marcar la casilla y pulsar «Confirmar versión».
8. Pulsar «Enviar solicitud» como acción separada. El resultado RECIBIDA queda
   de solo lectura; puede consultarse al volver a iniciar sesión.

La URL conserva el UUID en el fragmento para reanudar tras recargar. No contiene
conversaciones ni credenciales. Versiones históricas y eventos pueden consultarse
en el detalle. Un contexto histórico confirmado nunca habilita el envío de una
versión actual sin confirmar. Editar una versión confirmada exige guardar y
confirmar otra versión antes de enviar.

## Endpoints integrados

- POST/GET `/auth/requests` y GET `/auth/requests/{id}`.
- PUT `/auth/requests/{id}/context`.
- POST `/auth/requests/{id}/confirm` y `/submit`.
- POST/GET `/auth/requests/{id}/messages`.
- GET `/auth/companies/me` y `/auth/csrf` existentes.

Se reutiliza common.js con credentials=same-origin y cache=no-store. Todas las
mutaciones obtienen CSRF de la sesión; no se envía empresa_id. La API sigue siendo
la autoridad de pertenencia, estados, límites, versiones y confirmaciones.

## Latencia, recuperación y conflictos

No hay AbortController ni timeout frontend por debajo del timeout del backend.
La pantalla indica varios minutos de espera y hasta dos llamadas de 300 segundos.
El formulario manual sigue disponible mientras se espera al modelo. Consultar
estado/historial es una acción explícita; no hay polling, colas, streaming,
WebSockets ni trabajo en segundo plano. Recargar recupera el estado persistido.

El envío de chat genera un UUID por operación. Mientras el resultado es desconocido
se bloquea un mensaje nuevo. Ante una interrupción se consulta primero GET; una
respuesta terminada se muestra sin repetir POST. Si debe reintentarse, se utiliza
el mismo UUID, contenido normalizado y revisión original. Tras recargar, esa
información se reconstruye desde mensajes/operaciones guardados en el backend.
Una reserva activa no se reenvía antes de su vencimiento. Si falla el GET, no se
reintenta a ciegas. No se afirma fallo de inferencia por perder la conexión HTTP.

Una respuesta SOLO_TEXTO se identifica como parcial y no crea contexto. TIMEOUT,
ERROR, EN_CURSO y DESACTUALIZADA se muestran con instrucciones distintas.
Los errores 401/403/404/409/422/429/502/504 tienen mensajes controlados. Ante 401
se redirige al login; ante 404 se elimina el detalle antes mostrado. El formulario
manual puede usarse aunque no se logre consultar la entrevista.

Un 409 recupera el estado antes de habilitar cambios. La edición local se conserva;
si cambió el contexto guardado, el usuario debe comparar el resumen y elegir entre
cargar la versión guardada o conservar explícitamente su edición. No se reemplazan
silenciosamente valores escritos. Guardar/enviar/crear/chat tienen bloqueo de doble
envío. Ante creación incierta, se requiere consultar el listado antes de crear otra.

Si se guarda manualmente durante una inferencia, puede haber un 409 inicial por
la revisión incrementada al aceptar el mensaje. La recuperación obtiene esa
revisión y permite continuar; el backend descarta candidatos tardíos incompatibles.
Las solicitudes RECIBIDA siempre se presentan en consulta.

## Procedencia y seguridad de la interfaz

- DECLARADO: información manual del cliente o fuente textual validada por backend.
- INFERIDO: interpretación IA, pendiente de revisión. Usarla solo modifica el formulario.
- PENDIENTE: campo sin informar, nunca convertido en cero ni en falta de recursos.

La propuesta compara revision_reservada con la revisión actual y se vuelve a
consultar antes de adoptar cada campo. Se conservan los valores ya escritos.
No hay guardado o confirmación automáticos. No se crean diagnósticos RF04.

Todo contenido dinámico se construye con textContent y nodos DOM, sin innerHTML,
plantillas HTML de datos, localStorage ni sessionStorage. Los payloads no se
imprimen en consola. Los UUID no conceden permisos y la autorización sigue en API.
La página usa HTML semántico, un H1, idioma español, UTF-8, labels, aria-live,
foco visible, enlace para saltar al contenido y lista de conversación desplazable
con teclado. CSS incluye una columna en pantallas estrechas. Estas comprobaciones
no acreditan por sí solas WCAG ni funcionamiento con lector de pantalla.

## Evidencia y límites de E2E

Se comprobó disponibilidad de herramientas: Node está disponible; no se
identificaron Chromium/Chrome/Firefox ni paquetes Playwright/Selenium instalados,
ni una herramienta de navegador utilizable en la sesión. No se instalaron.

Las pruebas DOM simuladas validan lógica y contratos, no layout, foco real,
accesibilidad asistida ni ejecución en navegador. La integración HTTP usa
TestClient y memory con LLM simulado; no ejecuta JS ni escribe en PostgreSQL.
Por tanto **no se acredita E2E de navegador en esta sesión**.

El test optativo preparado inicia un servidor efímero en 127.0.0.1 con memory y
proveedor simulado. Valida login por UI, empresa, solicitud, chat, adopción/corrección,
confirmación, envío, recarga de RECIBIDA y una comprobación básica de ancho móvil
con Playwright. No evalúa redacción de Ollama ni demuestra persistencia PostgreSQL.

Si se autoriza disponer de Playwright y Chromium compatibles, ejecutar:

```bash
CONTINUITY_STORAGE=memory CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=0 CONTINUITY_RUN_INTERVIEW_PG_TESTS=0 CONTINUITY_RUN_OLLAMA_TEST=0 CONTINUITY_RUN_BROWSER_TEST=1 .venv/bin/python -m pytest -q tests/test_rf03_browser.py
```

La instalación de la herramienta/navegador requiere aprobación separada. El test
no los instala y omite si falta el paquete. Si falta el ejecutable después de
activar el test, Playwright informará el error. No es evidencia aprobada hasta
su ejecución satisfactoria. Las escrituras PostgreSQL o inferencias reales siguen
requiriendo aprobación y comprobación de destino según los bloques anteriores.

## Comprobación local sin efectos externos

```bash
node tests/frontend_rf03.test.cjs
CONTINUITY_STORAGE=memory CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=0 CONTINUITY_RUN_INTERVIEW_PG_TESTS=0 CONTINUITY_RUN_OLLAMA_TEST=0 CONTINUITY_RUN_BROWSER_TEST=0 .venv/bin/python -m pytest -q
```

El wrapper pytest ejecuta las pruebas JS como un caso; no sumar sus casos
individuales al total pytest como si fueran casos pytest independientes.
Las integraciones existentes siguen presentes pero se omiten expresamente para
respetar las restricciones de esta sesión. No ejecutar scripts manuales BD-03/BD-04.

## Matriz RF03 del incremento

| Criterio | Evidencia local / límite |
| --- | --- |
| CA01 | Crear, listar, paginar y reanudar mediante UI; contratos HTTP y DOM probados |
| CA02 | Chat e historial integrados y probados con proveedor simulado; Ollama real aprobado según PO, no repetido aquí |
| CA03 | Presenta preguntas del backend y diferencia fuentes/pendientes; calidad semántica real no reevaluada |
| CA04 | Muestra respuesta parcial/error sin convertir salida inválida en contexto confirmado |
| CA05 | Interfaz manual disponible, timeout/error y recuperación sin duplicación probados; E2E real pendiente |
| CA06 | Edición, nueva versión, resumen, confirmación explícita y recuperación por API |
| CA07 | Edición de confirmado exige nueva versión y confirmación; propuestas antiguas no adoptables; derivados RF04 fuera de alcance |
| CA08 | Mínimos y confirmación controlan acciones; envío incompleto también rechazado por API |
| CA09 | Envío explícito, RECIBIDA consultable y controles de escritura ocultos/deshabilitados |
| CA10 | UUID ajenos rechazados por backend y detalle retirado ante 404; pruebas con dos empresas |

La implementación frontend está entregada, pero el cierre integral de RF03 debe
conservar como pendientes la evidencia de navegador y la revisión visual/asistida.
No se declara ese cierre basándose solo en DOM simulado o en cifras históricas.

## Resultados propios — 19 de noviembre de 2026

- `node tests/frontend_rf03.test.cjs`: **28 aprobadas, 0 fallidas**; DOM/API simulados.
  El primer intento con `node --test` no completó en el sandbox; se utilizó la
  invocación directa empleada por las pruebas JS existentes. Un caso inicial
  comparaba el orden de claves JSON; se corrigió para comparar el contenido.
- Pruebas de HTML/HTTP RF03: **5 aprobadas**, con la advertencia conocida.
- Regresión final: **304 passed, 24 skipped, 1 warning**, 98.51 s, ejecutada
  fuera del sandbox mediante aprobación del entorno. Los interruptores PG,
  Ollama real y navegador se fijaron explícitamente en 0.
- Las 24 omisiones son 16 PostgreSQL previas, 6 PostgreSQL entrevistas, 1 Ollama
  real y 1 nuevo E2E de navegador. Ninguna prueba anterior se editó o eliminó.
- `git diff --check` sin errores; archivos nuevos revisados sin espacios finales.
- Sin escrituras PostgreSQL, inferencias reales, migraciones, instalaciones,
  commits, despliegues ni cambios RF04. Los archivos no versionados ajenos se preservaron.

## Ajuste funcional Bloque 1 — 20 de noviembre de 2026

Se conserva el trabajo previo sin commit. Rama `feature/rf03-entrevista-ia`, HEAD
`2bc27019b3db18788ff09105c95202ac89b0a0e0`. No se cambian tablas, migraciones,
estados, autenticación ni reglas de confirmación.

### Navegación y formulario

En `/access`, `access.js` revela todo `account-content` tras `GET /auth/me`;
no hay una regla CSS ni condición JS que oculte exclusivamente `show-requests`.
El enlace era texto ordinario entre dos botones de ancho completo. Se conserva
un único enlace y se aplica `primary-button`, dentro de un `nav` etiquetado;
«Mi empresa» conserva su botón y comportamiento. `/access` ahora usa `no-store`.
El prototipo independiente `docs/js/prototype.js` contiene «Mi empresa» y no
«Mis solicitudes»; no representa la sesión autenticada de FastAPI. Sin la URL de
la pantalla observada ni reproducción en navegador no se atribuye la ausencia
reportada a una causa visual demostrada o a caché. Esa verificación sigue pendiente.

El contexto ocupa el primer lugar, con los tres mínimos visibles y los cuatro
opcionales en `details`. Cada campo tiene pregunta y ejemplo mediante
`aria-describedby`, sin valor inicial. **Los ejemplos cotidianos incorporados son
provisionales**: no se localizó en el repositorio la matriz con los siete ejemplos
aprobados. Se solicitó su ubicación/texto; falta comprobar coincidencia editorial.
Las ayudas no se leen al construir el payload ni se envían al proveedor.

«Guardar borrador» conserva el PUT versionado. «Analizar con IA» guarda antes la
edición pendiente y usa su revisión resultante en el POST de mensajes; si falla o
queda incierto el guardado no se invoca el LLM. El mensaje de análisis solicita leer
el contexto guardado, sin duplicarlo como texto de chat. Las aclaraciones opcionales
siguen el mismo paso de guardado. La conversación y propuestas quedan dentro del
mismo espacio de contexto; se mantienen revisión humana, guardado, confirmación y
envío explícitos. Los errores y reintentos reutilizan el historial y operación del
Bloque 2; no se guarda ni confirma un candidato automáticamente.

### Prompt, configuración y contratos

No cambian endpoints ni DTO HTTP. Se reutilizan PUT `/context` y POST `/messages`
en secuencia, con CAS e idempotencia existentes. El guardado y la inferencia no son
una única transacción: el contexto queda persistido aunque falle la IA.

`SolicitudService.contexto_empresa(usuario_id)` devuelve únicamente sector y ciudad
obtenidos del repositorio empresarial, usando el usuario autenticado. No incorpora
NIT, nombre, correo, credenciales ni UUID empresariales al prompt. El contenido libre
que escriba el usuario sigue siendo su declaración; no se añade un detector general
de datos personales. `EntrevistaService` incorpora esos datos permitidos, la vista
acotada del contexto vigente, pendientes y mensajes recientes. Prompt versionado
`rf03-entrevista-v2`. Se conserva `LLMProvider.generar`.

Configuración comprobada en el entorno de esta ejecución: `OLLAMA_NUM_CTX=4096`,
`OLLAMA_NUM_PREDICT=384`, `OLLAMA_TIMEOUT_SECONDS=300`, `OLLAMA_MODEL=gemma3:1b`,
`OLLAMA_MAX_CONCURRENT=1`. Todos siguen siendo configurables. El límite de historial
no aumenta: hasta 12 mensajes / 6000 caracteres, sujeto al presupuesto menor.

El presupuesto descuenta salida, esquema JSON y 256 unidades de reserva para chat
y recuperación. Se estima conservadoramente un token por byte UTF-8. No sustituye
el tokenizador real del modelo. Se reserva el mensaje más reciente y se acota la
vista del contexto a hasta 200 caracteres por campo, reduciéndola si hace falta;
`campos_truncados` indica qué valores se abreviaron. Los datos persistidos quedan
completos. Si ni el contexto mínimo y el mensaje reciente caben, la operación queda
en ERROR controlado sin llamar al proveedor ni perder los datos. Configuraciones
muy pequeñas o aclaraciones extensas pueden alcanzar ese límite.

### Archivos de este ajuste y verificación

Modificados respecto al estado inicial de la sesión:

- `app/templates/access.html`, `app/static/css/company.css`, `app/main.py`.
- `app/templates/requests.html`, `app/static/css/requests.css`, `app/static/js/requests.js`.
- `app/core/request_service.py`, `app/core/interview_service.py`, `app/core/interview_models.py`.
- `app/infrastructure/ollama.py`.
- `tests/frontend_rf03.test.cjs`, `tests/test_frontend_rf03.py`,
  `tests/test_interview_service.py`, `tests/test_ollama.py`.
- Este documento (se conserva el contenido previo del Bloque 3).

Resultados propios:

- `node tests/frontend_rf03.test.cjs`: **30 aprobadas**.
- Regresión habitual con memory y todos los interruptores externos en 0:
  **306 passed, 24 skipped, 1 warning**, 102.64 s. TestClient se bloqueó en el
  sandbox y se interrumpió; la ejecución completa usó el mecanismo de aprobación
  del entorno. Las omisiones son 22 PostgreSQL, 1 Ollama real y 1 navegador.
- Después de iniciar la regresión se añadieron tres comprobaciones adicionales
  (ayudas/navegación HTML, datos empresariales sensibles y presupuesto insuficiente).
  Ejecución focalizada final de servicio, adaptador y estructura HTML:
  **48 passed, 1 warning**, 4.66 s. Se solapa con la regresión: no sumar conteos.
- Advertencia conocida Starlette TestClient/httpx. `git diff --check`, sintaxis JS
  y compilación Python: correctas.
- Sin PostgreSQL con escrituras, Ollama real, navegador, migraciones, instalaciones,
  commits ni rediseño visual general. Se preservaron los archivos ajenos.

Pendientes: cotejo de ejemplos contra matriz aprobada; reproducción de la pantalla
observada por URL y comprobación visual/asistida de navegación. La calidad de la
respuesta con `gemma3:1b` y 384 tokens de salida requiere una prueba real autorizada;
el esquema puede seguir produciendo salida parcial y el fallback permanece activo.

## Bloque 2 — UX/UI corporativo — 20 de noviembre de 2026

Rama y HEAD conservados: `feature/rf03-entrevista-ia`,
`2bc27019b3db18788ff09105c95202ac89b0a0e0`. Se preservaron los cambios del ajuste
funcional anterior y los archivos ajenos. No se hicieron commits ni push.

### Archivos y componentes reutilizados

Solo se editaron durante este bloque:

- `app/templates/requests.html`.
- `app/static/css/requests.css`.
- `app/static/js/requests.js`.
- `tests/frontend_rf03.test.cjs`.
- `tests/test_frontend_rf03.py`.
- `tests/test_rf03_browser.py`.
- Este documento.

RF03 carga las hojas existentes `base.css` y `login.css`, sin modificarlas.
Reutiliza el logotipo HTML de `access.html` (C verde, punto naranja y nombre
ContinuitY), `brand`, `brand-caption`, `eyebrow`, `primary-button`, `site-header`,
`site-footer`, tipografía del sistema y variables corporativas. Conserva verde
`#168448`, naranja `#c34e13`, texto `#202c35` y azul `#244b69`; emplea bordes
`#dbe5df`, radios de 12/13/18 px y sombra del botón principal existentes.

### Organización y accesibilidad

Siete secciones: Tu solicitud; Cuéntanos qué necesitas; Cuéntanos un poco más
(opcional); Analizar con IA; Revisa tu información; Confirma y envía; Historial.
La creación y reanudación tienen títulos distintos; la solicitud abierta muestra
su título y estado explicado. Se retira la revisión numérica de la vista principal.

Las tres preguntas principales y sus ejemplos se ajustan al texto indicado por el
usuario en este bloque, sustituyendo las ayudas provisionales del ajuste anterior.
Los cuatro opcionales tienen ejemplos cotidianos y permanecen dentro de `details`.
Todas las ayudas usan `aria-describedby` y ningún campo tiene respuesta inicial.
Los ejemplos no participan en la construcción del payload.

Existe un único formulario empresarial, `context-form`, además del formulario de
creación de solicitud. El antiguo `chat-form` se conserva como ID de un `div`
etiquetado, no un segundo formulario. La aclaración se envía con un botón explícito
y validación del textarea; conserva el flujo previo de guardado y análisis. El botón
Guardar borrador usa `form="context-form"` desde la sección de confirmación.
No cambian rutas, cuerpos HTTP, persistencia, CAS, reintentos ni reglas de negocio.

DECLARADO, INFERIDO y PENDIENTE se mantienen como datos internos; la interfaz usa
«Información que nos compartiste», «Sugerencia de la IA, pendiente de revisión» y
«Todavía no tenemos esta información». Las propuestas no reemplazan campos
ocupados. Al adoptar una sugerencia opcional se abre su sección antes de enfocar
el campo. Los errores llevan el foco al aviso accesible. Guardar, confirmar y enviar
se presentan separados, con la aclaración de que guardar no envía.

Los botones tienen al menos 52 px, el texto auxiliar 16 px y se mantiene foco
visible, reducción de movimiento y navegación nativa de `details`. Los controles
se apilan en móvil, las columnas usan `minmax(0, 1fr)` y los textos largos pueden
partirse; no se oculta el desbordamiento global para simular ausencia de problemas.
La vista RECIBIDA conserva resumen, conversación, sugerencias e historial, con los
controles de escritura ocultos o deshabilitados según el comportamiento previo.

Contrastes calculados (no equivalen a auditoría de accesibilidad): blanco/naranja
4.75:1, blanco/verde 4.74:1, texto auxiliar/blanco 5.56:1 y azul/blanco 9.19:1.

### Verificación y límites

- `node tests/frontend_rf03.test.cjs`: **31 aprobadas, 0 fallidas**. Incluye
  apertura/foco de sugerencia opcional y conservación de respuestas declaradas.
- Regresión habitual: **309 passed, 24 skipped, 1 warning**, 110.74 s. Memory,
  PostgreSQL/Ollama real/navegador expresamente deshabilitados. Las 24 omisiones
  son 22 PostgreSQL, 1 Ollama real y 1 navegador. El wrapper de JavaScript cuenta
  como un caso pytest; no sumar ambos conteos.
- Comprobación focalizada final HTML/ayudas/JavaScript: **3 passed, 1 warning**,
  3.52 s; se solapa con la regresión. Verifica los únicos dos formularios, asociación
  externa de Guardar, ejemplos accesibles, identidad compartida y JS actualizado.
- TestClient se bloqueó en el sandbox; el intento frontend terminó por timeout de
  20 s. La regresión completa utilizó el mecanismo de aprobación fuera del sandbox.
  La advertencia es la deprecación conocida Starlette TestClient/httpx.
- `git diff --check`, sintaxis JavaScript y compilación de las pruebas Python:
  correctas. Comparación SHA-256 con el inicio de este bloque: sin modificaciones
  en dominio, API, infraestructura, migraciones, `main.py` ni `access.html`.

No se encontraron Playwright, Selenium ni navegador disponibles; no se instalaron.
No se generaron capturas ni se acredita una comprobación real de layout, teclado,
lector de pantalla o móvil. La prueba E2E existente se actualizó para analizar desde
los siete campos, desplegar/cerrar opcionales mediante Enter, preservar valores,
impedir sobrescritura IA, guardar con el botón asociado, reanudar, confirmar, enviar
y revisar RECIBIDA. Incluye comprobaciones de ancho a 320/390/768/1280 px; permanece
pendiente de ejecución en un entorno con navegador. Las evidencias HTTP y DOM
simulado no sustituyen esa revisión visual/asistida ni pruebas con usuarios.

Sin cambios de backend, configuración Ollama, dependencias, autenticación o BD;
sin llamadas reales al modelo, escrituras PostgreSQL, migraciones ni otros bloques.

## Consolidación para publicación — 8 de diciembre de 2026

### Decisión de alcance y estado

RF01 y RF02 constituyen el alcance académico principal. RF03 se conserva como
incremento evolutivo del producto, sin declararlo completamente validado. Esta
consolidación conserva el código pendiente: no añade funcionalidades, refactoriza,
implementa RF04 ni modifica el modelo, prompt o configuración Ollama existentes.
Los cambios de prompt/configuración presentes respecto a HEAD pertenecen al trabajo
anterior que se propone publicar, no a una optimización realizada en esta sesión.

Base comprobada: `feature/rf03-entrevista-ia`, HEAD `2bc2701`, sin upstream;
`main` local `5b5e92e`, referencia local `origin/main` `75cb6f0`. Antes de esta
consolidación había 14 archivos rastreados modificados y 13 no rastreados. No se
actualizaron referencias remotas; esta base no certifica el estado actual de GitHub.

El incremento pendiente integra la interfaz de solicitudes con el backend,
aceptación explícita de propuestas, edición y guardado versionados, confirmación
y envío; conserva orientación textual sin convertirla en datos confirmados.
Incluye lectura coherente de revisión, mensajes y operaciones en memoria y un
contrato PostgreSQL de lectura repetible, probado con dobles, no con una base real.
Psycopg queda declarado en `pyproject.toml`, coherente con los adaptadores existentes.

### Límites de la entrega

- Infraestructura PostgreSQL, túneles y servidor Ollama: disponibilidad y
  persistencia reales no verificadas en esta consolidación; no se ejecutan migraciones.
- Latencia: el proveedor mantiene timeout de 300 segundos; puede existir un segundo
  intento de recuperación de JSON. No hay medición actual de tiempos ni garantía
  de respuesta rápida; la interfaz carece de un timeout propio menor.
- Pertinencia y lenguaje: no se certifica calidad semántica, redacción, exactitud
  ni completitud del JSON de `gemma3:1b`; no se optimizan para esta entrega.
- Las sugerencias requieren revisión, aceptación y guardado humanos. Las pruebas
  simuladas de aclaraciones no acreditan resolver todos los casos del modelo real.
- Navegador real RF03, layout móvil, teclado y accesibilidad asistida siguen
  pendientes. El E2E optativo permanece disponible y deshabilitado en esta corrida.
- Los resultados previos de este documento y del informe de transferencia son
  históricos. No se sustituyen ni se suman con los de esta consolidación.

### Selección explícita de archivos y commits propuestos

No se preparó el índice ni se ejecutaron commits o push. Se proponen dos commits:

1. `feat(rf03): consolidar interfaz de solicitudes y revision de propuestas`

   Archivos existentes modificados:
   `app/core/interview_models.py`, `app/core/interview_service.py`,
   `app/core/request_service.py`, `app/infrastructure/memory_interviews.py`,
   `app/infrastructure/ollama.py`, `app/infrastructure/postgres_interviews.py`,
   `app/main.py`, `app/static/css/company.css`, `app/templates/access.html`,
   `pyproject.toml`, `tests/test_interview_postgres_contract.py`,
   `tests/test_interview_service.py`, `tests/test_ollama.py`, `tests/test_ollama_live.py`.

   Archivos nuevos del producto y sus pruebas:
   `app/static/css/requests.css`, `app/static/js/requests.js`,
   `app/templates/requests.html`, `tests/frontend_rf03.test.cjs`,
   `tests/test_frontend_rf03.py`, `tests/test_rf03_browser.py`.

2. `docs(rf03): registrar validacion y alcance de publicacion`

   `.gitignore` y `docs/requirements/rf03-bloque3.md`.

Se excluyen sin eliminar archivos:

| Archivo o directorio | Motivo |
| --- | --- |
| `referencia/` | Copia histórica de composición BD05 y sugerencia de gitignore; no son código vigente |
| `test_postgres.py` | Script manual con petición de contraseña y conexión PostgreSQL al ejecutarse/importarse; ajeno a la suite controlada |
| `reports/` | Solo contiene `.gitkeep` vacío; no aporta resultados |
| `*:Zone.Identifier` | Metadatos de Windows |
| `ContinuitY_Informe_Transferencia_Tecnica_2026-11-20.md` | Antecedente local con datos operativos y afirmaciones parcialmente superadas; se conserva sin publicar en este lote |

Las primeras cuatro exclusiones se añadieron a `.gitignore`. El informe de
transferencia permanece visible como no rastreado; no se añade ninguna regla que
impida seleccionarlo en una revisión futura. Secretos, entornos y cookies siguen
excluidos por las reglas existentes. Una búsqueda acotada en los archivos candidatos
de claves privadas, formatos de tokens y URLs con credenciales solo encontró una URL
sintética de rechazo en `tests/test_ollama.py`; no equivale a certificar el historial
completo del repositorio como libre de secretos.

### Publicación posterior a aprobación humana

Preparar cada commit mediante `git add --` con la lista explícita anterior, revisar
`git diff --cached --stat` y `git diff --cached --check`, y crear los dos commits.
Antes de publicar, comprobar que `git branch --show-current` devuelve
`feature/rf03-entrevista-ia` y verificar el destino remoto sin mostrar credenciales.

```bash
git push --set-upstream origin feature/rf03-entrevista-ia
git branch -vv
```

Si el remoto rechaza el push por divergencia, detenerse y revisar su historia;
no usar force push ni fusionar automáticamente. No se modifica `main` ni GitHub
Pages como parte de esta publicación. Publicar la rama también publica sus tres
commits anteriores respecto de la referencia local `origin/main`.

### Resultados actuales de la consolidación

Entorno reutilizado, sin instalar dependencias: Python 3.12.3, pytest 9.2.0,
FastAPI 0.162.0, Starlette 1.10.0, httpx 0.28.1, Psycopg 3.3.6,
AnyIO 4.15.1 y Node v26.13.0.

| Comprobación | Aprobadas | Fallidas | Omitidas | Advertencias |
| --- | ---: | ---: | ---: | ---: |
| Regresión `tests/`, 347 casos recolectados | 323 | 0 | 24 | 1 |
| `node tests/frontend_rf03.test.cjs` | 43 | 0 | 0 | 0 reportadas |

La regresión terminó con código 0 en 117.95 segundos. El wrapper JavaScript
cuenta como un caso pytest: no sumar 43 a 323. Las 24 omisiones corresponden a
22 pruebas PostgreSQL (8 empresas, 8 solicitudes y 6 entrevistas), una de Ollama
real y una de navegador. La advertencia es `StarletteDeprecationWarning` por
TestClient/httpx; no se modifican dependencias para resolverla en este cierre.

Se ejecutó con entorno vacío mediante `env -i`, conservando únicamente PATH,
idioma y las variables explícitas siguientes; no se heredaron credenciales ni
configuraciones de conexiones. Comando reproducible desde la raíz:

```bash
env -i PATH="$PATH" LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 \
  CONTINUITY_STORAGE=memory CONTINUITY_ENV=production \
  CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=0 \
  CONTINUITY_RUN_INTERVIEW_PG_TESTS=0 CONTINUITY_RUN_OLLAMA_TEST=0 \
  CONTINUITY_RUN_BROWSER_TEST=0 \
  timeout 180s .venv/bin/python -m pytest -ra -p no:cacheprovider \
  --basetemp=/tmp/continuity-rf03-consolidacion-20261208-reintento
```

El primer intento restringido recolectó 347 casos y quedó detenido al iniciar
TestClient; finalizó por timeout con código 124, sin resultado de regresión.
El resultado de la tabla corresponde exclusivamente a la repetición autorizada
fuera del sandbox con las mismas restricciones funcionales. No se ejecutaron
los scripts manuales BD03/BD04 ni `test_postgres.py`, migraciones, conexiones
reales, servicios de navegador o inferencias Ollama.

`node --check` sobre el script de interfaz y su suite, `git diff --check` y la
comprobación de exclusiones con `git check-ignore` terminaron correctamente.
Solo se modificaron durante esta consolidación `.gitignore` y este documento.
Commits, push y configuración del upstream quedan pendientes de aprobación humana.
