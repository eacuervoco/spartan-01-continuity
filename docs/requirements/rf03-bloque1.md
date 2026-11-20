# RF03 — Bloque 1: solicitudes y contexto manual

Implementación de API y persistencia; sin frontend, LLM ni diagnóstico RF04.
Guía rectora: [V4.1](ContinuitY_Guia_Maestra_RF01_RF07_V4_1.md).

## Contrato HTTP

Sesión existente `continuity_session`, conservando `Path=/auth`. Toda escritura
requiere origen válido y `X-CSRF-Token` obtenido de `GET /auth/csrf`.
La empresa se resuelve en backend desde el usuario; los DTO rechazan campos extra.

| Método y ruta | Cuerpo / resultado |
| --- | --- |
| `POST /auth/requests` | `{"titulo":"Necesidad empresarial"}`; 201 con solicitud BORRADOR y entrevista |
| `GET /auth/requests?limite=20&offset=0` | Resúmenes propios; límite de 1 a 100 |
| `GET /auth/requests/{id}` | Solicitud, entrevista, todas las versiones y eventos |
| `PUT /auth/requests/{id}/context` | `{"revision":1,"datos":{"actividad_proceso":"Atención","problema":"Casos perdidos","objetivo":"Trazabilidad"}}` |
| `POST /auth/requests/{id}/confirm` | `{"revision":2,"version":1}` |
| `POST /auth/requests/{id}/submit` | `{"revision":3}`; RECIBIDA si la versión actual está completa y confirmada |

Cada respuesta detallada contiene `revision`, `contexto_actual`, `contextos` y
`eventos`. Usar siempre la revisión de la última consulta/respuesta. PUT reemplaza
el contexto completo y crea una versión nueva: los campos omitidos quedan pendientes.
Los valores se recortan en extremos; cadenas vacías equivalen a `null`.
Cada campo admite 4000 caracteres. Título obligatorio, máximo 150 caracteres.

Mínimos para confirmar y enviar: `actividad_proceso`, `problema`, `objetivo`.
Opcionales: `impacto`, `restricciones`, `recursos`, `presupuesto`.
No se interpreta presupuesto desconocido como cero. Los valores manuales son
DECLARADO y los ausentes PENDIENTE, con origen MANUAL y autor/fecha; no se producen
inferencias en este bloque.

401: sesión inválida. 403: origen/CSRF inválido. 404 uniforme: UUID ausente o de
otra empresa. 409: falta empresa, revisión/versión antigua o estado incompatible.
422: entrada inválida, mínimos ausentes o contexto sin confirmar al enviar.
500: fallo interno controlado, sin reflejar datos de entrada ni detalles de BD.

## Versiones, estados y concurrencia

Solicitud BORRADOR → RECIBIDA. Una solicitud recibida queda de solo lectura;
reabrirla requiere una decisión posterior sobre estados, fuera de este bloque.
Contexto BORRADOR → CONFIRMADO mediante acción explícita. Cada edición anterior
al envío crea otra versión BORRADOR; no altera contenido ni confirmación históricos.
Una confirmación repetida devuelve 409. El envío repetido devuelve 409.

`contexto_actual` siempre es la última versión. Una confirmación histórica no
habilita el envío si existe otra versión actual sin confirmar. Los derivados
futuros deberán referenciar su UUID y validar que siga siendo la versión actual
confirmada; no se crean tablas ni servicios RF04 para simular invalidación.

La revisión de solicitud aumenta por cada escritura y evento. Memory compara y
publica el agregado inmutable bajo RLock. PostgreSQL ejecuta UPDATE condicional
por id, empresa y revisión (CAS), luego el delta de contexto y el evento dentro
de una misma transacción. Una carrera perdedora responde 409. Fallos posteriores
revierten también la modificación de la raíz. No hay transacciones abiertas
entre solicitudes HTTP. Las lecturas PostgreSQL usan snapshot REPEATABLE READ
para no mezclar raíz, versiones y eventos de revisiones diferentes.

No hay idempotencia de creación: ante una respuesta perdida, consultar el listado
antes de repetir POST. Las demás mutaciones con revisión antigua no se duplican.

## Archivos y responsabilidades

- `app/core/request_models.py`: Solicitud, Entrevista, ContextoVersion,
  DatosContexto, EventoSolicitud, estados y reglas.
- `app/core/request_service.py`: casos de uso y empresa desde usuario confiable.
- `app/core/request_repositories.py`: contrato atómico del agregado.
- `app/infrastructure/memory_requests.py`: adaptador memory, sin persistencia tras reinicio.
- `app/infrastructure/postgres_requests.py`: SQL parametrizado y transacciones Psycopg.
- `app/api/requests.py`: seis endpoints, DTO estrictos, seguridad y errores públicos.
- `app/main.py`: única modificación compartida, para composición y router RF03.
- `database/005_solicitudes_entrevistas.sql`: cuatro tablas, índices, FK,
  restricciones y permisos mínimos; sin Mensaje todavía.
