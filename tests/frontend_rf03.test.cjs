// DOM/API simulados. No es E2E de navegador ni prueba de renderizado.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
const OP = '00000000-0000-4000-8000-000000000001';
const keys = ['actividad_proceso', 'problema', 'objetivo', 'impacto', 'restricciones', 'recursos', 'presupuesto'];
const datos = {actividad_proceso: 'Atención', problema: 'Casos perdidos', objetivo: 'Seguimiento', impacto: null, restricciones: null, recursos: null, presupuesto: null};
const context = (estado = 'BORRADOR', version = 1) => ({id: `contexto-${version}`, version, estado, datos: {...datos}, creado_en: '2026-11-19T12:00:00Z', confirmado_en: estado === 'CONFIRMADO' ? '2026-11-19T12:10:00Z' : null, confirmado_por: 'cliente'});
const solicitud = (revision = 1, contexto = null, estado = 'BORRADOR') => ({id: ID, titulo: '<img src=x onerror=alert(1)>', estado, revision, creado_en: '2026-11-19T12:00:00Z', contexto_actual: contexto, contextos: contexto ? [contexto] : [], eventos: [{tipo: 'CREADA', fecha: '2026-11-19T12:00:00Z', estado: 'BORRADOR'}]});
const operacion = (estado = 'COMPLETADA', extra = {}) => ({id: OP, revision_entrada: 1, revision_reservada: 2, intentos: 1, estado, vence_en: '2099-01-01T00:00:00Z', codigo_error: null, resultado: estado === 'COMPLETADA' ? {respuesta: 'Gracias', contexto_candidato: {}, pendientes: []} : null, ...extra});
const historial = (revision = 1, operaciones = [], extra = {}) => ({revision, operaciones, mensajes: operaciones.flatMap(o => [{id: 'cliente-msg', operacion_id: o.id, emisor: 'CLIENTE', contenido: 'Se pierden casos', fecha: '2026-11-19T12:00:00Z'}, ...(['COMPLETADA','SOLO_TEXTO','DESACTUALIZADA'].includes(o.estado) ? [{id:'ia-msg', operacion_id:o.id, emisor:'IA',contenido:'<script>alert(1)</script>',fecha:'2026-11-19T12:01:00Z'}] : [])]), ...extra});
function response(status, data = {}) { return {status, ok: status >= 200 && status < 300, json: async () => data}; }
class Element {
  constructor(tag = 'div') { this.tagName = tag; this.children = []; this.handlers = {}; this.attrs = {}; this.hidden = false; this.disabled = false; this.value = ''; this.checked = false; this._text = ''; this.classList = {toggle() {}}; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this._text = ''; this.children = [...items]; }
  addEventListener(event, fn) { this.handlers[event] = fn; }
  setAttribute(k, v) { this.attrs[k] = v; }
  setCustomValidity(v) { this.validationMessage = v; }
  reportValidity() { return !this.validationMessage && this.value.length <= (this.maxLength || Infinity); }
  focus() { this.focused = true; }
}
const flush = () => new Promise(resolve => setImmediate(resolve));
async function setup({s = null, h = null, company = response(200, {}), listing = [], listReply = null} = {}) {
  const nodes = new Map(), calls = [], replies = [], redirects = [], events = {}, confirmations = [];
  const get = id => { if (!nodes.has(id)) nodes.set(id, new Element()); return nodes.get(id); };
  const html = fs.readFileSync('app/templates/requests.html', 'utf8');
  for (const match of html.matchAll(/<[^>]+id="([^"]+)"[^>]*>/g)) get(match[1]).hidden = /\shidden[\s>]/.test(match[0]);
  const inputs = {'create-form': [get('request-title')], 'context-form': keys.map(k => get(`context-${k}`))};
  for (const [form, controls] of Object.entries(inputs)) {
    get(form).reportValidity = () => controls.every(c => !c.validationMessage && (!c.required || c.value.trim()) && c.value.length <= c.maxLength);
  }
  Object.assign(get('request-title'), {required: true, maxLength: 150});
  Object.assign(get('message-content'), {required: false, maxLength: 2000});
  keys.forEach(k => Object.assign(get(`context-${k}`), {maxLength: 4000}));
  replies.push(company);
  if (company.ok) { replies.push(listReply || response(200, listing)); if (s) replies.push(response(200, s), response(200, h || historial(s.revision))); }
  let uuidCount = 0;
  const location = {hash: s ? `#${s.id}` : '', replace: p => redirects.push(p)};
  const window = {location, confirm: text => { confirmations.push(text); return window.confirmResult !== false; }, crypto: {randomUUID: () => `00000000-0000-4000-8000-${String(++uuidCount).padStart(12, '0')}`},
    history: {pushState(a, b, url) { location.hash = url; }, replaceState(a, b, url) { location.hash = url; }},
    addEventListener: (event, handler) => { events[event] = handler; }};
  const ctx = vm.createContext({window, document: {querySelector: selector => get(selector.slice(1)), createElement: tag => new Element(tag)},
    fetch: async (path, options) => {
      calls.push({path, options});
      if (path === '/auth/csrf') return response(200, {csrf_token: 'csrf-ficticio'});
      assert.ok(replies.length, `Respuesta sin preparar: ${path}`);
      let r = replies.shift();
      if (typeof r === 'function') r = r(path, options);
      if (r instanceof Error) throw r;
      return await r;
    }});
  vm.runInContext(fs.readFileSync('app/static/js/common.js', 'utf8'), ctx); ctx.Continuity = window.Continuity;
  vm.runInContext(fs.readFileSync('app/static/js/requests.js', 'utf8'), ctx);
  await flush();
  return {get, calls, replies, redirects, window, events, confirmations, uuidCount: () => uuidCount,
    call: (id, event = 'click') => get(id).handlers[event]({preventDefault() {}}),
    input(id, value) { get(id).value = value; return get(id).handlers.input?.(); },
    refresh(s, h = historial(s.revision)) { replies.push(response(200, s), response(200, h)); return get('refresh-request').handlers.click(); }};
}
const posts = a => a.calls.filter(c => c.options.method === 'POST' || c.options.method === 'PUT');
const buttons = el => el.children.flatMap(c => c.tagName === 'button' ? [c] : buttons(c));

