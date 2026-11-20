# RF03 — Bloque 2: entrevista Ollama

Incremento backend sobre el Bloque 1. No incluye frontend, diagnóstico RF04 ni
migraciones automáticas. Baseline del Product Owner: 245 aprobadas, PostgreSQL
RF01/RF02/RF03 validado y 005 aplicada en `continuity_rf01_test`; es evidencia
reportada, no una ejecución de esta sesión.

## Arquitectura y archivos

- `app/core/interview_models.py`: Mensaje, OperacionEntrevista, límites,
  esquema SalidaEntrevista, contrato LLMProvider y reglas de reserva/finalización.
- `app/core/interview_service.py`: persistir primero, inferencia, validación,
  recuperación acotada y propuesta provisional; prompt versionado en código.
- `app/infrastructure/ollama.py`: HTTP estándar de Python, sin SDK adicional.
- `app/infrastructure/memory_interviews.py`: mensajes/operaciones bajo el mismo
  bloqueo del agregado Solicitud; no persiste tras reiniciar el proceso.
- `app/infrastructure/postgres_interviews.py`: SQL parametrizado y transacciones
  cortas, bloqueo de raíz por empresa, sin conexión abierta durante la inferencia.
- `app/api/requests.py`: dos endpoints adicionales y errores acotados.
- `app/main.py`: composición; no abre conexiones ni infiere al crear la app.
- `database/006_mensajes_entrevista.sql`: preparación explícita, no ejecutada.
- Nuevas pruebas: `test_interview_service.py`, `test_interview_api.py`,
  `test_interview_postgres_contract.py`, `test_ollama.py`,
  `test_interview_postgres.py`, `test_ollama_live.py`.

No se alteran RF01/RF02, la migración 005 ni las pruebas previas. No se instalan
paquetes/modelos ni se modifica SSH. El uso de Psycopg y su falta de declaración
en pyproject.toml siguen siendo una condición previa del repositorio.

## Contrato sustituible del proveedor

`LLMProvider.generar(tuple[ChatMessage, ...], esquema: dict) -> GeneracionLLM`
produce texto y modelo. Los fallos se traducen a FalloLLM con TIMEOUT,
NO_DISPONIBLE o RESPUESTA_INVALIDA; nunca se transmite el error crudo del servidor.
No hay métodos para aprobar, confirmar, ejecutar herramientas ni cambiar permisos.

