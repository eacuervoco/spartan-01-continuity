/* Simulador académico RF03. Ninguna comprobación ejecuta el backend publicado. */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {load, capture, snapshots} = require('./rf01-rf02.test.cjs');
const complete = model => {
  for(const [key,value] of Object.entries({actividad_proceso:'Soporte técnico',problema:'Solicitudes dispersas',objetivo:'Organizar la atención'}))model.edit(key,value);
};
const input = (app,id,value) => { const node=app.elements.get(id); node.value=value; node.oninput?.(); };
const click = (app,id) => app.elements.get(id).click();
const html = app => app.elements.get('rf03-host').innerHTML;
const startUI = () => { const app=load();app.go('requisitos/RF03/E');return app; };
const createUI = (app,title='Atención de soporte') => { input(app,'rf03-title',title);app.submit('rf03-create'); };

test('RF03 navegación: seis apartados, sesión ficticia, aviso y fuentes permanentes',()=>{
  const app=startUI();
  for(const part of 'ABCDEF') {
    app.go('requisitos/RF03/'+part);
    assert.equal((app.html().match(/<h1>/g)||[]).length,1);
    assert.equal((app.html().match(/<h2>[A-F]\. /g)||[]).length,6);
    assert.equal(app.elements.get('apartado-'+part).scrolled,true);
    assert.equal(app.nav.find(a=>a.hash==='#requisitos/RF03').attrs['aria-current'],'page');
    assert.match(app.html(),/Incremento complementario/);
    assert.match(html(app),/Demostración académica simulada\. La implementación real de RF03 está disponible en el repositorio de ContinuitY/);
    assert.match(app.html(),/4dae994570ed104ae9abd43aecc294183bcd920b\/app\/core\/request_models.py/);
    capture(app);
  }
  const index=fs.readFileSync(path.join(__dirname,'../index.html'),'utf8');
  assert.match(index,/<a href="#requisitos\/RF03">RF03 · Entrevista IA<\/a>/);
  app.go('implementacion');assert.doesNotMatch(app.html(),/actividad 2|no se acredita su continuidad|La delimitación permite presentar/);
});

test('RF03 modelo: creación, límites, consulta y borradores por solicitud',()=>{
  const m=new (load().window.RF03Demo)();
  for(const title of ['', '  ', 'x'.repeat(151), 'a\0b'])assert.throws(()=>m.create(title),/Título/);
  const first=m.create('  Primera  ');assert.equal(first.title,'Primera');
  m.edit('problema','  Borrador local  ');
  const second=m.create('x'.repeat(150));
  assert.equal(m.requests.length,2);assert.equal(second.state,'BORRADOR');
  m.open(first.id);assert.equal(m.current().draft.problema,'  Borrador local  ');
  assert.throws(()=>m.open(999),/no encontrada/);
  m.edit('problema','x'.repeat(4001));assert.throws(()=>m.save(),/4000/);
  assert.equal(m.current().versions.length,0);
  m.edit('problema','x'.repeat(4000));m.save();assert.equal(m.current().versions[0].data.problema.length,4000);
  assert.equal(m.current().versions[0].data.presupuesto,null);
});

test('RF03 entrevista: respuesta predeterminada, adopción, descarte y protección de edición',()=>{
  const m=new (load().window.RF03Demo)();m.create('Entrevista');
  assert.throws(()=>m.interview('Problema ficticio',true),/Inicia/);m.start();
  assert.throws(()=>m.interview(' ',true),/obligatorio/);
  assert.throws(()=>m.interview('x'.repeat(2001),true),/2000/);
  m.interview('Se pierden solicitudes',true);
  assert.equal(m.current().messages.length,2);
  assert.match(m.current().messages[1].text,/predefinida/);
  m.edit('problema','Mi texto');assert.throws(()=>m.adopt('problema'),/Se conservó tu contenido/);
  assert.equal(m.current().draft.problema,'Mi texto');
  m.adopt('actividad_proceso');assert.match(m.current().draft.actividad_proceso,/TecniRed/);
  m.discard('objetivo');assert.throws(()=>m.adopt('objetivo'),/descartada/);
  assert.equal(m.current().draft.objetivo,'');assert.equal(m.current().versions.length,0);
  m.save();assert.throws(()=>m.adopt('problema'),/desactualizada/);
});

test('RF03 reglas: envío incompleto rechazado, confirmación explícita y nueva versión',()=>{
  const m=new (load().window.RF03Demo)();m.create('Manual');
  assert.throws(()=>m.send(),/faltan campos mínimos/);
  m.save();assert.throws(()=>m.confirm(true),/Completa/);
  complete(m);m.save();assert.throws(()=>m.confirm(false),/Marca/);
  assert.throws(()=>m.send(),/confirma/);
  m.confirm(true);assert.equal(m.current().state,'BORRADOR');
  assert.throws(()=>m.confirm(true),/ya está confirmada/);
  m.edit('objetivo','Objetivo revisado');assert.throws(()=>m.send(),/confirma/);
  m.save();assert.equal(m.current().versions[1].state,'CONFIRMADO');
  assert.equal(m.current().versions[2].state,'BORRADOR');
  assert.throws(()=>m.send(),/confirma/);m.confirm(true);m.send();
  assert.equal(m.current().state,'RECIBIDA');
  for(const fn of [()=>m.edit('problema','Otro'),()=>m.save(),()=>m.confirm(true),()=>m.send(),()=>m.start(),()=>m.interview('Texto',true),()=>m.discard('problema'),()=>m.adopt('problema')])assert.throws(fn,/solo consulta/);
});