test('creación, listado literal, navegación y CSRF sin empresa del navegador', async () => {
  const a = await setup();
  a.input('request-title', ' Nueva solicitud ');
  a.replies.push(response(201, solicitud()), response(200, [solicitud()]), response(200, solicitud()), response(200, historial()));
  await a.call('create-form', 'submit');
  assert.equal(posts(a).length, 1);
  const request = posts(a)[0];
  assert.deepEqual(JSON.parse(request.options.body), {titulo: 'Nueva solicitud'});
  assert.equal(request.options.headers['X-CSRF-Token'], 'csrf-ficticio');
  assert.equal(request.options.credentials, 'same-origin');
  assert.equal(a.get('detail-title').textContent, solicitud().titulo);
  assert.ok(a.get('request-list').textContent.includes(solicitud().titulo));
  assert.equal(a.window.location.hash, `#${ID}`);
});

test('paginación simple conserva límite y offset', async () => {
  const a = await setup({listing: Array(20).fill(solicitud())});
  assert.equal(a.get('next-page').disabled, false);
  a.replies.push(response(200, [])); await a.call('next-page');
  assert.equal(a.calls.at(-1).path, '/auth/requests?limite=20&offset=20');
  assert.equal(a.get('previous-page').disabled, false);
  a.replies.push(response(200, [solicitud()])); await a.call('previous-page');
  assert.ok(a.calls.at(-1).path.endsWith('offset=0'));
});

test('recargar con UUID recupera historial sin POST ni almacenamiento local', async () => {
  const a = await setup({s: solicitud(2), h: historial(2, [operacion()])});
  assert.equal(posts(a).length, 0);
  assert.ok(a.get('messages').textContent.includes('<script>alert(1)</script>'));
  assert.equal(a.get('send-message').disabled, false);
});