Ollama utiliza POST `/api/chat`, `stream: false`, `format` con JSON Schema y
`options` con temperatura, contexto y tokens. Referencia primaria:
[API oficial de Ollama](https://github.com/ollama/ollama/blob/main/docs/api.md).
No se hace pull de modelos ni se llama al proveedor en pruebas habituales.

Valores iniciales:

| Variable | Valor predeterminado |
| --- | --- |
| OLLAMA_BASE_URL | http://127.0.0.1:11435 |
| OLLAMA_MODEL | gemma3:1b |
| OLLAMA_TIMEOUT_SECONDS | 300 |
| OLLAMA_NUM_CTX | 2048 |
| OLLAMA_NUM_PREDICT | 256 |
| OLLAMA_MAX_INPUT_CHARS | 2000 |
| OLLAMA_MAX_HISTORY_MESSAGES | 12 |
| OLLAMA_MAX_HISTORY_CHARS | 6000 |
| OLLAMA_MAX_TURNS | 30 |
| OLLAMA_MAX_ATTEMPTS | 2 |
| OLLAMA_MAX_CONCURRENT | 1 |

Temperatura fija inicial: 0.2. Un intento puede hacer dos llamadas HTTP: generación
y una recuperación si el esquema falla. Cada llamada admite hasta 300 segundos;
una operación con recuperación puede tardar cerca de 600 segundos. No se corta
la inferencia por un umbral menor. Ajustar timeout del cliente/proxy cuando se
incorpore frontend. Los límites por caracteres no equivalen a tokens; con 2048
el proveedor puede truncar historia. Se envía la cola reciente y un resumen de
campos manuales conocidos (hasta 200 caracteres por campo), sin exigir recursos
ni presupuesto. El historial persistido no se recorta.

La capacidad simultánea es por proceso. Para el equipo de 8 GB, comenzar con un
worker y una operación simultánea. La BD también impide dos operaciones activas
en la misma entrevista, incluso entre workers. No hay colas ni coordinador global.

## API

Se conservan sesión, Path=/auth, autorización empresarial, origen y CSRF.

POST `/auth/requests/{id}/messages`:

```json
{
  "revision": 1,
  "operacion_id": "UUID_GENERADO_POR_EL_CLIENTE",
  "contenido": "Atendemos soporte y perdemos solicitudes de clientes."
}
```

`revision` es la revisión actual de la solicitud. El primer envío aceptado
incrementa esa revisión, registra evento MENSAJE_CLIENTE y almacena el mensaje.
Se confirma esa transacción antes de invocar el proveedor. La respuesta incluye
estado de operación, revisión reservada, intentos, error acotado, modelo, versión
de prompt y resultado provisional. No expone el token interno de ejecución.

GET `/auth/requests/{id}/messages` devuelve revisión, mensajes ordenados por
secuencia, operaciones y `formulario_manual_disponible: true`.
Cada mensaje tiene UUID, entrevista, operación, emisor, contenido, fecha y secuencia.
Las fechas se generan con zona UTC; PostgreSQL almacena TIMESTAMPTZ.

| Resultado | HTTP y comportamiento |
| --- | --- |
| COMPLETADA | 200; JSON válido, mensaje IA y propuesta provisional persistidos |
| SOLO_TEXTO | 200 parcial explícito; texto conversacional recuperable, resultado nulo y código de error; revisar manualmente |
| ERROR / TIMEOUT | 504; cliente conservado, sin respuesta inventada |
| ERROR / otro fallo | 502; cliente conservado, reintento acotado |
| DESACTUALIZADA | 409; no se aplica propuesta sobre una revisión distinta; texto recuperado puede conservarse |
| Operación en curso / revisión inválida | 409; no duplica mensajes |
| Capacidad agotada | 429 y Retry-After: 5, antes de aceptar un mensaje nuevo |
| Entrada / límite de turnos inválidos | 422; permite continuar por contexto manual |

Sesión inválida 401; origen/CSRF 403; UUID ausente/ajeno 404 uniforme.
Las solicitudes RECIBIDA permanecen de solo lectura para nuevos mensajes.

## Propuesta estructurada y procedencia

La salida tiene `respuesta`, `pregunta`, `contexto_candidato` y `pendientes`.
Ejemplo de afirmación:

```json
{
  "valor": "Se pierden casos",
  "tipo": "DECLARADO",
  "fuente": "UUID_DE_MENSAJE_CLIENTE",
  "cita": "Se pierden casos"
}
```

El backend solo mantiene DECLARADO si la fuente es un mensaje CLIENTE real y
la cita literal contiene el valor y está presente en ese mensaje. En otro caso
rebaja la afirmación a INFERIDO y elimina la referencia no comprobada. Esto
comprueba procedencia textual, no verdad objetiva ni pertinencia semántica.
Los campos ausentes permanecen PENDIENTES. Se recalculan pendientes y la siguiente
aclaración sobre huecos reales, evitando preguntar por campos manuales conocidos.
Todas las afirmaciones del modelo requieren revisión humana.

**No se crea ni confirma una ContextoVersion automáticamente.** El candidato
se conserva separado en la operación y no modifica los datos manuales. La
adopción requiere que el cliente revise/edite los valores mediante el PUT de
contexto existente y confirme explícitamente su versión. Al consumir resultados
históricos, comparar `revision_reservada` con la revisión actual: un candidato
antiguo no habilita el envío ni debe sustituir datos actuales por sí solo.

JSON inválido/incompleto admite una sola recuperación por intento. Si sigue
inválido, se conserva únicamente texto recuperable: texto plano o la propiedad
respuesta decodificada de forma segura, incluso si el resto quedó truncado.
No se usa texto arbitrario para completar datos empresariales. No se persiste
la salida cruda corrupta. El frontend futuro deberá mostrar estos textos como
texto, nunca como HTML ejecutable. Ningún prompt sustituye permisos del backend.

## Idempotencia, interrupciones y errores

La clave de idempotencia es (entrevista, operacion_id). Repetir exactamente la
misma operación con la revisión original y contenido normalizado devuelve el
resultado terminal almacenado; no vuelve a inferir ni duplica mensajes. Usar esa
misma clave para reintentar ERROR mientras la revisión reservada siga vigente.
El máximo inicial son dos intentos de operación. Cambiar contenido o revisión
con la misma clave produce 409. Para otro turno, usar UUID nuevo y revisión actual.

Una operación EN_CURSO reserva un token de intento y vence tras 2 * timeout + 30 s.
Si el proceso se interrumpe, consultar el historial y retomar el mismo identificador
tras vencer. Un token anterior no puede guardar una respuesta sobre un intento
retomado. Reservas ajenas vencidas se marcan ERROR al aceptar otro turno. No se
requiere tarea periódica de limpieza. Una revisión cambiada invalida el intento;
puede continuarse manualmente o crear un turno con la nueva revisión.

Al terminar la llamada se bloquea nuevamente la raíz y se comprueban revisión,
estado y token. Una edición/confirmación/envío concurrente hace DESACTUALIZADA la
respuesta y descarta su estructura, conservando texto si existe. La finalización
no incrementa otra vez la revisión de Solicitud: actualiza la operación y el
mensaje IA, sin modificar ContextoVersion ni autorizar estados.

Fallo de BD no se presenta como éxito. Una finalización revertida deja la reserva
recuperable y el mensaje CLIENTE ya confirmado. Los logs contienen estado,
código acotado y latencia, sin mensajes, respuestas crudas, contraseñas o tokens.
No se garantiza exactamente una inferencia tras caídas de proceso: puede repetirse
el cálculo; la unicidad persistente evita duplicar los mensajes publicados.

## Migración PostgreSQL 006 — pendiente de autorización

La migración crea operaciones y mensajes, FK, unicidad de secuencia y de emisor
por operación, índice de operación activa, permisos mínimos y amplía exclusivamente
los CHECK de eventos RF03 para MENSAJE_CLIENTE. No modifica RF01/RF02 ni reescribe 005.

Antes de aplicarla, el migrador debe revisar el destino y verificar los nombres
de constraints generados por 005 (`eventos_solicitud_tipo_check` y
`eventos_solicitud_check1`). Si el esquema real difiere, detenerse y revisar;
no ejecutar DROP alternativos a ciegas. El archivo usa BEGIN/COMMIT y no debe
repetirse sobre tablas ya creadas.

El rol continuity_app obtiene SELECT/INSERT en mensajes y operaciones; UPDATE
solo en metadatos/resultado de operación. No obtiene UPDATE ni DELETE de mensajes.
Las pruebas preparadas dejan filas sintéticas con UUID únicos y no limpian datos.
La limpieza o reversión SQL destructiva requiere otra autorización. Un rollback
de código puede conservar las tablas y CHECK ampliados sin eliminar datos.

## Pruebas reproducibles

Suite habitual, sin conexiones ni escrituras externas:

```bash
CONTINUITY_STORAGE=memory CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=0 CONTINUITY_RUN_INTERVIEW_PG_TESTS=0 CONTINUITY_RUN_OLLAMA_TEST=0 .venv/bin/python -m pytest -q
```

PostgreSQL: obtener aprobación de destino/escrituras, verificar
127.0.0.1:15432 / continuity_rf01_test / continuity_app, aplicar 006 manualmente con
migrador autorizado y configurar de forma segura las variables TEST_DB existentes.
No pegar contraseñas en chats, Markdown ni comandos compartidos. Después:

```bash
CONTINUITY_STORAGE=memory CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=0 CONTINUITY_RUN_INTERVIEW_PG_TESTS=1 CONTINUITY_RUN_OLLAMA_TEST=0 .venv/bin/python -m pytest -q tests/test_interview_postgres.py
```

La fixture comprueba destino/rol y tablas antes de ejecutar escenarios. Demuestra
reconexión, idempotencia, rollback, revisión tardía, competencia entre procesos,
unicidad y permisos con proveedor simulado. Reutiliza las fixtures PostgreSQL del
Bloque 1. No aplica SQL automáticamente.

Ollama real, separado, con datos sintéticos y repositorio memory; no demuestra BD:

```bash
CONTINUITY_STORAGE=memory CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=0 CONTINUITY_RUN_INTERVIEW_PG_TESTS=0 CONTINUITY_RUN_OLLAMA_TEST=1 .venv/bin/python -m pytest -q -s tests/test_ollama_live.py
```

Este test usa http://127.0.0.1:11435, gemma3:1b y timeout de 300 por llamada.
Comprueba una respuesta generada y su persistencia en el repositorio memory,
sin comparar redacción literal. Puede terminar SOLO_TEXTO si el SLM no logra el
esquema. No instala modelos ni modifica el túnel. No se ejecuta por defecto.

## Criterios RF03 y límites

- CA02: mensajes cliente/IA y contrato HTTP cubiertos con dobles; conectividad
  real y persistencia PostgreSQL quedan pendientes de las ejecuciones optativas.
- CA03: aclaraciones según huecos, fuente textual y diferenciación de inferencias
  cubiertas con fixtures; pertinencia del SLM real no acreditada por esos dobles.
- CA04: esquema, una recuperación, texto parcial y rechazo de acciones extra;
  pruebas negativas verifican que no se confirmen datos ni cambien estados.
- CA05: timeout/desconexión preservan cliente y contexto manual disponible por API;
  el formulario visible y E2E de navegador pertenecen al Bloque 3.

No se declara RF03 completo ni integración real verificada sin estas evidencias.

## Evidencia de esta sesión — 19 de noviembre de 2026

- Servicio, adaptador y contrato PG aislado: 45 aprobadas en 0.76 s antes de los
  últimos casos añadidos; sin conexiones externas.
- API de entrevistas con proveedor simulado: 21 aprobadas en 13.29 s.
- Regresión final: **299 passed, 23 skipped, 1 warning**, 93.50 s. Se ejecutó
  fuera del sandbox mediante autorización del entorno, con memory y los cuatro
  interruptores de integración expresamente en 0. No se ejecutaron scripts
  manuales BD-03/BD-04.
- Las 23 omisiones son 16 PostgreSQL previas, 6 PostgreSQL nuevas y 1 Ollama real.
  Las 245 pruebas anteriores siguen presentes y sin cambios; 229 se ejecutaron,
  y 16 requieren escrituras no autorizadas en esta sesión.
- La única advertencia es la deprecación conocida de Starlette TestClient/httpx.
- No se ejecutó 006, ninguna escritura PostgreSQL ni inferencia real. No se
  hicieron commits, instalaciones, cambios SSH, frontend ni RF04.
