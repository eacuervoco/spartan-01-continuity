"use strict";
(() => {
  const fields = [
    ["actividad_proceso", "Actividad o proceso empresarial", true, "Prestamos soporte técnico y queremos mejorar la atención de solicitudes."],
    ["problema", "Problema", true, "Algunas solicitudes por correo y WhatsApp se pierden o quedan sin responsable."],
    ["objetivo", "Objetivo", true, "Organizar solicitudes, asignar responsables y conocer su estado."],
    ["impacto", "Impacto", false, "Algunos clientes esperan varios días."],
    ["restricciones", "Restricciones", false, "Debemos continuar atendiendo durante los cambios."],
    ["recursos", "Recursos", false, "Usamos correo y WhatsApp."],
    ["presupuesto", "Presupuesto", false, "Aún no lo hemos definido."]
  ];
  const empty = () => Object.fromEntries(fields.map(([key]) => [key, ""]));
  const normal = value => String(value ?? "").trim();
  const validate = (value, max, label, required = false) => {
    const text = normal(value);
    if ((required && !text) || text.length > max || text.includes("\0")) throw Error(`${label}: ${required ? "texto obligatorio, " : ""}máximo ${max} caracteres, sin caracteres nulos.`);
    return text;
  };

  // Modelo del simulador: sin API, almacenamiento web ni identidad personal.
  class RF03Demo {
    constructor() { this.reset(); }
    reset() { this.requests = []; this.selected = null; this.sequence = 0; }
    current() {
      const request = this.requests.find(r => r.id === this.selected);
      if (!request) throw Error("Selecciona una solicitud de demostración.");
      return request;
    }
    writable() {
      const request = this.current();
      if (request.state !== "BORRADOR") throw Error("Solicitud RECIBIDA: solo consulta.");
      return request;
    }
    create(title) {
      title = validate(title, 150, "Título", true);
      const request = {id: ++this.sequence, title, state: "BORRADOR", draft: empty(), versions: [], messages: [], started: false, candidate: null, revision: 1};
      this.requests.push(request); this.selected = request.id;
      return request;
    }
    open(id) {
      if (!this.requests.some(r => r.id === id)) throw Error("Solicitud no encontrada.");
      this.selected = id;
      return this.current();
    }
    edit(key, value) {
      const request = this.writable();
      if (!fields.some(([name]) => name === key)) throw Error("Campo de contexto desconocido.");
      request.draft[key] = String(value);
    }
    dirty() {
      const r = this.current(), saved = r.versions.at(-1)?.data || empty();
      return fields.some(([key]) => normal(r.draft[key]) !== (saved[key] || ""));
    }
    minimum(data) { return fields.filter(([, , required]) => required).every(([key]) => normal(data?.[key])); }
    save() {
      const r = this.writable();
      const data = Object.fromEntries(fields.map(([key, label]) => [key, validate(r.draft[key], 4000, label) || null]));
      r.versions.push({number: r.versions.length + 1, state: "BORRADOR", data});
      r.draft = Object.fromEntries(fields.map(([key]) => [key, data[key] || ""]));
      r.revision++;
      return r.versions.at(-1);
    }
    confirm(acknowledged) {
      const r = this.writable(), version = r.versions.at(-1);
      if (!acknowledged) throw Error("Marca la revisión explícita de la versión guardada.");
      if (!version || !this.minimum(version.data)) throw Error("Completa y guarda actividad_proceso, problema y objetivo antes de confirmar.");
      if (this.dirty()) throw Error("Hay cambios sin guardar; guarda y revisa la nueva versión.");
      if (version.state === "CONFIRMADO") throw Error("Esta versión ya está confirmada.");
      version.state = "CONFIRMADO"; r.revision++;
    }
    send() {
      const r = this.writable(), version = r.versions.at(-1);
      if (!version || !this.minimum(version.data)) throw Error("No se puede enviar: faltan campos mínimos guardados.");
      if (this.dirty() || version.state !== "CONFIRMADO") throw Error("Guarda los cambios y confirma la versión actual antes de enviar.");
      r.state = "RECIBIDA"; r.revision++;
    }
    start() { this.writable().started = true; }
    interview(message, available) {
      const r = this.writable();
      if (!r.started) throw Error("Inicia la entrevista simulada.");
      message = validate(message, 2000, "Problemática", true);
      if (!available) throw Error("IA simulada no disponible. Continúa con el formulario manual; no se perdió tu contexto.");
      r.messages.push({role: "Tu problemática ficticia", text: message}, {role: "IA simulada · respuesta predeterminada", text: "Para el caso ficticio TecniRed, revisa el proceso de atención, la dificultad y el objetivo propuestos. Esta respuesta está predefinida: no interpreta tu texto ni realiza una inferencia o diagnóstico."});
      r.revision++;
      r.candidate = {revision: r.revision, values: {
        actividad_proceso: "TecniRed Sabana S.A.S. presta soporte técnico y atiende solicitudes de clientes.",
        problema: "Las solicitudes llegan por correo y WhatsApp y algunas quedan sin responsable.",
        objetivo: "Organizar las solicitudes, asignar responsables y consultar su estado."
      }};
    }
    adopt(key) {
      const r = this.writable(), candidate = r.candidate;
      if (!candidate || candidate.revision !== r.revision || !Object.hasOwn(candidate.values, key)) throw Error("Propuesta desactualizada o descartada. Inicia otro turno simulado si la necesitas.");
      if (normal(r.draft[key])) throw Error("Se conservó tu contenido. Para adoptar esta propuesta, revisa y vacía el campo manualmente primero.");
      this.edit(key, candidate.values[key]); delete candidate.values[key];
    }
    discard(key) {
      const r = this.writable();
      if (r.candidate) delete r.candidate.values[key];
    }
  }

  const demo = new RF03Demo();
  const source = (file, label) => `<a href="https://github.com/eacuervoco/spartan-01-continuity/blob/4dae994570ed104ae9abd43aecc294183bcd920b/${file}">${label}</a>`;
  const warning = "Demostración académica simulada. La implementación real de RF03 está disponible en el repositorio de ContinuitY";
  window.RF03Demo = RF03Demo;
  window.ContinuityRF03 = {
    page({title, table}) {
      return title("Incremento complementario · fuera del alcance principal RF01/RF02", "RF03 · Entrevista IA", "Comprender la necesidad empresarial, revisar un contexto y enviarlo mediante supervisión humana. Implementación publicada en rama independiente; validación integral pendiente.") +
        `<p class="notice info">${warning}</p>
        <nav aria-label="Apartados de RF03">${"ABCDEF".split("").map(part => `<a href="#requisitos/RF03/${part}">Apartado ${part}</a>`).join("")}</nav>
        <div class="rf-detail final-detail">
        <section class="card" id="apartado-A"><h2>A. Requerimiento funcional</h2><dl><dt>ID y actor</dt><dd>RF03 · Usuario autenticado con empresa registrada en la aplicación real.</dd><dt>Objetivo</dt><dd>Registrar y comprender una necesidad mediante entrevista IA o contexto manual, con revisión y envío humanos.</dd><dt>Entradas</dt><dd>Título; actividad_proceso, problema, objetivo; impacto, restricciones, recursos y presupuesto opcionales; mensajes de entrevista.</dd><dt>Salidas</dt><dd>Solicitud, conversación, propuestas revisables y versiones del contexto; solicitud RECIBIDA en modo consulta.</dd></dl><p class="section">RF01/RF02 siguen siendo los requisitos principales de la entrega. RF03 se presenta como evolución complementaria; no incluye diagnóstico RF04 ni agentes.</p></section>
        <section class="card" id="apartado-B"><h2>B. Historia de usuario</h2><p class="eyebrow">HU-RF03-01 · Síntesis del contrato publicado</p><p>Como usuario con empresa registrada, quiero describir mi necesidad con apoyo de una entrevista o formulario manual, revisar las propuestas y confirmar una versión antes de enviarla, para conservar control sobre la información empresarial.</p></section>
        <section id="apartado-C"><h2>C. Criterios de aceptación</h2>${table(["ID", "Criterio", "Trazabilidad"], [
          ["CA-RF03-01", "Crear con título de 1–150 caracteres; listar y reanudar solicitudes de la empresa.", source("app/core/request_service.py", "SolicitudService")],
          ["CA-RF03-02", "Conversar y revisar propuestas sin guardado o confirmación automáticos; conservar valores ocupados hasta revisión explícita.", source("app/static/js/requests.js", "Interfaz publicada")],
          ["CA-RF03-03", "Guardar contexto incompleto como borrador; validar los siete campos, hasta 4000 caracteres cada uno.", source("app/core/request_models.py", "DatosContexto")],
          ["CA-RF03-04", "Exigir actividad_proceso, problema y objetivo para confirmar la versión actual. Editar exige guardar y confirmar otra versión.", source("app/core/request_models.py", "Confirmación de contexto")],
          ["CA-RF03-05", "Enviar mediante acción independiente solo la versión actual confirmada y completa; RECIBIDA queda de solo lectura.", source("app/core/request_models.py", "Solicitud.enviar")],
          ["CA-RF03-06", "Permitir el formulario manual cuando la IA falle. Separar propuesta, revisión, guardado, confirmación y envío.", source("docs/requirements/rf03-bloque3.md", "Recorrido y límites publicados")]
        ], "Criterios sintetizados del código · no equivalen a aprobación docente")}</section>
        <section class="card" id="apartado-D"><h2>D. Diseño e implementación</h2><p>El monolito FastAPI reutiliza autenticación y empresa de RF01/RF02. SolicitudService gestiona versiones y estados; EntrevistaService coordina el contrato LLMProvider con Ollama. Repositorios en memoria y PostgreSQL almacenan solicitudes, mensajes, operaciones y contextos. La implementación real aplica revisión optimista e idempotencia de mensajes; esta demo local simplifica esos mecanismos y no certifica seguridad ni concurrencia.</p><p>Solicitud: BORRADOR → RECIBIDA. Contexto: BORRADOR → CONFIRMADO. Una nueva edición guardada crea otra versión BORRADOR; una confirmación histórica no habilita el envío de la versión actual.</p><p>${source("app/core/request_models.py", "Modelos y reglas")} · ${source("app/core/interview_service.py", "EntrevistaService")} · ${source("app/infrastructure/ollama.py", "Adaptador Ollama")} · ${source("app/templates/requests.html", "HTML funcional")} · ${source("app/static/js/requests.js", "JavaScript funcional")} · ${source("app/static/css/requests.css", "Estilos publicados")}.</p><p>${source("docs/requirements/rf03-bloque1.md", "Bloque 1: contexto manual")} · ${source("docs/requirements/rf03-bloque2.md", "Bloque 2: entrevista")} · ${source("docs/requirements/rf03-bloque3.md", "Bloque 3 y consolidación del 8 de diciembre")}.</p></section>
        <section class="card" id="apartado-E"><h2>E. Prototipo interactivo</h2><p>Sesión empresarial ficticia de demostración: TecniRed Sabana S.A.S. No requiere credenciales, no utiliza la sesión de RF01/RF02 y no solicita datos personales. Usa únicamente situaciones inventadas. Los datos desaparecen al recargar o reiniciar la demostración.</p><div id="rf03-host"></div></section>
        <section class="card" id="apartado-F"><h2>F. Resultados y limitaciones</h2><p>Resultados históricos de la rama RF03, 8 de diciembre de 2026: <strong>323 pruebas pytest aprobadas, 0 fallos, 24 omitidas, 1 advertencia TestClient/httpx</strong>, duración 117,95 s. <strong>43 pruebas JavaScript RF03 aprobadas</strong>; su wrapper está incluido en pytest: no sumar ambos conteos ni atribuirlos a main.</p><p>Omisiones: 22 PostgreSQL, 1 Ollama real y 1 navegador RF03. Infraestructura computacional restringida, modelos locales ligeros y latencia histórica elevada; calidad de inferencia, prompt y comprensión del contexto requieren mejora. La integración y validación integral con PostgreSQL, Ollama real y navegador permanecen pendientes en esa ejecución. Las propuestas siempre requieren supervisión humana.</p><p>El simulador académico usa respuestas predeterminadas, sin FastAPI, PostgreSQL, Ollama, agentes ni diagnóstico. Resultado local: <strong>7 pruebas del simulador aprobadas, 0 fallos</strong>; se incluyen en las 13 comprobaciones generales del portal y no se suman otra vez. Sus comprobaciones se registran por separado en <code>docs/checks/rf03.test.cjs</code> y <a href="checks/simulacion-rf03.html">registro de validación del simulador</a>; no acreditan la implementación real, WCAG completa ni aceptación docente.</p></section></div>`;
    },
    mount({esc}) {
      const host = document.getElementById("rf03-host");
      const get = id => document.getElementById(id);
      const action = (fn, success, focus) => {
        try { fn(); render(success); if (focus) get(focus)?.focus(); }
        catch (error) { get("rf03-feedback").textContent = error.message; get("rf03-feedback").focus(); }
      };
      const render = (message = "") => {
        const r = demo.selected === null ? null : demo.current();
        const version = r?.versions.at(-1);
        const readonly = r?.state === "RECIBIDA";
        host.innerHTML = `<div class="rf03-demo">
          <p class="notice">${warning}</p><h3>Mis solicitudes · TecniRed Sabana S.A.S.</h3>
          <p id="rf03-feedback" class="form-feedback" role="status" aria-live="polite" tabindex="-1">${esc(message)}</p>
          <form id="rf03-create"><div class="field"><label for="rf03-title">Título de la solicitud ficticia (obligatorio, máximo 150 caracteres)</label><input id="rf03-title" maxlength="150" required placeholder="Organizar la atención de soporte"></div><button type="submit">Crear solicitud</button></form>
          <ul class="rf03-list">${demo.requests.map(item => `<li><button id="rf03-open-${item.id}" type="button">${esc(item.title)} · ${item.state} · Consultar / reanudar</button></li>`).join("")}</ul>
          ${!demo.requests.length ? "<p>Aún no hay solicitudes ficticias.</p>" : ""}
          ${r ? `<article aria-labelledby="rf03-detail-title"><h3 id="rf03-detail-title" tabindex="-1">${esc(r.title)}</h3><p class="badge">${r.state}</p>
          ${readonly ? '<p class="notice info">Solicitud RECIBIDA. Consulta el contexto guardado, la conversación y sus versiones. Ya no admite cambios.</p>' : `
          <h4>Entrevista empresarial simulada</h4><button id="rf03-start" type="button"${r.started ? " disabled" : ""}>Iniciar entrevista simulada</button>
          <form id="rf03-chat"><label for="rf03-message">Describe una problemática ficticia (máximo 2000 caracteres)</label><textarea id="rf03-message" maxlength="2000" required${r.started ? "" : " disabled"}></textarea><label class="rf03-check" for="rf03-unavailable"><input id="rf03-unavailable" type="checkbox">Simular IA no disponible: continuar manualmente</label><button type="submit"${r.started ? "" : " disabled"}>Obtener respuesta IA predeterminada</button></form>`}
          <h4>Conversación simulada</h4><ol>${r.messages.map(m => `<li><strong>${esc(m.role)}:</strong> ${esc(m.text)}</li>`).join("")}</ol>
          ${r.candidate && !readonly ? `<h4>Propuesta de contexto · texto predeterminado, pendiente de revisión</h4><p>Adoptar solo completa campos vacíos y no guarda ni confirma. Si un campo tiene contenido, se conserva; revísalo manualmente antes de vaciarlo. Guardar una versión deja desactualizada esta propuesta.</p><ul>${Object.entries(r.candidate.values).map(([key, value]) => `<li><strong>${fields.find(([name]) => name === key)[1]}:</strong> ${esc(value)}<div class="actions"><button id="rf03-adopt-${key}" type="button"${r.candidate.revision !== r.revision ? " disabled" : ""}>Adoptar ${key}</button><button id="rf03-discard-${key}" type="button">Descartar ${key}</button></div></li>`).join("")}</ul>` : ""}
          ${!readonly ? `<h4>Formulario manual · alternativa disponible sin IA</h4><p>Máximo 4000 caracteres por campo. Puedes guardar un borrador incompleto; los tres campos mínimos son obligatorios para confirmar y enviar. Los opcionales vacíos quedan pendientes, no equivalen a cero.</p>
          <form id="rf03-context">${fields.map(([key, label, required, example]) => `<div class="field"><label for="rf03-${key}">${label} (${required ? "obligatorio para confirmar" : "opcional"})</label><p class="muted" id="rf03-help-${key}">Ejemplo ficticio: ${example}</p><textarea id="rf03-${key}" maxlength="4000" aria-describedby="rf03-help-${key}"></textarea></div>`).join("")}<button type="submit">Guardar versión del contexto</button></form>` : ""}
          <h4>Resumen guardado</h4><p>${version ? `Versión ${version.number} · ${version.state}` : "Todavía no hay una versión guardada."}</p>
          ${version ? `<dl>${fields.map(([key, label]) => `<dt>${label}</dt><dd>${esc(version.data[key] || "PENDIENTE")}</dd>`).join("")}</dl>` : ""}
          ${!readonly ? `<p id="rf03-edit-state" role="status" aria-live="polite"></p><label class="rf03-check" for="rf03-confirm-check"><input id="rf03-confirm-check" type="checkbox">He revisado la versión guardada y confirmo su contenido ficticio.</label><div class="actions"><button id="rf03-confirm" type="button" disabled>Confirmar versión</button><button id="rf03-send" class="primary" type="button" disabled>Enviar solicitud</button></div><p>Guardar, confirmar y enviar son acciones independientes. Editar exige guardar y confirmar la nueva versión.</p>` : ""}
          <details class="section"><summary>Versiones del contexto</summary><ol>${r.versions.map(v => `<li>Versión ${v.number} · ${v.state}<dl>${fields.map(([key, label]) => `<dt>${label}</dt><dd>${esc(v.data[key] || "PENDIENTE")}</dd>`).join("")}</dl></li>`).join("")}</ol></details></article>` : ""}
          <div class="actions"><button id="rf03-reset" type="button">Reiniciar demostración RF03</button></div></div>`;
        get("rf03-create").onsubmit = event => { event.preventDefault(); action(() => demo.create(get("rf03-title").value), "Solicitud BORRADOR creada. Puedes iniciar la entrevista o completar el contexto manual.", "rf03-detail-title"); };
        get("rf03-reset").onclick = () => action(() => demo.reset(), "Demostración reiniciada: se eliminaron todas las solicitudes y conversaciones ficticias.", "rf03-title");
        for (const item of demo.requests) get(`rf03-open-${item.id}`).onclick = () => action(() => demo.open(item.id), "Solicitud consultada; los cambios locales en memoria se conservan.", "rf03-detail-title");
        if (!r || readonly) return;
        const controls = () => {
          const current = r.versions.at(-1), dirty = demo.dirty();
          get("rf03-edit-state").textContent = dirty ? "Cambios sin guardar. Guarda una nueva versión antes de confirmar o enviar." : "Sin cambios pendientes de guardar.";
          const confirmable = !!current && demo.minimum(current.data) && !dirty && current.state !== "CONFIRMADO";
          get("rf03-confirm-check").disabled = !confirmable;
          if (!confirmable) get("rf03-confirm-check").checked = false;
          get("rf03-confirm").disabled = !confirmable || !get("rf03-confirm-check").checked;
          get("rf03-send").disabled = dirty || current?.state !== "CONFIRMADO";
        };
        for (const [key] of fields) {
          const input = get(`rf03-${key}`); input.value = r.draft[key];
          input.oninput = () => { demo.edit(key, input.value); get("rf03-confirm-check").checked = false; controls(); };
        }
        get("rf03-start").onclick = () => action(() => demo.start(), "Entrevista simulada iniciada. Escribe una problemática ficticia o utiliza el formulario manual.", "rf03-message");
        get("rf03-chat").onsubmit = event => { event.preventDefault(); action(() => demo.interview(get("rf03-message").value, !get("rf03-unavailable").checked), "Respuesta predeterminada disponible. Revisa las propuestas: todavía no se han guardado.", "rf03-feedback"); };
        get("rf03-context").onsubmit = event => { event.preventDefault(); action(() => demo.save(), "Nueva versión BORRADOR guardada. Revisa el resumen antes de confirmar.", "rf03-feedback"); };
        get("rf03-confirm-check").onchange = controls;
        get("rf03-confirm").onclick = () => action(() => demo.confirm(get("rf03-confirm-check").checked), "Versión CONFIRMADA. La solicitud todavía no se ha enviado.", "rf03-send");
        get("rf03-send").onclick = () => action(() => demo.send(), "Solicitud enviada. Estado RECIBIDA; solo consulta.", "rf03-detail-title");
        for (const key of Object.keys(r.candidate?.values || {})) {
          get(`rf03-adopt-${key}`).onclick = () => action(() => demo.adopt(key), "Propuesta incorporada al formulario, pendiente de edición y guardado.", `rf03-${key}`);
          get(`rf03-discard-${key}`).onclick = () => action(() => demo.discard(key), "Propuesta descartada. Se conservó el formulario.", "rf03-feedback");
        }
        controls();
      };
      render();
    }
  };
})();