test('manual: guardar, confirmar explícitamente y enviar; RECIBIDA en lectura', async () => {
  const a = await setup({s: solicitud()});
  for (const k of keys.slice(0, 3)) a.input(`context-${k}`, datos[k]);
  const c = context(); a.replies.push(response(200, solicitud(2, c)), response(200, []));
  await a.call('context-form', 'submit');
  assert.equal(posts(a).length, 1);
  assert.equal(JSON.parse(posts(a)[0].options.body).datos.presupuesto, null);
  assert.equal(a.get('confirm-context').disabled, true);
  assert.equal(a.get('submit-request').disabled, true);
  a.get('confirm-check').checked = true; a.call('confirm-check', 'change');
  a.replies.push(response(200, solicitud(3, context('CONFIRMADO'))), response(200, []));
  await a.call('confirm-context');
  assert.equal(JSON.parse(posts(a)[1].options.body).version, 1);
  assert.equal(a.get('submit-request').disabled, false);
  a.replies.push(response(200, solicitud(4, context('CONFIRMADO'), 'RECIBIDA')), response(200, []));
  await a.call('submit-request');
  assert.equal(posts(a).length, 3);
  assert.equal(a.get('context-form').hidden, true); assert.equal(a.get('chat-form').hidden, true);
  assert.equal(a.get('confirmation-actions').hidden, true);
  assert.ok(a.get('context-summary').textContent.includes('Información que nos compartiste'));
});

test('guardar borrador incompleto no habilita confirmación ni envío', async () => {
  const a = await setup({s: solicitud()});
  a.input('context-problema', 'Problema');
  const c = context(); c.datos.actividad_proceso = null;
  a.replies.push(response(200, solicitud(2, c)), response(200, []));
  await a.call('context-form', 'submit');
  assert.equal(a.get('confirm-check').disabled, true);
  assert.equal(a.get('submit-request').disabled, true);
  assert.ok(a.get('context-summary').textContent.includes('Todavía no tenemos esta información'));
});

test('previene doble envío durante inferencia sin timeout frontend; manual disponible', async () => {
  const a = await setup({s: solicitud()}); a.input('message-content', 'Se pierden casos');
  let resolve; a.replies.push(new Promise(r => { resolve = r; }));
  const pending = a.call('send-message'); await flush();
  assert.equal(a.get('send-message').disabled, true);
  assert.equal(a.get('context-fields').disabled, false);
  assert.ok(a.get('chat-status').textContent.includes('varios minutos'));
  await a.call('send-message'); assert.equal(posts(a).length, 1);
  assert.equal(posts(a)[0].options.signal, undefined);
  a.replies.push(response(200, solicitud(2)), response(200, historial(2, [operacion()])));
  resolve(response(200, operacion())); await pending;
  assert.equal(a.get('message-content').value, ''); assert.equal(a.uuidCount(), 1);
});

test('respuesta HTTP perdida se recupera con GET, sin reenviar ni conservar texto para duplicarlo', async () => {
  const a = await setup({s: solicitud()}); a.input('message-content', 'Se pierden casos');
  a.replies.push(new Error('red'), response(200, solicitud(2)), response(200, historial(2, [operacion()])));
  await a.call('send-message');
  assert.equal(posts(a).length, 1); assert.equal(a.get('message-content').value, '');
  assert.equal(a.get('retry-message').hidden, true);
});

test('resultado desconocido no genera UUID nuevo: GET antes de reintentar el mismo cuerpo', async () => {
  const a = await setup({s: solicitud()}); a.input('message-content', 'Se pierden casos');
  a.replies.push(new Error('red'), response(200, solicitud()), response(200, historial()));
  await a.call('send-message');
  assert.equal(a.get('send-message').disabled, true);
  a.replies.push(response(200, solicitud()), response(200, historial()), response(200, operacion()),
    response(200, solicitud(2)), response(200, historial(2, [operacion()])));
  await a.call('retry-message');
  assert.equal(posts(a).length, 2); assert.deepEqual(JSON.parse(posts(a)[0].options.body), JSON.parse(posts(a)[1].options.body));
  assert.equal(a.uuidCount(), 1);
});