test('RF03 UI: entrevista, propuestas, guardado, confirmación y envío independiente',()=>{
  const app=startUI();createUI(app);
  assert.equal(app.elements.get('rf03-send').disabled,true);
  click(app,'rf03-send');assert.match(app.elements.get('rf03-feedback').textContent,/faltan campos mínimos/);
  click(app,'rf03-start');input(app,'rf03-message','Se pierden solicitudes');app.submit('rf03-chat');
  assert.match(html(app),/IA simulada · respuesta predeterminada/);capture(app);
  input(app,'rf03-problema','Texto que debo conservar');
  click(app,'rf03-adopt-problema');assert.match(app.elements.get('rf03-feedback').textContent,/Se conservó tu contenido/);
  assert.equal(app.elements.get('rf03-problema').value,'Texto que debo conservar');
  click(app,'rf03-adopt-actividad_proceso');click(app,'rf03-discard-objetivo');
  assert.doesNotMatch(html(app),/id="rf03-adopt-objetivo"/);
  input(app,'rf03-objetivo','Organizar el soporte');app.submit('rf03-context');capture(app);
  assert.match(html(app),/Versión 1 · BORRADOR/);
  assert.equal(app.elements.get('rf03-confirm').disabled,true);
  const check=app.elements.get('rf03-confirm-check');check.checked=true;check.onchange();
  assert.equal(app.elements.get('rf03-confirm').disabled,false);click(app,'rf03-confirm');capture(app);
  assert.match(html(app),/Versión 1 · CONFIRMADO/);assert.match(html(app),/>BORRADOR<\/p>/);
  assert.equal(app.elements.get('rf03-send').disabled,false);
  click(app,'rf03-send');assert.match(html(app),/Solicitud RECIBIDA/);
  assert.doesNotMatch(html(app),/id="rf03-context"|id="rf03-send"|id="rf03-chat"/);capture(app);
  click(app,'rf03-open-1');assert.match(html(app),/Texto que debo conservar/);
});

test('RF03 UI: IA no disponible, alternativa manual, edición tras confirmar y versiones',()=>{
  const app=startUI();createUI(app,'Manual sin IA');click(app,'rf03-start');
  input(app,'rf03-message','No hay trazabilidad');app.elements.get('rf03-unavailable').checked=true;app.submit('rf03-chat');
  assert.match(app.elements.get('rf03-feedback').textContent,/no disponible/);
  for(const [key,value] of Object.entries({actividad_proceso:'Soporte',problema:'Casos dispersos',objetivo:'Trazabilidad'}))input(app,'rf03-'+key,value);
  app.submit('rf03-context');
  app.elements.get('rf03-confirm-check').checked=true;app.elements.get('rf03-confirm-check').onchange();click(app,'rf03-confirm');
  input(app,'rf03-objetivo','Trazabilidad revisada');assert.equal(app.elements.get('rf03-send').disabled,true);
  click(app,'rf03-send');assert.match(app.elements.get('rf03-feedback').textContent,/confirma/);
  app.submit('rf03-context');assert.match(html(app),/Versión 2 · BORRADOR/);capture(app);
  assert.equal(app.elements.get('rf03-send').disabled,true);
  app.elements.get('rf03-confirm-check').checked=true;app.elements.get('rf03-confirm-check').onchange();click(app,'rf03-confirm');click(app,'rf03-send');capture(app);
  assert.match(html(app),/Solicitud RECIBIDA/);assert.match(html(app),/Trazabilidad revisada/);
});

test('RF03 UI: reanudar, escape seguro, recarga y reinicio sin persistencia',()=>{
  const app=startUI();createUI(app,'<img src=x onerror=alert(1)>');
  input(app,'rf03-problema','<script>alert(1)</script>');
  app.go('requisitos/RF01');app.go('requisitos/RF03');
  assert.equal(app.elements.get('rf03-problema').value,'<script>alert(1)</script>');
  createUI(app,'Segunda');click(app,'rf03-open-1');assert.equal(app.elements.get('rf03-problema').value,'<script>alert(1)</script>');
  app.submit('rf03-context');assert.match(html(app),/&lt;script&gt;/);assert.match(html(app),/&lt;img/);
  assert.doesNotMatch(html(app),/<script>|<img/);capture(app);
  assert.equal(app.storage.size,0);
  const source=fs.readFileSync(path.join(__dirname,'../js/rf03.js'),'utf8');
  assert.doesNotMatch(source,/localStorage|sessionStorage|indexedDB|fetch\s*\(|XMLHttpRequest|WebSocket/);
  const reloaded=startUI();assert.match(html(reloaded),/Aún no hay solicitudes/);
  click(app,'rf03-reset');assert.match(html(app),/Aún no hay solicitudes/);capture(app);
  assert.doesNotMatch(html(app),/&lt;img|alert\(1\)/);assert.equal(app.storage.size,0);
});

if (require.main === module)process.on('beforeExit',()=>{
  if(process.argv.includes('--snapshots'))fs.writeFileSync(process.argv[process.argv.indexOf('--snapshots')+1],JSON.stringify(snapshots));
});
