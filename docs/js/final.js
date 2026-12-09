"use strict";
// Contenido de la entrega: una sola fuente para el manual, sin cargar documentos remotos.
window.ContinuityFinal = ({title, table, design, esc}) => {
  const repo = "https://github.com/eacuervoco/spartan-01-continuity";
  const base = "75cb6f006b7b7230f85ae233896f44b5e98f306c";
  const rf03 = "4dae994570ed104ae9abd43aecc294183bcd920b";
  const documentation = "4dae994570ed104ae9abd43aecc294183bcd920b";
  const link = (path, label, commit = base) => `<a href="${repo}/blob/${commit}/${path}">${label}</a>`;
  const evidence = (file, label) => link(`docs/evidence/${file}`, label);
  const code = text => `<pre tabindex="0" aria-label="Comandos para copiar"><code>${esc(text)}</code></pre>`;
  const parts = ["Alcance y resultados", "Arquitectura e implementación", "Manual técnico", "Pruebas y evidencias", "Evolución tecnológica RF03", "Entregables"];
  return title("Proyecto de Software · Entrega final", "Implementación final", "ContinuitY · Spartan Systems Lab. Implementación orientada a objetos de RF01 y RF02, manual técnico y evidencias; RF03 como incremento evolutivo publicado por separado.") +
    `<p class="notice info">Versión documentada: base RF01/RF02 <code>75cb6f0</code> de origin/main; corte documental: 8 de diciembre de 2026. RF03: código <code>2493906</code>, documentación <code>4dae994</code>. Las pruebas citadas son históricas, con su alcance y entorno; no representan una ejecución nueva ni aceptación docente.</p>
    <nav aria-label="Apartados de Implementación final">${parts.map((part, i) => `<a href="#implementacion/${"ABCDEF"[i]}">${"ABCDEF"[i]}. ${part}</a>`).join("")}</nav>
    <div class="rf-detail final-detail section">
    <section class="card" id="final-A"><h2>A. Alcance y resultados</h2>
    <p>ContinuitY es una plataforma de consultoría tecnológica asistida por IA para pequeñas y medianas empresas. La entrega de Proyecto de Software implementa la base de identidad y registro empresarial del prototipo de la actividad 4 mediante Python y programación orientada a objetos.</p>
    ${table(["Requisito", "Resultado y delimitación"], [
      ["RF01 · Registro, autenticación y sesiones", 'Cuentas, normalización del correo, Argon2id, tokens opacos, consulta de sesión y cierre; <a href="#requisitos/RF01">historia, matriz y prototipo conservados</a>.'],
      ["RF02 · Registro y consulta empresarial", 'Una empresa por usuario autenticado, nombre y ciudad obligatorios, NIT y sector opcionales; consulta de la empresa propia. <a href="#requisitos/RF02">Historia, matriz y prototipo conservados</a>.'],
      ["RF03 · Incremento complementario", "Entrevista asistida por IA, implementada en feature/rf03-entrevista-ia; validación integral pendiente. Se documenta en E; GitHub Pages ofrece únicamente una demostración académica simulada del recorrido, sin ejecutar su backend."],
      ["RF04–RF07", "Fuera del alcance de esta entrega; no se acredita diagnóstico ni propuesta final implementados."]
    ], "Alcance académico aprobado")}
    <p>GitHub Pages aloja este portal estático: sus prototipos usan datos ficticios en memoria y no llaman a FastAPI, PostgreSQL ni Ollama. La aplicación funcional se ejecuta con FastAPI y repositorios en memoria o PostgreSQL. El registro en memoria se pierde al reiniciar el proceso; el simulador pierde sus datos al recargar la pestaña.</p>
    <p>La adaptación visual conserva marca, paleta y componentes del frontend; la navegación académica añade historias, matrices y evaluación para facilitar la revisión. ${evidence("actividad4.md", "Justificación y validación visual de la actividad 4")}.</p></section>

    <section class="card" id="final-B"><h2>B. Arquitectura e implementación</h2>
    <p>Monolito modular de tres capas: presentación HTTP y frontend; dominio y servicios; infraestructura de seguridad y persistencia. ${link("app/main.py", "create_app")} compone e inyecta dependencias. No hay microservicios ni ORM.</p>
    ${table(["Capa", "Código y responsabilidades"], [
      ["Presentación", `${link("app/api/auth.py", "auth.py")}, ${link("app/api/session.py", "session.py")}, ${link("app/api/companies.py", "companies.py")}; DTO Pydantic, validación HTTP y sesión. HTML5, CSS3 y JavaScript en templates/ y static/.`],
      ["Dominio", `${link("app/core/models.py", "Usuario, Credencial, Sesion y Empresa")}; ${link("app/core/registration.py", "RegistroService")}, ${link("app/core/login.py", "LoginService")}, ${link("app/core/session_service.py", "SessionService")} y ${link("app/core/company_service.py", "EmpresaService")}.`],
      ["Infraestructura", `${link("app/infrastructure/memory.py", "Repositorios Memory")}; ${link("app/infrastructure/postgres_users.py", "PostgresUserRepository")}, ${link("app/infrastructure/postgres_sessions.py", "PostgresSessionRepository")}, ${link("app/infrastructure/postgres_companies.py", "PostgresCompanyRepository")}; Psycopg 3, SQL parametrizado y Argon2id.`]
    ], "Capas y fuentes RF01/RF02")}
    <h3 class="section">Programación orientada a objetos con evidencia</h3>
    <p><strong>Abstracción:</strong> ${link("app/core/repositories.py", "UserRepository, SessionRepository, CompanyRepository y PasswordHasher")} son contratos Protocol. <strong>Encapsulamiento:</strong> las entidades dataclass inmutables validan invariantes en __post_init__; los servicios encapsulan reglas y los repositorios administran colecciones internas o conexiones. El prefijo _ expresa una convención de acceso interno, no privacidad estricta.</p>
    <p><strong>Polimorfismo estructural:</strong> EmpresaService invoca buscar_por_usuario y crear mediante CompanyRepository; create_app selecciona MemoryCompanyRepository o PostgresCompanyRepository sin cambiar el servicio. El mismo principio se aplica a usuarios y sesiones. Se usa composición e inyección de dependencias; no se requiere una jerarquía de herencia de entidades.</p>
    <p>${evidence("implementation.md", "Extractos existentes de implementación")} · ${evidence("sources.md", "Fuentes y precedencia documental")}. Las referencias de estos extractos corresponden a main <code>1f858c0</code>; esta entrega documenta la base posterior <code>75cb6f0</code>.</p>
    ${design()}
    <p class="section">Tecnologías: Python (mínimo 3.11 en pyproject; entorno histórico 3.12.3), FastAPI, Pydantic 2, Uvicorn, Argon2, PostgreSQL 17 como referencia del README y Psycopg 3. Pruebas: pytest, httpx, Node y comprobaciones optativas de Chromium. ${link("pyproject.toml", "Rangos declarados de dependencias")}; no existe un archivo de versiones bloqueadas que garantice reproducir exactamente el entorno histórico.</p></section>

    <section class="card" id="final-C"><h2>C. Manual técnico</h2>
    <p>Procedimiento para RF01/RF02 en Linux, WSL o una terminal Bash equivalente. Requiere Git, Python ≥3.11 con venv y pip; se recomienda Python 3.12 para aproximarse al entorno documentado. Node permite ejecutar las comprobaciones JavaScript. PostgreSQL 17 y un cliente psql solo son necesarios para persistencia real. No se instala ni migra infraestructura desde este portal.</p>
    <h3>1. Obtener la versión y preparar el entorno</h3>
    ${code(`git clone ${repo}.git continuity-academico
cd continuity-academico
git switch --detach ${base}
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m pip install 'psycopg[binary]>=3,<4'`)}
    <p class="notice">En esta base, Psycopg no está declarado en pyproject.toml, aunque app/main.py importa sus adaptadores incluso en memoria. El último comando cubre ese requisito real; no modifica el archivo de dependencias. RF03 lo declara en su propia rama. Estos son comandos de reproducción, no instalaciones ejecutadas para esta entrega.</p>
    <h3>2. Ejecutar en memoria</h3>
    ${code(`CONTINUITY_STORAGE=memory CONTINUITY_ENV=development \\
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`)}
    <p>Abrir <code>http://127.0.0.1:8000/login</code>; crear cuenta desde /register, iniciar sesión, abrir /access y «Mi empresa», registrar y consultar la ficha. La API se describe en /docs del servidor FastAPI (distinta de la carpeta docs/ del repositorio). RF02 usa POST /auth/companies y GET /auth/companies/me, no las rutas sugeridas sin /auth en documentos antiguos.</p>
    <p>memory es el valor predeterminado. development permite cookies sin Secure para HTTP local; el valor predeterminado production requiere HTTPS para su uso en navegador. Las variables se leen del entorno: la aplicación no carga automáticamente un archivo .env. El modo memoria sirve para una sola instancia y no proporciona persistencia tras reiniciar.</p>
    <h3>3. Preparar PostgreSQL (procedimiento separado)</h3>
    <p>Sobre una base vacía autorizada, un administrador debe crear previamente la base y el rol <code>continuity_app</code>, verificar propietarios y ejecutar en orden los scripts siguientes. No son migraciones automáticas ni deben repetirse indiscriminadamente sobre un esquema existente. Se listan para reproducción; no se han ejecutado en esta tarea.</p>
    <ol><li>${link("database/001_schema.sql", "001_schema.sql")}: tablas RF01.</li><li>${link("database/002_permisos.sql", "002_permisos.sql")}: permisos RF01; el rol debe existir.</li><li>${link("database/003_sesiones_revocacion.sql", "003_sesiones_revocacion.sql")}: revocada_en.</li><li>${link("database/004_empresas.sql", "004_empresas.sql")}: tabla y permisos RF02.</li></ol>
    <p>Usar psql con conexión administrativa autorizada, contraseña solicitada interactivamente y <code>-v ON_ERROR_STOP=1 -f database/archivo.sql</code> para cada archivo en ese orden. Detenerse si hay errores. 002 no revoca permisos previos; el esquema existente requiere revisión. No usar scripts 005/006 de RF03 para este procedimiento.</p>
    <h3>4. Configurar y arrancar con persistencia</h3>
    <p>Ejemplo local sin secretos; adaptar host, puerto, base y usuario al destino aprobado. La fábrica ${link("app/infrastructure/postgres_connection.py", "nueva_conexion")} exige las cinco variables DB y usa connect_timeout=5. Un túnel SSH es necesario solo si así lo exige la topología del laboratorio; su configuración privada no forma parte de este manual.</p>
    ${code(`export CONTINUITY_STORAGE=postgres
export CONTINUITY_ENV=development
export CONTINUITY_DB_HOST=127.0.0.1
export CONTINUITY_DB_PORT=5432
export CONTINUITY_DB_NAME=continuity_local
export CONTINUITY_DB_USER=continuity_app
read -rs -p "Contraseña PostgreSQL: " CONTINUITY_DB_PASSWORD
printf '\\n'
export CONTINUITY_DB_PASSWORD
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`)}
    <p>No guardar contraseñas en código, comandos literales, capturas o documentos. FastAPI no crea las tablas al arrancar. Persisten usuarios, credenciales con hash, sesiones con digest y empresa; guardar no equivale a validar la integración real.</p>
    <h3>5. Ejecutar pruebas y comprobar el portal</h3>
    ${code(`CONTINUITY_STORAGE=memory CONTINUITY_ENV=production \\
CONTINUITY_RUN_COMPANY_PG_TESTS=0 python -m pytest -ra
node tests/frontend_rf02.test.cjs
python3 docs/checks/validate.py
node docs/checks/portal.test.cjs
node --check docs/js/final.js
git diff --check`)}
    <p>El procedimiento deja omitidas las ocho integraciones PostgreSQL empresariales. Los scripts manuales BD03/BD04 no los ejecuta pytest; requieren un destino aislado y autorización de escritura. No habilitar integraciones reales ni usar comandos RF03 para acreditar RF01/RF02. La validación Python ya ejecuta la suite del portal y su sintaxis: repetirla por Node no añade casos al total.</p>
    <h3>6. Diagnóstico básico</h3>
    ${table(["Síntoma", "Comprobación"], [
      ["No module named psycopg / uvicorn", "Activar .venv y comprobar la instalación del paso 1; Psycopg es necesario también en memoria."],
      ["CONTINUITY_STORAGE inválido / configuración incompleta", "Usar memory o postgres; para postgres definir las cinco variables CONTINUITY_DB_* en el proceso que arranca Uvicorn."],
      ["Conexión rechazada o timeout", "Revisar servicio, host, puerto y túnel si corresponde; no exponer credenciales en registros."],
      ["Tabla inexistente o permission denied", "Verificar destino, scripts 001–004 y permisos con el administrador; no ejecutar migraciones automáticamente."],
      ["Login no conserva sesión / HTTP 401", "En HTTP local usar development; comprobar expiración y cookies. Producción requiere HTTPS. Reiniciar memoria elimina las cuentas."],
      ["HTTP 403 / 409 / 422", "Revisar origen y CSRF en mutaciones, empresa ya registrada y límites de campos. Consultar la empresa existente en lugar de duplicarla."],
      ["Portal sin vistas o ruta incorrecta", "Servir docs/ por HTTP, habilitar JavaScript y usar fragmentos #implementacion o #requisitos/RF01; Pages no ejecuta Python."]
    ], "Diagnóstico sin datos sensibles")}</section>

    <section class="card" id="final-D"><h2>D. Pruebas y evidencias</h2>
    <p>Se reutilizan las ejecuciones conservadas de noviembre. Entorno histórico: Linux, Python 3.12.3, pytest 9.2.0, AnyIO 4.15.1 y Node v26.13.0. El portal actual no vuelve a certificar el backend.</p>
    ${table(["Categoría / fecha", "Resultado y alcance", "Fuente"], [
      ["Backend y comprobaciones frontend en pytest · 7 nov. 2026", "131 aprobadas, 8 omitidas, 1 advertencia, 46,76 s. API en memoria y repositorios con dobles; no equivale a PostgreSQL real.", evidence("revision.md", "Revisión") + " · " + evidence("pytest.txt", "Salida conservada")],
      ["Regresión pytest · 8 nov. 2026", "131 aprobadas, 0 fallos, 8 omitidas, 1 advertencia, 36,85 s. Repetición histórica, no sumar a la ejecución del día 7.", evidence("actividad4.md", "Actividad 4")],
      ["Frontend RF02 · 7 y 8 nov. 2026", "19 JavaScript aprobadas con DOM/API simulados. No son navegador ni integración PostgreSQL. No sumar automáticamente a pytest ni acumular repeticiones.", evidence("frontend-rf02.txt", "Salida JS")],
      ["Simulador académico · 8 nov. 2026", "5 pruebas del portal y 18 instantáneas HTML. Modelo ficticio, navegación y evaluación local; validate.py y portal.test.cjs son entradas a la misma suite.", evidence("actividad4.md", "Validación del portal")],
      ["Navegador del simulador · 8 nov. 2026", "5 pruebas Chromium, flujo RF01/RF02, teclado y anchos 320–1440 px bajo prefijo Pages; no prueban el frontend FastAPI ni acreditan WCAG completa.", evidence("actividad4.md", "Procedimiento y límites de navegador")],
      ["Integraciones reales", "8 PostgreSQL omitidas; BD03/BD04 manuales no ejecutados en estas revisiones. El README conserva afirmaciones anteriores de RF01, que no se extrapolan a RF02 ni al estado actual.", evidence("revision.md", "Omisiones y pendientes")],
      ["Evaluación docente", "Pendiente de valoración humana. F inicia Sin evaluar si no hay datos locales previos; ninguna suite otorga aprobación académica.", '<a href="#requisitos/RF01/F">Evaluación RF01</a> · <a href="#requisitos/RF02/F">Evaluación RF02</a>']
    ], "Resultados históricos separados por entorno y alcance")}
    <p class="section">Advertencia histórica: Starlette TestClient/httpx. ${evidence("test-index.md", "Índice de pruebas")} · ${evidence("test-excerpts.md", "Extractos de pruebas")} · ${evidence("sources.md", "Fuentes")}. Se conservan los registros de fallos antiguos y su contexto en revisión; no representan el resultado de las comprobaciones vigentes.</p></section>

    <section class="card" id="final-E"><h2>E. Evolución tecnológica RF03</h2>
    <p><span class="badge pending">Incremento publicado en rama independiente · validación integral pendiente</span></p>
    <p>Objetivo: comprender la necesidad empresarial mediante entrevista asistida por IA antes de abordar diagnóstico o soluciones. Permite crear y reanudar solicitudes, editar contexto manual, analizar con IA, revisar propuestas, guardar versiones, confirmar y enviar explícitamente. El formulario manual permanece disponible si el modelo falla.</p>
    <p>FastAPI coordina SolicitudService y EntrevistaService con el proveedor Ollama. El adaptador solicita salida estructurada, controla errores y recuperación de JSON y limita el contexto. Los repositorios en memoria y PostgreSQL conservan solicitudes, revisiones, mensajes, operaciones y eventos; control de revisión e idempotencia protegen frente a concurrencia y reintentos. Esto describe implementación, no una certificación de persistencia real en la última ejecución.</p>
    <p>La IA propone; la persona revisa, acepta valores, guarda, confirma la versión y envía en pasos separados. Adoptar una sugerencia no confirma automáticamente el contexto ni sobrescribe datos ocupados sin revisión y aceptación explícitas. No se implementa aquí diagnóstico RF04.</p>
    <p>${link("app/core/request_service.py", "SolicitudService", rf03)} · ${link("app/core/interview_service.py", "EntrevistaService", rf03)} · ${link("app/infrastructure/ollama.py", "Adaptador Ollama", rf03)} · ${link("app/infrastructure/postgres_interviews.py", "Persistencia de entrevistas", rf03)} · ${link("app/static/js/requests.js", "Frontend funcional RF03", rf03)}.</p>
    ${table(["Ejecución · 8 dic. 2026", "Resultado"], [
      ["pytest · rama RF03, 347 recolectadas", "323 aprobadas, 0 fallos, 24 omitidas; 117,95 s; 1 advertencia TestClient/httpx."],
      ["JavaScript RF03", "43 aprobadas; el wrapper está incluido en pytest. No sumar 43 a 323."],
      ["Omisiones", "22 PostgreSQL (8 empresas, 8 solicitudes, 6 entrevistas), 1 Ollama real y 1 navegador RF03."]
    ], "Resultados RF03: no atribuibles a main")}
    <p class="section">Entorno documentado: Python 3.12.3, pytest 9.2.0, FastAPI 0.162.0, Starlette 1.10.0, httpx 0.28.1, Psycopg 3.3.6, AnyIO 4.15.1 y Node v26.13.0; almacenamiento memory e integraciones reales deshabilitadas.</p>
    <p>Limitaciones actuales: infraestructura computacional restringida, modelos locales ligeros y latencia histórica elevada. La configuración documentada usa gemma3:1b, timeout de 300 s y posible recuperación adicional; no hay medición actual ni garantía de rapidez. El prompt y la comprensión del contexto requieren mejora y evaluación semántica. PostgreSQL, Ollama real y navegador siguen pendientes en la última ejecución. Toda propuesta exige revisión y confirmación humana.</p>
    <p>Continuidad futura: completar esas integraciones y revisión de navegador, medir latencia y calidad con casos representativos, mejorar prompt y contexto según evidencia, y valorar los siguientes RF mediante un alcance separado. La <a href="#requisitos/RF03/E">demostración académica RF03</a> reproduce un recorrido simplificado con respuestas predeterminadas. No ejecuta la aplicación real ni valida sus integraciones.</p>
    <p>${link("docs/requirements/rf03-bloque3.md", "Fuente principal y comandos propios de RF03 · 4dae994", documentation)} · ${link("docs/requirements/ContinuitY_Guia_Maestra_RF01_RF07_V4_1.md", "Guía maestra V4.1 · antecedente del 9 de noviembre", documentation)}. Sus procedimientos y cifras históricas deben distinguirse del manual RF01/RF02 de C.</p></section>

    <section class="card" id="final-F"><h2>F. Entregables</h2>
    <ul><li><a href="${repo}">Repositorio GitHub · ContinuitY</a>.</li>
    <li><a href="https://eacuervoco.github.io/spartan-01-continuity/">Portal académico · GitHub Pages</a>: presentación técnica principal; esta actualización queda pendiente de revisión e integración autorizada.</li>
    <li>${link("docs/index.html", "Base del portal RF01/RF02 · 75cb6f0")}; manual técnico de esta entrega en <a href="#implementacion/C">C</a>.</li>
    <li>${evidence("actividad4.md", "Actividad 4")} · ${evidence("implementation.md", "Implementación")} · ${evidence("revision.md", "Revisión")} · ${evidence("sources.md", "Fuentes")} · ${evidence("test-index.md", "Índice de pruebas")} · ${evidence("test-excerpts.md", "Extractos")}.</li>
    <li><a href="checks/simulacion-rf03.html">Resultados separados del simulador académico RF03</a>.</li>
    <li><a href="${repo}/tree/${rf03}">Implementación RF03 · snapshot 4dae994</a> · ${link("docs/requirements/rf03-bloque3.md", "Documentación RF03 · 4dae994", documentation)}.</li></ul>
    <p>Identificación: entrega final académica, corte 8 de diciembre de 2026, rama de trabajo feature/entrega-final-academica basada en origin/main 75cb6f0. Los enlaces documentales usan representaciones legibles en GitHub y commits permanentes. El PDF académico complementario se elaborará e incorporará posteriormente; todavía no es un entregable disponible.</p></section></div>`;
};