test('recarga EN_CURSO consulta antes de reintentar y no duplica una inferencia activa', async () => {
  const h = historial(2, [operacion('EN_CURSO')]);
  const a = await setup({s: solicitud(2), h});
  assert.equal(a.get('send-message').disabled, true);
  await a.refresh(solicitud(2), h);
  a.replies.push(response(200, solicitud(2)), response(200, h)); await a.call('retry-message');
  assert.equal(posts(a).length, 0); assert.ok(a.get('chat-status').textContent.includes('en curso'));
});

test('timeout conserva mensaje y reintento tras recarga usa revisión e identificador originales', async () => {
  const error = operacion('ERROR', {codigo_error: 'TIMEOUT'});
  const a = await setup({s: solicitud(2), h: historial(2, [error])});
  assert.ok(a.get('chat-status').textContent.includes('agotó'));
  a.replies.push(response(200, solicitud(2)), response(200, historial(2, [error])), response(200, operacion()),
    response(200, solicitud(2)), response(200, historial(2, [operacion()])));
  await a.call('retry-message');
  const body = JSON.parse(posts(a)[0].options.body);
  assert.equal(body.revision, 1); assert.equal(body.operacion_id, OP); assert.equal(a.uuidCount(), 0);
});

test('respuesta parcial se diferencia de contexto estructurado válido', async () => {
  const a = await setup({s: solicitud()}); a.input('message-content', 'Se pierden casos');
  const op = operacion('SOLO_TEXTO', {codigo_error: 'RESPUESTA_INVALIDA'});
  a.replies.push(response(200, op), response(200, solicitud(2)), response(200, historial(2, [op])));
  await a.call('send-message');
  assert.ok(a.get('chat-status').textContent.includes('Respuesta parcial'));
  assert.equal(a.get('candidate-list').children.length, 0); assert.equal(a.get('context-fields').disabled, false);
  a.input('context-problema', 'Aclaración incorporada manualmente');
  const c = context(); c.datos.problema = 'Aclaración incorporada manualmente';
  a.replies.push(response(200, solicitud(3, c)), response(200, []));
  await a.call('context-form', 'submit');
  assert.equal(JSON.parse(posts(a)[1].options.body).datos.problema, c.datos.problema);
  await a.refresh(solicitud(3, c));
  assert.equal(a.get('context-problema').value, c.datos.problema);
});

for (const status of [403, 422, 429, 502, 504]) test(`error HTTP ${status} no confirma ni envía automáticamente`, async () => {
  const a = await setup({s: solicitud()}); a.input('message-content', 'Se pierden casos');
  const op = [502,504].includes(status) ? operacion('ERROR', {codigo_error: status === 504 ? 'TIMEOUT' : 'NO_DISPONIBLE'}) : {};
  a.replies.push(response(status, op), response(200, solicitud(op.id ? 2 : 1)), response(200, historial(op.id ? 2 : 1, op.id ? [op] : [])));
  await a.call('send-message');
  assert.equal(posts(a).length, 1); assert.equal(a.get('context-fields').disabled, false);
  assert.equal(a.get('submit-request').disabled, true);
});

test('401 redirige y 404 de empresa pide registro sin consultar solicitudes', async () => {
  const una = await setup({company: response(401)});
  assert.deepEqual(una.redirects, ['/login']);
  const otra = await setup({company: response(404)});
  assert.equal(otra.get('company-required').hidden, false);
  assert.equal(otra.calls.length, 1);
});

test('404 al abrir solicitud no muestra detalle ni lo vuelve editable', async () => {
  const a = await setup(); a.replies.push(response(404));
  a.window.location.hash = `#${ID}`; await a.events.hashchange();
  assert.equal(a.get('request-detail').hidden, true);
  assert.ok(a.get('page-feedback').textContent.includes('no autorizada'));
});

test('409 recupera estado y conserva edición hasta revisión explícita', async () => {
  const a = await setup({s: solicitud(2, context())}); a.input('context-problema', 'Mi corrección');
  const c = context('BORRADOR', 2); c.datos.problema = 'Cambio de otra pestaña';
  a.replies.push(response(409), response(200, solicitud(3, c)), response(200, historial(3)));
  await a.call('context-form', 'submit');
  assert.equal(a.get('context-problema').value, 'Mi corrección');
  assert.equal(a.get('save-context').disabled, true); assert.equal(a.get('review-conflict').hidden, false);
  a.call('review-conflict'); assert.equal(a.get('save-context').disabled, false);
  a.replies.push(response(200, solicitud(4, context('BORRADOR', 3))), response(200, []));
  await a.call('context-form', 'submit');
  assert.equal(JSON.parse(posts(a)[1].options.body).revision, 3);
});

