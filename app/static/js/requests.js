"use strict";
// RF03: HTML estático y datos por API; ninguna conversación se guarda en el navegador.
(() => {
  const $ = id => document.querySelector(`#${id}`);
  const fields = ["actividad_proceso", "problema", "objetivo", "impacto", "restricciones", "recursos", "presupuesto"];
  const labels = ["Tu empresa y lo que quieres mejorar", "La dificultad que tienes hoy", "Lo que te gustaría lograr", "Cómo afecta a tu empresa", "Lo que debemos tener en cuenta", "Equipos o herramientas", "Presupuesto"];
  const provenance = {DECLARADO: "Información que nos compartiste", INFERIDO: "Sugerencia de la IA, pendiente de revisión", PENDIENTE: "Todavía no tenemos esta información"};
  const requestState = state => state === "RECIBIDA" ? "RECIBIDA · Solicitud enviada" : "BORRADOR · Aún no enviada";
  const contextState = state => state === "CONFIRMADO" ? "Información confirmada" : "Pendiente de confirmación";
  const eventLabels = {CREADA: "Solicitud creada", CONTEXTO_GUARDADO: "Información guardada", CONTEXTO_CONFIRMADO: "Información confirmada", RECIBIDA: "Solicitud enviada", MENSAJE_CLIENTE: "Consulta a la IA guardada"};
  const base = "/auth/requests";
  let selected = null, history = {mensajes: [], operaciones: []};
  let companyReady = false, ready = false, historyReady = false;
  let dirty = false, needsReview = false, mutationBusy = false, chatBusy = false, refreshBusy = false;
  let listBusy = false, createUnknown = false, offset = 0, pageLength = 0, epoch = 0;
  let retryRecord = null, candidate = null, listButtons = [], candidateButtons = [];
  const adopted = {};
  const discarded = new Set();
  const node = (tag, text) => { const el = document.createElement(tag); if (text !== undefined) el.textContent = text; return el; };
  const date = value => new Date(value).toLocaleString("es-CO");
  const writable = () => ready && selected && selected.estado === "BORRADOR";
  const signature = s => JSON.stringify(s?.contexto_actual || null);
  const minimum = c => c && fields.slice(0, 3).every(k => c.datos[k]?.trim());

  const formData = () => Object.fromEntries(fields.map(k => [k, $(`context-${k}`).value.trim() || null]));
  const formChanged = () => {
    const datos = formData();
    return fields.some(k => datos[k] !== (selected?.contexto_actual?.datos[k] || null));
  };
  const interviewBlocked = () => !writable() || mutationBusy || refreshBusy || chatBusy || needsReview || !historyReady ||
    !!(retryRecord && (retryRecord.unknown || retryRecord.estado === "EN_CURSO"));

  function report(message, error = true) {
    Continuity.show($("page-feedback"), message, error);
    if (error) $("page-feedback").focus();
  }
  function controls() {
    const blocked = mutationBusy || refreshBusy;
    $("create-request").disabled = !companyReady || listBusy || blocked || chatBusy || createUnknown;
    $("previous-page").disabled = listBusy || blocked || chatBusy || offset === 0;
    $("next-page").disabled = listBusy || blocked || chatBusy || pageLength < 20;
    $("refresh-list").disabled = listBusy || blocked;
    $("refresh-request").disabled = blocked;
    for (const b of listButtons) b.disabled = blocked || chatBusy;
    $("chat-form").hidden = selected?.estado === "RECIBIDA";
    $("context-form").hidden = selected?.estado === "RECIBIDA";
    $("confirmation-actions").hidden = selected?.estado === "RECIBIDA";
    $("context-fields").disabled = !writable() || blocked;
    $("message-content").disabled = interviewBlocked();
    $("send-message").disabled = interviewBlocked();
    $("analyze-context").disabled = interviewBlocked();
    $("save-context").disabled = !writable() || blocked || needsReview || (!dirty && !!selected?.contexto_actual);
    $("reset-context").disabled = !ready || blocked;
    $("review-conflict").hidden = !needsReview || !dirty || !writable();
    $("review-conflict").disabled = blocked;
    const c = selected?.contexto_actual;
    $("confirm-check").disabled = !writable() || blocked || dirty || needsReview || !minimum(c) || c?.estado === "CONFIRMADO";
    $("confirm-context").disabled = $("confirm-check").disabled || !$("confirm-check").checked;
    $("submit-request").disabled = !writable() || blocked || dirty || needsReview || c?.estado !== "CONFIRMADO";
    $("retry-message").hidden = !retryRecord || !writable();
    $("retry-message").disabled = blocked || chatBusy || !historyReady;
    for (const {button, key, currentValue} of candidateButtons) {
      currentValue.textContent = `Contenido actual: ${$(`context-${key}`).value || "Campo vacío"}`;
      button.disabled = !writable() || !historyReady || blocked || needsReview || candidate?.revision_reservada !== selected?.revision;
    }
    $("context-form").setAttribute("aria-busy", String(chatBusy));
    $("chat-form").setAttribute("aria-busy", String(chatBusy));
    $("request-detail").setAttribute("aria-busy", String(refreshBusy));
    $("edit-status").textContent = needsReview ? "La información guardada cambió. Compara el resumen con lo que escribiste antes de guardar." :
      dirty ? "Tienes cambios sin guardar. Guárdalos antes de confirmar." : "Tus respuestas guardadas están disponibles para revisar.";
  }

  function fail(response) {
    if ([401, 404].includes(response.status)) {
      ready = false; historyReady = false; selected = null; retryRecord = null; candidate = null; dirty = false;
      history = {mensajes: [], operaciones: []};
      $("request-detail").hidden = true;
      for (const id of ["messages", "candidate-list", "context-summary", "versions", "events"]) $(id).replaceChildren();
      for (const key of fields) $(`context-${key}`).value = "";
    }
    if (response.status === 401) {
      $("requests-content").hidden = true;
      window.location.replace("/login");
      throw Object.assign(new Error("Sesión inválida"), {handled: true});
    }
    const messages = {
      403: "No se pudo autorizar la operación. Vuelve a consultar e inténtalo de nuevo.",
      404: "Solicitud inexistente o no autorizada.",
      409: "El estado cambió. Consulta la versión actual antes de continuar.",
      422: "Revisa los campos, sus longitudes y la información obligatoria.",
      429: "La IA está ocupada temporalmente. Espera y vuelve a intentarlo.",
      502: "La IA no pudo completar la respuesta. Tu mensaje puede estar guardado; consulta el historial.",
      504: "La IA agotó su tiempo de respuesta. Consulta el historial antes de reintentar."
    };
    report(messages[response.status] || "No fue posible completar la operación. Consulta el estado antes de reintentar.");
  }
  async function get(path) {
    const result = await Continuity.api(path);
    if (!result.response.ok) { fail(result.response); throw Object.assign(new Error("Consulta rechazada"), {handled: true}); }
    return result.data;
  }
  async function write(path, body, method = "POST") {
    const csrf = await Continuity.api("/auth/csrf");
    if (!csrf.response.ok) { fail(csrf.response); return csrf; }
    return Continuity.api(path, {method, headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf.data.csrf_token}, body: JSON.stringify(body)});
  }

  function loadForm() {
    for (const key of fields) {
      $(`context-${key}`).value = selected?.contexto_actual?.datos[key] || "";
      delete adopted[key];
      source(key);
    }
    dirty = false; needsReview = false;
    $("confirm-check").checked = false;
  }
  function source(key) {
    $(`source-${key}`).textContent = !$(`context-${key}`).value.trim() ? provenance.PENDIENTE :
      adopted[key] ? `${provenance[adopted[key]]} — revisa este valor antes de guardar` : provenance.DECLARADO;
  }
  function contextList(target, context) {
    target.replaceChildren();
    fields.forEach((key, i) => {
      target.append(node("dt", labels[i]), node("dd", context?.datos[key] ? `${provenance.DECLARADO}: ${context.datos[key]}` : provenance.PENDIENTE));
    });
  }
  function renderRequest(updateForm = false) {
    $("request-detail").hidden = false;
    $("detail-title").textContent = selected.titulo;
    $("request-state").textContent = requestState(selected.estado);
    $("read-only-note").hidden = selected.estado !== "RECIBIDA";
    if (updateForm || !dirty) loadForm();
    const c = selected.contexto_actual;
    $("context-version").textContent = c ? `Versión ${c.version} · ${contextState(c.estado)}${c.confirmado_en ? ` · Confirmada: ${date(c.confirmado_en)}` : ""}` : "Todavía no hay una versión guardada.";
    contextList($("context-summary"), c);
    $("versions").replaceChildren();
    for (const version of selected.contextos) {
      const section = node("section"); section.className = "version-item";
      section.append(node("h4", `Versión ${version.version} · ${contextState(version.estado)}${version.id === c?.id ? " · Actual" : " · Anterior"}`));
      section.append(node("p", `Creada: ${date(version.creado_en)}${version.confirmado_en ? ` · Confirmada por ${version.confirmado_por}: ${date(version.confirmado_en)}` : ""}`));
      const dl = node("dl"); contextList(dl, version); section.append(dl); $("versions").append(section);
    }
    $("events").replaceChildren(...selected.eventos.map(e => node("li", `${date(e.fecha)} · ${eventLabels[e.tipo] || "Cambio registrado"} · ${requestState(e.estado)}`)));
    renderCandidate(); controls();
  }
  function operationStatus(op) {
    if (!op) return "Completa tus respuestas y pulsa Analizar con IA. También puedes añadir una aclaración.";
    if (op.estado === "EN_CURSO") return "Operación en curso. La IA puede tardar varios minutos. Consulta el historial para conocer su resultado.";
    if (op.estado === "ERROR") return op.codigo_error === "TIMEOUT" ?
      "La IA agotó el tiempo disponible. Tu mensaje está guardado. Puedes reintentar el mismo mensaje o seguir editando." :
      "La IA no pudo completar la respuesta. Tu mensaje está guardado. Puedes reintentar o seguir editando.";
    if (op.estado === "SOLO_TEXTO") return "Respuesta parcial: puedes leer lo que respondió la IA, pero no pudo preparar sugerencias para completar los campos. Tus respuestas siguen guardadas.";
    if (op.estado === "DESACTUALIZADA") return "La solicitud cambió durante la entrevista. La propuesta no se aplica; revisa el contexto actual.";
    return "Respuesta recibida. Revisa la orientación de la IA; tú decides qué guardar.";
  }
  function renderHistory() {
    $("messages").replaceChildren();
    for (const message of history.mensajes) {
      const li = node("li");
      li.append(node("strong", message.emisor === "CLIENTE" ? "Tú" : "IA · interpretación provisional"),
        node("p", message.contenido), node("small", date(message.fecha)));
      $("messages").append(li);
    }
    const latest = history.operaciones.at(-1);
    const unresolved = history.operaciones.find(o => o.estado === "EN_CURSO");
    const known = retryRecord && history.operaciones.find(o => o.id === retryRecord.operacion_id);
    const op = unresolved || (retryRecord ? known : latest?.estado === "ERROR" ? latest : null);
    if (op && ["ERROR", "EN_CURSO"].includes(op.estado)) {
      const client = history.mensajes.find(m => m.operacion_id === op.id && m.emisor === "CLIENTE");
      if (client) retryRecord = {...op, operacion_id: op.id, revision: op.revision_entrada, contenido: client.contenido};
    } else if (known) {
      retryRecord = null;
    }
    candidate = [...history.operaciones].reverse().find(o => o.estado === "COMPLETADA" && o.resultado) || null;
    $("chat-status").textContent = operationStatus(unresolved || latest);
    renderCandidate(); controls();
  }
  function renderCandidate() {
    $("candidate-list").replaceChildren(); candidateButtons = [];
    $("candidate-section").hidden = !selected;
    const emptyNote = "No hay propuestas para los campos." + (selected?.estado === "BORRADOR" ? " Puedes seguir editando el formulario." : "");
    if (!candidate || !selected) { $("candidate-note").textContent = emptyNote; return; }
    const current = candidate.revision_reservada === selected.revision && selected.estado === "BORRADOR" && historyReady;
    $("candidate-note").textContent = current ? "Estas sugerencias necesitan tu revisión. Tú decides si las usas." :
      "Esta sugerencia corresponde a información anterior. Ya no se puede usar; puedes solicitar otro análisis.";
    fields.forEach((key, i) => {
      const item = candidate.resultado.contexto_candidato[key];
      const discardKey = `${candidate.id}:${key}`;
      if (!item?.valor?.trim() || discarded.has(discardKey)) return;
      const li = node("li");
      li.append(node("strong", `${labels[i]} · ${provenance[item?.tipo] || provenance.PENDIENTE}`), node("p", item.valor));
      if (item.cita) li.append(node("p", `Fuente declarada: «${item.cita}»`));
      const currentValue = node("p", `Contenido actual: ${$(`context-${key}`).value || "Campo vacío"}`);
      const button = node("button", "Aceptar propuesta"); button.type = "button";
      button.disabled = !current;
      button.addEventListener("click", () => adopt(candidate.id, key));
      const discard = node("button", "Descartar propuesta"); discard.type = "button";
      discard.addEventListener("click", () => { discarded.add(discardKey); renderCandidate(); controls(); });
      li.append(currentValue, button, discard); candidateButtons.push({button, key, currentValue});
      $("candidate-list").append(li);
    });
    if (!candidateButtons.length) $("candidate-note").textContent = emptyNote;
  }

  async function sync(preserve = true) {
    if (!selected || refreshBusy) return false;
    const id = selected.id, ticket = epoch;
    refreshBusy = true; ready = false; historyReady = false; controls();
    try {
      const data = await get(`${base}/${id}`);
      if (ticket !== epoch) return false;
      if (dirty && signature(selected) !== signature(data)) needsReview = true;
      selected = data; ready = true; renderRequest(!preserve);
      try {
        history = await get(`${base}/${id}/messages`);
        if (ticket !== epoch) return false;
        if (history.revision !== selected.revision) {
          const newer = await get(`${base}/${id}`);
          if (ticket !== epoch) return false;
          if (dirty && signature(newer) !== signature(selected)) needsReview = true;
          selected = newer; renderRequest(false);
        }
        historyReady = history.revision === selected.revision;
        renderHistory();
      } catch (_) {
        $("chat-status").textContent = "No se pudo consultar la entrevista. El mismo formulario sigue disponible; consulta de nuevo antes de enviar un mensaje.";
      }
      return true;
    } catch (error) {
      if (!error.handled) report("No se pudo recuperar el estado. Vuelve a consultarlo antes de cambiar la solicitud.");
      return false;
    } finally { refreshBusy = false; controls(); }
  }
  async function openRequest(id) {
    if (mutationBusy || chatBusy || refreshBusy) return;
    if (dirty && !window.confirm("Hay cambios sin guardar. ¿Quieres salir de esta edición?")) {
      window.history.replaceState(null, "", `#${selected.id}`); return;
    }
    epoch += 1; dirty = false; needsReview = false; retryRecord = null; candidate = null;
    history = {mensajes: [], operaciones: []}; selected = {id}; ready = false; historyReady = false;
    $("request-detail").hidden = true; $("messages").replaceChildren(); controls();
    await sync(false);
    if (ready) $("detail-title").focus();
  }
  async function navigate(id) {
    if (!/^[a-f\d]{8}(-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(id)) { report("Identificador de solicitud inválido."); return; }
    if (chatBusy || mutationBusy || refreshBusy) return;
    const previous = selected?.id;
    await openRequest(id);
    if (selected?.id === id && (id !== previous || ready)) window.history.pushState(null, "", `#${id}`);
  }
  async function list() {
    if (listBusy) return;
    listBusy = true; controls();
    try {
      const data = await get(`${base}?limite=20&offset=${offset}`);
      pageLength = data.length; listButtons = []; $("request-list").replaceChildren();
      for (const s of data) {
        const li = node("li"), text = node("div");
        text.append(node("strong", s.titulo), node("p", `${requestState(s.estado)} · ${date(s.creado_en)}`));
        const button = node("button", s.estado === "BORRADOR" ? "Reanudar" : "Consultar"); button.type = "button";
        button.setAttribute("aria-label", `${button.textContent}: ${s.titulo}`);
        button.addEventListener("click", () => navigate(s.id));
        li.append(text, button); $("request-list").append(li); listButtons.push(button);
      }
      $("list-empty").hidden = data.length !== 0;
      $("page-number").textContent = `Página ${Math.floor(offset / 20) + 1}`;
      createUnknown = false;
    } catch (error) { if (!error.handled) report("No se pudo consultar el listado. Vuelve a intentarlo."); }
    finally { listBusy = false; controls(); }
  }

  async function mutate(suffix, body, method = "POST") {
    if (!writable() || mutationBusy || refreshBusy || needsReview) return;
    mutationBusy = true; controls();
    try {
      const {response, data} = await write(`${base}/${selected.id}${suffix}`, body, method);
      if (response.ok) {
        selected = data; ready = true; dirty = false; needsReview = false;
        $("confirm-check").checked = false; renderRequest(true);
        report(suffix === "/submit" ? "Solicitud enviada. Estado RECIBIDA." : suffix === "/confirm" ? "Información confirmada. Ahora puedes enviar la solicitud." : "Borrador guardado. Revisa la información y confírmala cuando esté lista. Aún no se ha enviado.", false);
        await list();
        return true;
      } else {
        fail(response);
        if (response.status === 409) await sync(true);
      }
    } catch (_) {
      await sync(true);
      report("No se pudo confirmar el resultado de la operación. Se consultó el estado; revisa el resumen antes de repetirla.");
    } finally { mutationBusy = false; controls(); }
  }
  async function adopt(opId, key) {
    if (mutationBusy || refreshBusy || !writable()) return;
    await sync(true);
    if (!ready || !historyReady || !candidate || candidate.id !== opId || candidate.revision_reservada !== selected.revision || needsReview) {
      report("La propuesta ya no corresponde al estado actual. Revisa el contexto guardado."); return;
    }
    const input = $(`context-${key}`), value = candidate.resultado.contexto_candidato[key];
    if (!value || discarded.has(`${opId}:${key}`)) return;
    if (input.value.trim() && !window.confirm(`Revisa el cambio antes de aceptarlo.\n\nContenido actual:\n${input.value}\n\nPropuesta:\n${value.valor}\n\n¿Quieres llevar la propuesta al formulario? Puedes editarla antes de guardar.`)) return;
    input.value = value.valor; adopted[key] = value.tipo; dirty = formChanged();
    if (fields.indexOf(key) >= 3) $("optional-context").open = true;
    $("confirm-check").checked = false; source(key); controls(); input.focus();
  }
  async function send(payload) {
    if (chatBusy || mutationBusy || refreshBusy || !writable() || !historyReady) return;
    chatBusy = true; retryRecord = {...payload, unknown: true}; controls();
    $("chat-status").textContent = "La IA está revisando tus respuestas. Puede tardar varios minutos. Puedes seguir editando mientras esperas.";
    let operation = null;
    try {
      const {response, data} = await write(`${base}/${selected.id}/messages`, payload);
      operation = data.id ? data : null;
      if (!response.ok && !operation) fail(response);
      if (operation && operation.estado !== "EN_CURSO") {
        retryRecord = operation.estado === "ERROR" ? {...payload, ...operation, operacion_id: operation.id} : null;
        if (operation.estado !== "ERROR" && $("message-content").value.trim() === payload.contenido) $("message-content").value = "";
      } else if ([403, 422, 429].includes(response.status)) {
        retryRecord = null; // Rechazo conocido anterior a la aceptación.
      }
    } catch (_) {
      $("chat-status").textContent = "La conexión se interrumpió. Aún no sabemos el resultado; consultando el historial…";
    }
    try {
      const refreshed = await sync(true);
      if (!refreshed || !historyReady || retryRecord?.unknown) {
        $("chat-status").textContent = "El resultado todavía no está confirmado. Consulta el historial antes de reintentar; se conservará el mismo identificador.";
      } else {
        const stored = history.operaciones.find(o => o.id === payload.operacion_id);
        if (stored && ["COMPLETADA", "SOLO_TEXTO", "DESACTUALIZADA"].includes(stored.estado) && $("message-content").value.trim() === payload.contenido) $("message-content").value = "";
        if (operation || stored) $("chat-status").textContent = operationStatus(operation || stored);
      }
    } finally { chatBusy = false; controls(); }
  }
  async function retry() {
    if (chatBusy || mutationBusy || refreshBusy || !writable()) return;
    const previous = retryRecord;
    if (!previous) return;
    if (!await sync(true) || !historyReady) return;
    const op = history.operaciones.find(o => o.id === previous.operacion_id);
    if (op && ["COMPLETADA", "SOLO_TEXTO", "DESACTUALIZADA"].includes(op.estado)) {
      retryRecord = null; $("chat-status").textContent = operationStatus(op); controls(); return;
    }
    if (op?.estado === "EN_CURSO" && new Date(op.vence_en).getTime() > Date.now()) {
      $("chat-status").textContent = operationStatus(op); return;
    }
    if ((!op && previous.revision !== selected.revision) || (op && op.revision_reservada !== selected.revision)) {
      report("El contexto cambió. El mensaje anterior se conserva; continúa editando o escribe un mensaje distinto.");
      retryRecord = null; controls(); return;
    }
    await send({operacion_id: previous.operacion_id, revision: previous.revision, contenido: previous.contenido});
  }

  $("create-form").addEventListener("submit", async e => {
    e.preventDefault(); if (mutationBusy || chatBusy || listBusy || createUnknown || !companyReady) return;
    const title = $("request-title"); title.setCustomValidity(!title.value.trim() ? "Escribe un título sin usar solo espacios." : "");
    if (!$("create-form").reportValidity()) return;
    mutationBusy = true; controls(); let created = null;
    try {
      const {response, data} = await write(base, {titulo: title.value.trim()});
      if (response.ok) { created = data; title.value = ""; report("Solicitud creada en BORRADOR.", false); }
      else fail(response);
    } catch (_) {
      createUnknown = true; offset = 0;
      report("No se pudo confirmar la creación. Actualiza el listado y busca el título antes de volver a crearla.");
    } finally { mutationBusy = false; controls(); }
    if (created) { offset = 0; await list(); await navigate(created.id); }
  });
  $("request-title").addEventListener("input", () => $("request-title").setCustomValidity(""));
  $("previous-page").addEventListener("click", async () => { if (offset > 0 && !listBusy) { offset -= 20; await list(); } });
  $("next-page").addEventListener("click", async () => { if (pageLength === 20 && !listBusy) { offset += 20; await list(); } });
  $("refresh-list").addEventListener("click", list);
  $("refresh-request").addEventListener("click", () => sync(true));
  $("reset-context").addEventListener("click", () => { if (ready && !mutationBusy && !refreshBusy) { loadForm(); controls(); } });
  $("review-conflict").addEventListener("click", () => { if (ready && !refreshBusy) { needsReview = false; controls(); } });
  for (const key of fields) $(`context-${key}`).addEventListener("input", () => {
    dirty = formChanged(); delete adopted[key]; $("confirm-check").checked = false; source(key); controls();
  });
  $("context-form").addEventListener("submit", e => {
    e.preventDefault(); if (!$("context-form").reportValidity() || !selected) return;
    const datos = formData();
    if (selected.contexto_actual && !formChanged()) { dirty = false; controls(); return; }
    return mutate("/context", {revision: selected.revision, datos}, "PUT");
  });
  $("confirm-check").addEventListener("change", controls);
  $("confirm-context").addEventListener("click", () => {
    if (!$("confirm-context").disabled) return mutate("/confirm", {revision: selected.revision, version: selected.contexto_actual.version});
  });
  $("submit-request").addEventListener("click", () => {
    if (!$("submit-request").disabled) return mutate("/submit", {revision: selected.revision});
  });
  async function analyze(text) {
    if (interviewBlocked() || !$("context-form").reportValidity()) return;
    if (!window.crypto?.randomUUID) { report("Se requiere una conexión segura para analizar. Puedes guardar tu borrador."); return; }
    if (dirty) {
      const datos = formData();
      if (!await mutate("/context", {revision: selected.revision, datos}, "PUT")) return;
    }
    return send({revision: selected.revision, operacion_id: window.crypto.randomUUID(), contenido: text});
  }
  $("analyze-context").addEventListener("click", () => analyze("Analiza el contexto empresarial guardado, ofrece orientación preliminar y pregunta por la información pendiente."));
  $("send-message").addEventListener("click", async e => {
    e.preventDefault(); if ($("send-message").disabled) return;
    const input = $("message-content"), text = input.value.trim();
    input.setCustomValidity(!text ? "Escribe un mensaje sin usar solo espacios." : "");
    if (!input.reportValidity()) return;
    if (retryRecord && retryRecord.contenido === text) return retry();
    if (!window.crypto?.randomUUID) { report("El navegador requiere una conexión segura para generar el identificador. Puedes seguir editando."); return; }
    return analyze(text);
  });
  $("message-content").addEventListener("input", () => $("message-content").setCustomValidity(""));
  $("retry-message").addEventListener("click", retry);
  window.addEventListener("hashchange", () => {
    if (chatBusy || mutationBusy || refreshBusy) { window.history.replaceState(null, "", selected ? `#${selected.id}` : ""); return; }
    const id = window.location.hash.slice(1); if (id) return navigate(id);
  });
  window.addEventListener("beforeunload", e => { if (dirty || chatBusy) { e.preventDefault(); e.returnValue = ""; } });
  async function initialize() {
    controls();
    try {
      const company = await Continuity.api("/auth/companies/me");
      if (company.response.status === 404) { $("company-required").hidden = false; return; }
      if (!company.response.ok) { fail(company.response); return; }
      companyReady = true; $("requests-content").hidden = false;
      await list();
      const id = window.location.hash.slice(1); if (id) await navigate(id);
    } catch (_) { report("No se pudo comprobar tu empresa. Recarga la página para volver a intentarlo."); }
    finally { controls(); }
  }
  initialize();
})();
