# ContinuitY V3.0 — RF01 | Autenticación y persistencia PostgreSQL

**Estado:** MVP RF01 funcional y validado
**Arquitectura:** Monolito modular de tres capas
**Tecnologías:** Python 3.12 · FastAPI · PostgreSQL 17 · Psycopg 3 · HTML5 · CSS3 · JavaScript

## 1. Descripción

ContinuitY es una plataforma de consultoría tecnológica asistida por inteligencia artificial, orientada a identificar oportunidades de optimización y aprovechamiento de infraestructura tecnológica en pequeñas y medianas empresas.

El **RF01 — Registro e inicio de sesión** implementa el acceso inicial a la plataforma, permitiendo crear cuentas, autenticar usuarios, administrar sesiones y consultar el contexto de acceso empresarial.

La solución cuenta con persistencia PostgreSQL, validación de credenciales, protección de sesiones y pruebas automatizadas.

## 2. Arquitectura

Se implementa un **monolito modular de tres capas**, aplicando programación orientada a objetos (POO), separación de responsabilidades y los patrones Repository, Service Layer y Dependency Injection.

```text
app/
├── api/                # Presentación: endpoints HTTP
├── core/               # Dominio, modelos y servicios
├── infrastructure/     # Seguridad y persistencia
├── static/             # CSS y JavaScript
├── templates/          # HTML
└── main.py             # Composición de dependencias

database/
├── 001_schema.sql
├── 002_permisos.sql
└── 003_sesiones_revocacion.sql

tests/                  # Pruebas unitarias y de integración
scripts/                # Validaciones operativas
```

La capa de dominio es independiente de FastAPI y PostgreSQL.

## 3. Funcionalidades implementadas

- Registro de usuarios con persistencia PostgreSQL.
- Normalización y unicidad del correo electrónico.
- Almacenamiento seguro de contraseñas mediante Argon2id.
- Inicio de sesión con tokens opacos.
- Cookies HttpOnly, Secure en producción y SameSite=Lax.
- Protección CSRF para cierre de sesión.
- Control de intentos de autenticación.
- Sesiones con expiración por inactividad de 30 minutos y límite absoluto de 8 horas.
- Invalidación definitiva de sesiones.
- Consulta del contexto del usuario autenticado.
- Control de acceso empresarial con autorización restrictiva por defecto.

**Estados de cuenta:** `ACTIVA`, `NO EXISTE` (resultado de consulta, no persistido).

**Estados de sesión:** `VIGENTE`, `EXPIRADA`.

## 4. Persistencia PostgreSQL

El sistema permite seleccionar el almacenamiento mediante `CONTINUITY_STORAGE`:

| Valor | Descripción |
|---|---|
| `memory` | Repositorios en memoria para pruebas |
| `postgres` | Persistencia real mediante Psycopg 3 |

### Modelo de datos

- `usuarios`: datos de identificación, correo normalizado, estado y rol.
- `credenciales`: hash Argon2id asociado al usuario.
- `sesiones`: digest SHA-256 del token, fechas de actividad, expiración y revocación.

El registro de usuario y credencial es transaccional. PostgreSQL impone restricciones de unicidad e integridad referencial.

La infraestructura PostgreSQL está alojada en SpartanLab y se accede desde WSL mediante un túnel SSH, sin exponer el puerto de la base de datos directamente a la red.

## 5. Instalación

Desde la raíz del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
```

### Ejecución con almacenamiento en memoria

```bash
CONTINUITY_STORAGE=memory \
CONTINUITY_ENV=development \
python -m uvicorn app.main:app --reload
```

### Ejecución con PostgreSQL

Requiere PostgreSQL configurado, el esquema SQL aplicado y el túnel SSH activo.

```bash
export CONTINUITY_STORAGE=postgres
export CONTINUITY_ENV=development