test('adopción inferida en campo vacío exige GET vigente y no guarda automáticamente', async () => {
  const op = operacion('COMPLETADA', {resultado: {contexto_candidato: {problema: {tipo: 'INFERIDO', valor: '<b>Problema inferido</b>'}}, pendientes: []}});
  const a = await setup({s: solicitud(2), h: historial(2, [op])});
  assert.ok(a.get('candidate-list').textContent.includes('Sugerencia de la IA, pendiente de revisión'));
  a.replies.push(response(200, solicitud(2)), response(200, historial(2, [op])));
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.equal(a.get('context-problema').value, '<b>Problema inferido</b>');
  assert.ok(a.get('source-problema').textContent.includes('Sugerencia de la IA, pendiente de revisión'));
  assert.equal(posts(a).length, 0);
  assert.equal(a.get('save-context').disabled, false);
});

test('propuesta que envejeció justo antes de adoptar no rellena el formulario', async () => {
  const op = operacion('COMPLETADA', {resultado: {contexto_candidato: {problema: {tipo: 'INFERIDO', valor: 'Inferencia'}}, pendientes: []}});
  const a = await setup({s: solicitud(2), h: historial(2, [op])});
  a.replies.push(response(200, solicitud(3)), response(200, historial(3, [op])));
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.equal(a.get('context-problema').value, ''); assert.equal(buttons(a.get('candidate-list'))[0].disabled, true);
});

test('historial caído no impide el formulario manual ni habilita chat sin consulta', async () => {
  const a = await setup({s: solicitud()});
  a.replies.push(response(200, solicitud()), response(500)); await a.call('refresh-request');
  assert.equal(a.get('context-fields').disabled, false); assert.equal(a.get('send-message').disabled, true);
});

test('creación incierta exige volver al listado antes de habilitar otro POST', async () => {
  const a = await setup(); a.input('request-title', 'Título único'); a.replies.push(new Error('red'));
  await a.call('create-form', 'submit');
  assert.equal(a.get('create-request').disabled, true);
  await a.call('create-form', 'submit'); assert.equal(posts(a).length, 1);
  a.replies.push(response(200, [solicitud()])); await a.call('refresh-list');
  assert.equal(a.get('create-request').disabled, false);
});

test('validaciones evitan espacios y exceso de longitud antes de escribir', async () => {
  const a = await setup({s: solicitud()});
  a.input('request-title', '  '); await a.call('create-form', 'submit');
  a.input('message-content', '  '); await a.call('send-message');
  a.input('context-problema', 'a'.repeat(4001)); await a.call('context-form', 'submit');
  assert.equal(posts(a).length, 0);
});

test('404 al refrescar elimina datos que ya no están autorizados', async () => {
  const a = await setup({s: solicitud(2, context()), h: historial(2, [operacion()])});
  a.replies.push(response(404)); await a.call('refresh-request');
  assert.equal(a.get('request-detail').hidden, true);
  assert.equal(a.get('messages').textContent, '');
  assert.equal(a.get('context-summary').textContent, '');
  assert.equal(a.get('context-problema').value, '');
  assert.equal(a.get('save-context').disabled, true);
});

test('doble guardado manual publica una sola versión y editar confirmada exige otra confirmación', async () => {
  const a = await setup({s: solicitud(3, context('CONFIRMADO'))});
  a.input('context-problema', 'Corrección');
  assert.equal(a.get('submit-request').disabled, true);
  let resolve; a.replies.push(new Promise(r => { resolve = r; }));
  const saving = a.call('context-form', 'submit'); await flush();
  await a.call('context-form', 'submit'); assert.equal(posts(a).length, 1);
  a.replies.push(response(200, []));
  resolve(response(200, solicitud(4, context('BORRADOR', 2)))); await saving;
  assert.equal(a.get('confirm-context').disabled, true); assert.equal(a.get('submit-request').disabled, true);
  assert.ok(a.get('context-version').textContent.includes('Versión 2'));
});