- `tests/test_requests_service.py`, `test_requests_api.py`,
  `test_request_repositories.py`, `test_postgres_requests.py`: evidencia automatizable.

No cambian las reglas, rutas ni pruebas RF01/RF02. Se utiliza el Psycopg ya
requerido por el backend; no se agregan dependencias. Su declaración ausente en
`pyproject.toml` es una limitación previa para instalaciones limpias.

## Trazabilidad y límites

| Criterio | Alcance de este bloque |
| --- | --- |
| CA01 | Crear BORRADOR, empresa desde sesión, UUID, entrevista, listado y reanudación API |
| CA06 | Edición manual, confirmación con actor/fecha e historial recuperable |
| CA07 | Nueva versión sin confirmar y conservación histórica; derivados RF04 futuros fuera de alcance |
| CA08 | Confirmación y envío bloqueados por mínimos/versiones no vigentes |
| CA09 | RECIBIDA y evento persistidos en una transacción |
| CA10 | Todas las rutas por UUID verifican empresa, incluidos contexto e historial |
| CA02–CA05 | Pendientes del bloque LLM; no se declara entrevista real ni fallback frontend |

Las pruebas locales usan memory, dobles y TestClient. Los dobles PostgreSQL
comprueban parámetros, CAS, reconstrucción y salida transaccional ante fallos;
no demuestran que PostgreSQL real haya aplicado constraints, permisos o rollback.
Las pruebas JS previas usan DOM simulado, no acreditan E2E de navegador.

## Verificación local sin PostgreSQL

```bash
CONTINUITY_STORAGE=memory CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=0 .venv/bin/python -m pytest -q
```

No ejecutar los scripts manuales BD-03/BD-04 como parte de esta comprobación.
Si TestClient queda bloqueado por el sandbox, repetir mediante el mecanismo de
aprobación del entorno, conservando ambos interruptores PostgreSQL en 0.

## Validación PostgreSQL posterior: requiere autorización

1. Obtener aprobación explícita del destino y las escrituras. Verificar el túnel,
   `current_database()` y `current_user` sin imprimir credenciales. Destino de
   pruebas previsto: `127.0.0.1:15432`, `continuity_rf01_test`, `continuity_app`.
2. Revisar 005, confirmar que 001/003/004 están aplicadas y ejecutar 005
   manualmente con el migrador autorizado en esa BD de pruebas. FastAPI no migra.
   El script no es reejecutable sobre tablas ya creadas: no repetir a ciegas.
3. El rol de aplicación necesita SELECT/INSERT en las cuatro tablas, UPDATE
   limitado a estado/revisión/fecha de solicitud y metadatos de confirmación.
   No se otorga DELETE ni UPDATE del contenido de contexto o eventos.
4. Configurar `CONTINUITY_TEST_DB_HOST`, `PORT`, `NAME`, `USER`, `PASSWORD` por el
   mecanismo seguro existente. No pegar contraseñas ni DSN en chat o documentación.
5. Solo después de autorizar las escrituras, ejecutar:

```bash
CONTINUITY_STORAGE=memory CONTINUITY_RUN_COMPANY_PG_TESTS=0 CONTINUITY_RUN_REQUEST_PG_TESTS=1 .venv/bin/python -m pytest -q tests/test_postgres_requests.py
```

La fixture comprueba host, puerto, BD, rol real y existencia de las tablas antes
de escribir. La suite verifica persistencia tras reconexión/recreación de app,
versiones, envío, aislamiento, CAS concurrente, rollback tardío, FK/CHECK y permisos.
Deja registros sintéticos con UUID únicos; no limpia ni ejecuta migraciones.
La limpieza administrativa requiere autorización separada.

Si falla una validación, no desplegar ni aplicar DROP de forma automática.
Tras un rollback de código, pueden conservarse las tablas RF03 sin uso; una
reversión SQL destructiva requiere revisión y autorización independientes.

## Evidencia de esta implementación — 19 de noviembre de 2026

- Pruebas locales específicas RF03: **98 passed, 1 warning**, 49.03 s.
- Regresión completa con los dos interruptores PostgreSQL en 0:
  **229 passed, 16 skipped, 1 warning**, 89.16 s. Las omisiones son las ocho
  pruebas RF02 PostgreSQL y las ocho nuevas RF03 PostgreSQL.
- Advertencia conocida: deprecación de Starlette TestClient al usar httpx.
- La ejecución de TestClient dentro del sandbox quedó bloqueada y se interrumpió;
  las ejecuciones completas se realizaron fuera del sandbox mediante aprobación
  del entorno, manteniendo memory y PostgreSQL deshabilitado.
- El primer intento RF03 falló por correos sintéticos `.test` rechazados por la
  validación existente; se corrigieron a `.com` antes de la ejecución satisfactoria.
- `git diff --check`: sin errores. Los archivos nuevos también se revisaron
  para detectar espacios finales.
- No se ejecutaron migraciones, escrituras PostgreSQL, scripts manuales BD-03/BD-04,
  instalación de dependencias ni commits. No se acredita persistencia real en BD
  hasta ejecutar la validación autorizada descrita arriba.