export CONTINUITY_DB_HOST=127.0.0.1
export CONTINUITY_DB_PORT=15432
export CONTINUITY_DB_NAME=continuity_db
export CONTINUITY_DB_USER=continuity_app

read -rs -p "Contraseña PostgreSQL: " CONTINUITY_DB_PASSWORD
echo
export CONTINUITY_DB_PASSWORD

python -m uvicorn app.main:app \
  --host 127.0.0.1 --port 8000
```

`CONTINUITY_ENV=development` se utiliza únicamente para pruebas locales mediante HTTP. Los despliegues reales requieren HTTPS y cookies Secure.

Las migraciones SQL se ejecutan explícitamente, con una cuenta administrativa autorizada. FastAPI no crea tablas durante su arranque.

## 6. Acceso y recorrido funcional

Abrir:

`http://127.0.0.1:8000/login`

**Flujo de validación:**

1. Crear una cuenta desde `/register`.
2. Iniciar sesión desde `/login`.
3. Acceder a `/access` y consultar el contexto.
4. Confirmar el destino `INCORPORACION_EMPRESARIAL`, cuando no existe una membresía autorizada.
5. Obtener el token CSRF y cerrar sesión.
6. Verificar que una sesión invalidada no permite acceder nuevamente.
7. Reiniciar FastAPI y comprobar que el usuario registrado continúa disponible en PostgreSQL.

### Endpoints principales

| Método | Endpoint | Función |
|---|---|---|
| POST | `/auth/register` | Registro de cuenta |
| POST | `/auth/login` | Inicio de sesión |
| GET | `/auth/session` | Consulta de sesión |
| GET | `/auth/me` | Contexto del usuario |
| GET | `/auth/csrf` | Token CSRF |
| POST | `/auth/logout` | Cierre de sesión |

## 7. Pruebas y calidad

### Regresión del backend

```bash
CONTINUITY_STORAGE=memory \
CONTINUITY_ENV=production \
python -m pytest -q
```

**Último resultado validado:**

```text
66 passed, 1 warning in 17.03s
```

La advertencia corresponde a una deprecación de Starlette relacionada con `httpx`.

### Integración PostgreSQL

Las pruebas de integración utilizan la base aislada `continuity_rf01_test`.

```bash
PYTHONPATH=. python tests/test_bd03_integracion.py

PYTHONPATH=. python tests/test_bd04_integracion.py
```

**Resultados verificados:**

- BD-03: registro, persistencia, duplicados, integridad y rollback aprobados.
- BD-04: sesiones, reconexión, actualización de actividad, logout irreversible y expiraciones aprobados.
- BD-05: registro, autenticación y consulta de usuarios desde el frontend con PostgreSQL real.
- BD-06: regresión de 66 pruebas y revisión básica de seguridad aprobadas.

## 8. Seguridad

Se implementan controles básicos y efectivos:

- Contraseñas protegidas mediante Argon2id.
- Consultas SQL parametrizadas.
- Credenciales PostgreSQL mediante variables de entorno.
- Tokens de sesión no almacenados en texto claro en PostgreSQL.
- Protección CSRF y verificación de origen.
- Restricciones de integridad en base de datos.
- Acceso empresarial restrictivo por defecto.
- Exclusión de `.env` y `cookies.txt` mediante `.gitignore`.

## 9. Limitaciones del MVP

- No incluye recuperación de contraseñas, OAuth ni MFA.
- RF02 implementa registro y consulta de una empresa por usuario. Las membresías empresariales siguen sin implementarse.
- No incluye panel empresarial funcional.
- No incorpora agentes autónomos ni integración de inteligencia artificial en RF01.
- No implementa monitoreo continuo ni descubrimiento automático de infraestructura.
- La gestión avanzada de disponibilidad del túnel SSH queda fuera de esta fase.
- La auditoría manual WCAG y las pruebas automatizadas en navegadores reales continúan pendientes.

## 10. Estado y continuidad

**RF01:** registro, autenticación, sesiones y contexto de acceso implementados con persistencia PostgreSQL.