test('fallo al consultar un resultado incierto nunca autoriza un reenvío ciego', async () => {
  const a = await setup({s: solicitud()}); a.input('message-content', 'Se pierden casos');
  a.replies.push(new Error('POST interrumpido'), new Error('GET interrumpido'));
  await a.call('send-message');
  assert.equal(posts(a).length, 1);
  assert.equal(a.get('send-message').disabled, true);
  a.replies.push(new Error('GET interrumpido'));
  await a.call('retry-message'); assert.equal(posts(a).length, 1);
  assert.equal(a.uuidCount(), 1);
});

test('recargar RECIBIDA deja historial consultable y no permite mutaciones', async () => {
  const a = await setup({s: solicitud(5, context('CONFIRMADO'), 'RECIBIDA'), h: historial(5, [operacion()])});
  assert.equal(a.get('read-only-note').hidden, false);
  assert.equal(a.get('chat-form').hidden, true); assert.equal(a.get('context-form').hidden, true);
  assert.equal(a.get('confirmation-actions').hidden, true);
  assert.ok(a.get('messages').textContent.includes('IA'));
  await a.call('confirm-context'); await a.call('submit-request'); await a.call('send-message');
  assert.equal(posts(a).length, 0);
});

test('analizar guarda primero la edición y usa la revisión nueva sin copiar campos al chat', async () => {
  const a = await setup({s: solicitud()});
  a.input('context-problema', 'Pedidos extraviados');
  const c = context(); c.datos = {...datos, actividad_proceso: null, objetivo: null, problema: 'Pedidos extraviados'};
  a.replies.push(response(200, solicitud(2, c)), response(200, [solicitud(2, c)]),
    (path, options) => {
      assert.ok(path.endsWith('/messages'));
      const payload = JSON.parse(options.body);
      assert.equal(payload.revision, 2);
      assert.equal(payload.contenido.includes('Pedidos extraviados'), false);
      return response(200, operacion('COMPLETADA', {revision_entrada: 2, revision_reservada: 3}));
    }, response(200, solicitud(3, c)), response(200, historial(3)));
  await a.call('analyze-context');
  assert.deepEqual(posts(a).map(c => c.options.method), ['PUT', 'POST']);
  assert.equal(a.get('context-problema').value, 'Pedidos extraviados');
  assert.equal(a.get('confirm-context').disabled, true);
});

test('si guardar falla no invoca la IA y conserva la edición', async () => {
  const a = await setup({s: solicitud()});
  a.input('context-problema', 'Pedidos extraviados');
  a.replies.push(response(422));
  await a.call('analyze-context');
  assert.equal(posts(a).length, 1);
  assert.ok(posts(a)[0].path.endsWith('/context'));
  assert.equal(a.get('context-problema').value, 'Pedidos extraviados');
});

test('usar sugerencia opcional abre la sección antes del foco y conserva las otras respuestas', async () => {
  const c = context();
  const op = operacion('COMPLETADA', {resultado: {contexto_candidato: {
    recursos: {tipo: 'INFERIDO', valor: 'Dos computadores'}}, pendientes: []}});
  const a = await setup({s: solicitud(2, c), h: historial(2, [op])});
  a.replies.push(response(200, solicitud(2, c)), response(200, historial(2, [op])));
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.equal(a.get('optional-context').open, true);
  assert.equal(a.get('context-recursos').focused, true);
  assert.equal(a.get('context-recursos').value, 'Dos computadores');
  for (const key of keys.slice(0, 3)) assert.equal(a.get('context-' + key).value, datos[key]);
  assert.ok(a.get('source-recursos').textContent.includes('Sugerencia de la IA, pendiente de revisión'));
  assert.equal(posts(a).length, 0);
});

const propuesta = () => operacion('COMPLETADA', {resultado: {contexto_candidato: {
  problema: {tipo: 'INFERIDO', valor: 'Casos perdidos en sucursal'}}, pendientes: []}});

test('campo ocupado: muestra comparación, acepta, edita, guarda por CAS y recupera', async () => {
  const c = context(), op = propuesta();
  const a = await setup({s: solicitud(2, c), h: historial(2, [op])});
  assert.ok(a.get('candidate-list').textContent.includes('Contenido actual: Casos perdidos'));
  assert.ok(a.get('candidate-list').textContent.includes('Casos perdidos en sucursal'));
  assert.equal(buttons(a.get('candidate-list'))[0].disabled, false);
  a.replies.push(response(200, solicitud(2, c)), response(200, historial(2, [op])));
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.ok(a.confirmations[0].includes(c.datos.problema));
  assert.ok(a.confirmations[0].includes('Casos perdidos en sucursal'));
  assert.equal(a.get('context-problema').value, 'Casos perdidos en sucursal');
  assert.equal(posts(a).length, 0);
  a.input('context-problema', 'Casos perdidos en sucursal norte');
  const updated = context('BORRADOR', 2); updated.datos.problema = a.get('context-problema').value;
  const saved = solicitud(3, updated); saved.contextos = [c, updated];
  a.replies.push(response(200, saved), response(200, []));
  await a.call('context-form', 'submit');
  assert.equal(JSON.parse(posts(a)[0].options.body).revision, 2);
  assert.equal(JSON.parse(posts(a)[0].options.body).datos.problema, updated.datos.problema);
  assert.ok(a.get('context-version').textContent.includes('Versión 2'));
  assert.equal(a.get('submit-request').disabled, true);
  await a.refresh(saved);
  assert.equal(a.get('context-problema').value, updated.datos.problema);
  assert.ok(a.get('versions').textContent.includes(c.datos.problema));
});

test('cancelar reemplazo y descartar propuesta conservan incluso la edición sin guardar', async () => {
  const c = context(), op = propuesta();
  const a = await setup({s: solicitud(2, c), h: historial(2, [op])});
  a.input('context-problema', 'Texto manual pendiente');
  a.window.confirmResult = false;
  a.replies.push(response(200, solicitud(2, c)), response(200, historial(2, [op])));
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.equal(a.get('context-problema').value, 'Texto manual pendiente');
  await buttons(a.get('candidate-list'))[1].handlers.click();
  assert.equal(a.get('context-problema').value, 'Texto manual pendiente');
  assert.equal(buttons(a.get('candidate-list')).length, 0);
  await a.refresh(solicitud(2, c), historial(2, [op]));
  assert.equal(buttons(a.get('candidate-list')).length, 0);
  assert.equal(posts(a).length, 0);
});

test('sin cambio efectivo no envía guardado ni crea versión', async () => {
  const c = context(), op = propuesta(); op.resultado.contexto_candidato.problema.valor = c.datos.problema;
  const a = await setup({s: solicitud(2, c), h: historial(2, [op])});
  a.replies.push(response(200, solicitud(2, c)), response(200, historial(2, [op])));
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.equal(a.get('save-context').disabled, true);
  await a.call('context-form', 'submit');
  a.input('context-problema', 'Cambio temporal'); a.input('context-problema', c.datos.problema + '  ');
  assert.equal(a.get('save-context').disabled, true);
  await a.call('context-form', 'submit');
  assert.equal(posts(a).length, 0);
  assert.ok(a.get('context-version').textContent.includes('Versión 1'));
});

for (const codigo of ['TIMEOUT', 'NO_DISPONIBLE', 'RESPUESTA_INVALIDA']) test(`ERROR ${codigo} permite nueva aclaración independiente`, async () => {
  const error = operacion('ERROR', {id: '00000000-0000-4000-8000-999999999999', codigo_error: codigo});
  const a = await setup({s: solicitud(2, context()), h: historial(2, [error])});
  a.input('message-content', 'Nueva aclaración sobre la sucursal');
  assert.equal(a.get('send-message').disabled, false);
  const next = operacion('SOLO_TEXTO', {id: 'nueva-operacion', revision_entrada: 2, revision_reservada: 3});
  a.replies.push(response(200, next), response(200, solicitud(3, context())), response(200, historial(3, [error, next])));
  await a.call('send-message');
  assert.equal(posts(a).length, 1);
  const body = JSON.parse(posts(a)[0].options.body);
  assert.equal(body.revision, 2); assert.notEqual(body.operacion_id, error.id);
  assert.equal(body.contenido, 'Nueva aclaración sobre la sucursal');
  assert.equal(a.get('message-content').value, '');
  assert.equal(a.uuidCount(), 1);
});