**Próximo paso:** cierre de versionamiento Git y continuación incremental de los requisitos funcionales de ContinuitY.

---

**Proyecto:** ContinuitY V3.0
**Entorno de desarrollo:** SpartanLab
**Principio de ingeniería:** simplicidad, modularidad, seguridad básica efectiva y validación continua.

## 11. Portal académico · Entrega final de Proyecto de Software

El [portal académico](https://eacuervoco.github.io/spartan-01-continuity/) conserva los prototipos RF01/RF02, sus historias, matrices y evaluación, e incorpora **Implementación final**: alcance, arquitectura y POO, manual técnico, pruebas históricas, evolución RF03 y entregables. El manual se mantiene únicamente en esa vista; las secciones previas de este README son antecedentes de RF01 y no sustituyen la delimitación ni los resultados fechados del portal.

Versión documentada: base RF01/RF02 `origin/main`, commit `75cb6f006b7b7230f85ae233896f44b5e98f306c`; corte documental 8 de diciembre de 2026. Trabajo preparado en el worktree independiente de `feature/entrega-final-academica`. La publicación de esta actualización requiere revisión e integración autorizadas.

RF01 y RF02 constituyen el alcance académico. RF03 es un incremento complementario publicado en `feature/rf03-entrevista-ia`: [código consolidado en 4dae994](https://github.com/eacuervoco/spartan-01-continuity/tree/4dae994570ed104ae9abd43aecc294183bcd920b) y [documentación 4dae994](https://github.com/eacuervoco/spartan-01-continuity/blob/4dae994570ed104ae9abd43aecc294183bcd920b/docs/requirements/rf03-bloque3.md). La implementación real no está completamente validada ni se ejecuta dentro de GitHub Pages. La ficha RF03 ofrece un simulador complementario en memoria, con sesión empresarial ficticia de TecniRed Sabana S.A.S., respuestas predeterminadas y alternativa manual. RF04–RF07 quedan fuera del alcance. El PDF se incorporará posteriormente.

Las [evidencias de la actividad 4](docs/evidence/actividad4.md) y la [revisión anterior](docs/evidence/revision.md) conservan las cifras y límites históricos de RF01/RF02; no se sobrescriben ni acumulan con los resultados RF03. El portal estático usa datos ficticios en memoria, sin API ni PostgreSQL. La evaluación docente es independiente de las pruebas y comienza Sin evaluar en ausencia de datos locales guardados.

Para visualizar desde la raíz del repositorio:

```bash
python3 -m http.server 8080 --directory docs
```

Abrir `http://localhost:8080/#implementacion`. Para comprobar el portal:

```bash
python3 docs/checks/validate.py
node docs/checks/portal.test.cjs
git diff --check
```

Las dos entradas delegan a las comprobaciones vigentes de RF01/RF02 y la nueva navegación; no son suites acumulables. Se verifican enlaces permanentes contra objetos Git disponibles, recursos relativos, navegación, un H1 por vista, etiquetas, SVG y sintaxis JavaScript. No se consulta la disponibilidad HTTP remota. El DOM simulado no acredita renderizado real ni WCAG. La comprobación optativa `docs/checks/browser-activity4.py` requiere Playwright y Chromium previamente disponibles.

GitHub Pages conserva el despliegue desde `main` → `/docs`, con recursos relativos y navegación por fragmentos. No se cambia su configuración ni se publica desde esta tarea. La ejecución funcional FastAPI y la configuración PostgreSQL se explican en el manual de Implementación final; la base documentada requiere instalar Psycopg adicionalmente porque sus adaptadores se importan incluso en memoria y el paquete no figura en ese `pyproject.toml`.

El recorrido RF03 se consulta en `http://localhost:8080/#requisitos/RF03/E`. Sus [resultados del simulador](docs/checks/simulacion-rf03.html) se registran separados de los resultados históricos de la rama RF03.