test('RECIBIDA bloquea también la adopción de una propuesta de la misma revisión', async () => {
  const op = propuesta();
  const a = await setup({s: solicitud(2, context('CONFIRMADO'), 'RECIBIDA'), h: historial(2, [op])});
  assert.equal(buttons(a.get('candidate-list'))[0].disabled, true);
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.equal(a.get('context-problema').value, datos.problema);
  assert.equal(posts(a).length, 0);
});

test('campo ocupado conserva su texto si la propuesta envejece al consultar', async () => {
  const c = context(), op = propuesta();
  const a = await setup({s: solicitud(2, c), h: historial(2, [op])});
  a.replies.push(response(200, solicitud(3, c)), response(200, historial(3, [op])));
  await buttons(a.get('candidate-list'))[0].handlers.click();
  assert.equal(a.get('context-problema').value, c.datos.problema);
  assert.equal(a.confirmations.length, 0);
  assert.equal(posts(a).length, 0);
  assert.ok(a.get('page-feedback').textContent.includes('estado actual'));
});

test('EN_CURSO descubierto al refrescar prevalece sobre un ERROR previo', async () => {
  const error = operacion('ERROR');
  const a = await setup({s: solicitud(2), h: historial(2, [error])});
  const active = operacion('EN_CURSO', {id: 'otra-operacion', revision_entrada: 2, revision_reservada: 3});
  await a.refresh(solicitud(3), historial(3, [error, active]));
  assert.equal(a.get('send-message').disabled, true);
  assert.equal(a.get('analyze-context').disabled, true);
  a.replies.push(response(200, solicitud(3)), response(200, historial(3, [error, active])));
  await a.call('retry-message');
  assert.equal(posts(a).length, 0);
  assert.ok(a.get('chat-status').textContent.includes('en curso'));
});

test('solo muestra campos con propuesta y conserva orientación en la conversación sin editar datos', async () => {
  const op = propuesta();
  const orientacion = 'Necesidad: seguimiento. Ideas preliminares: registrar casos y revisar pendientes. ¿Cómo los registran?';
  const h = historial(2, [op]); h.mensajes[1].contenido = orientacion;
  const a = await setup({s: solicitud(2, context()), h});
  assert.equal(a.get('candidate-list').children.length, 1);
  assert.equal(buttons(a.get('candidate-list')).length, 2);
  assert.equal(a.get('candidate-list').textContent.includes('Sin información propuesta'), false);
  assert.ok(a.get('candidate-list').textContent.includes('Contenido actual: Casos perdidos'));
  assert.ok(a.get('messages').textContent.includes(orientacion));
  assert.equal(a.get('context-problema').value, datos.problema);
  assert.equal(posts(a).length, 0);
  await buttons(a.get('candidate-list'))[1].handlers.click();
  assert.equal(a.get('candidate-list').children.length, 0);
  assert.ok(a.get('candidate-note').textContent.includes('No hay propuestas'));
  assert.equal(a.get('context-problema').value, datos.problema);
  assert.ok(a.get('messages').textContent.includes(orientacion));
});

for (const estado of ['COMPLETADA', 'SOLO_TEXTO']) test(`${estado} sin propuestas permite continuar manualmente`, async () => {
  const a = await setup({s: solicitud(2, context()), h: historial(2, [operacion(estado)])});
  assert.equal(a.get('candidate-section').hidden, false);
  assert.equal(a.get('candidate-list').children.length, 0);
  assert.equal(buttons(a.get('candidate-list')).length, 0);
  assert.ok(a.get('candidate-note').textContent.includes('No hay propuestas'));
  assert.ok(a.get('candidate-note').textContent.includes('formulario'));
  assert.equal(a.get('context-fields').disabled, false);
  a.input('context-problema', 'Aclaración manual');
  assert.equal(a.get('save-context').disabled, false);
});
