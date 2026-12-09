"""RF03: HTML, JS simulado e integración HTTP memory. No equivale a E2E de navegador."""
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess

from fastapi.testclient import TestClient
import pytest

from app.core.interview_service import EntrevistaService
from app.main import create_app
from test_interview_service import FakeLLM, salida
from test_requests_api import entrar

ROOT = Path(__file__).resolve().parents[1]


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


def test_html_semantico_accesible_y_sin_codigo_inline():
    html = (ROOT / 'app/templates/requests.html').read_text()
    elements = Elements(html).elements
    ids = [attrs['id'] for _, attrs in elements if 'id' in attrs]
    assert len(ids) == len(set(ids))
    assert sum(tag == 'h1' for tag, _ in elements) == 1
    assert '<html lang="es">' in html and '<meta charset="UTF-8">' in html
    assert '<meta name="viewport"' in html and 'Saltar al contenido' in html
    labels = {a['for'] for t, a in elements if t == 'label'}
    for tag, attrs in elements:
        if tag in ('input', 'textarea'):
            assert attrs['id'] in labels
        if tag == 'textarea':
            assert int(attrs['maxlength']) in (2000, 4000)
        for key in ('aria-describedby', 'aria-labelledby'):
            assert all(id_ in ids for id_ in attrs.get(key, '').split())
    assert sum(a.get('aria-live') == 'polite' for _, a in elements) >= 3
    assert '<script>' not in html and '<style' not in html and 'onclick=' not in html
    js = (ROOT / 'app/static/js/requests.js').read_text()
    for api in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'localStorage', 'sessionStorage', 'AbortController', 'setTimeout('):
        assert api not in js
    assert 'textContent' in js and 'randomUUID' in js
    forms = [a['id'] for t, a in elements if t == 'form']
    assert forms == ['create-form', 'context-form']
    attrs = {a['id']: a for _, a in elements if 'id' in a}
    assert attrs['save-context']['form'] == 'context-form'
    assert attrs['send-message']['type'] == attrs['analyze-context']['type'] == 'button'
    assert '/static/css/login.css' in html and 'class="brand-icon"' in html
    assert 'Cuéntanos qué necesitas' in html and 'Confirma y envía' in html
    assert 'max-width:850px' in (ROOT / 'app/static/css/requests.css').read_text()


def test_js_rf03_con_dom_simulado():
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node no disponible; no se instala automáticamente')
    r = subprocess.run([node, 'tests/frontend_rf03.test.cjs'], cwd=ROOT,
                       text=True, capture_output=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('CONTINUITY_STORAGE', 'memory')
    monkeypatch.setenv('CONTINUITY_ENV', 'production')
    app = create_app()
    fake = FakeLLM(salida(contexto_candidato={'problema': {'valor': 'Casos perdidos', 'tipo': 'INFERIDO'}}))
    app.state.entrevista_service = EntrevistaService(app.state.solicitud_service, app.state.entrevistas, fake)
    with TestClient(app, base_url='https://testserver') as c:
        yield c


def test_pagina_bajo_cookie_auth_protegida_y_recursos(client):
    r = client.get('/auth/requests/ui', follow_redirects=False)
    assert r.status_code == 303 and r.headers['location'] == '/login'
    entrar(client)
    r = client.get('/auth/requests/ui')
    assert r.status_code == 200 and r.headers['cache-control'] == 'no-store'
    assert '<h1>Mis solicitudes</h1>' in r.text
    assert 'href="/auth/requests/ui"' in client.get('/access').text
    for path in ('/static/js/requests.js', '/static/css/requests.css'):
        assert client.get(path).status_code == 200


def test_flujo_http_completo_chat_revision_confirmacion_y_recibida(client):
    h = entrar(client)
    assert client.get('/access').status_code == client.get('/auth/companies/me').status_code == 200
    assert client.get('/auth/requests/ui').status_code == 200
    s = client.post('/auth/requests', headers=h, json={'titulo': 'Soporte empresarial'}).json()
    ruta = '/auth/requests/' + s['id']
    assert client.get('/auth/requests').json()[0]['id'] == s['id']
    op = client.post(ruta + '/messages', headers=h, json={'revision': 1,
                      'operacion_id': 'f1111111-1111-4111-8111-111111111111', 'contenido': 'Se pierden casos'})
    assert op.status_code == 200 and op.json()['estado'] == 'COMPLETADA'
    assert len(client.get(ruta + '/messages').json()['mensajes']) == 2
    assert client.get(ruta).json()['contexto_actual'] is None
    s = client.put(ruta + '/context', headers=h, json={'revision': 2, 'datos': {
        'actividad_proceso': 'Soporte', 'problema': 'Casos perdidos corregido por el cliente',
        'objetivo': 'Trazabilidad'}}).json()
    assert s['contexto_actual']['estado'] == 'BORRADOR'
    assert client.post(ruta + '/submit', headers=h, json={'revision': 3}).status_code == 422
    assert client.post(ruta + '/confirm', headers=h, json={'revision': 3, 'version': 1}).status_code == 200
    enviada = client.post(ruta + '/submit', headers=h, json={'revision': 4})
    assert enviada.status_code == 200 and enviada.json()['estado'] == 'RECIBIDA'
    assert client.post('/auth/logout', headers=h).status_code == 200
    assert client.get('/auth/requests/ui', follow_redirects=False).status_code == 303
    assert client.post('/auth/login', json={'email': 'rf03@example.com',
                                          'password': 'ClaveRF03!2026_Segura'}).status_code == 200
    assert client.get(ruta).json() == enviada.json()
    h = {'X-CSRF-Token': client.get('/auth/csrf').json()['csrf_token']}
    assert client.put(ruta + '/context', headers=h, json={'revision': 5, 'datos': {}}).status_code == 409


def test_enlaces_por_uuid_no_eluden_aislamiento(client):
    h_a = entrar(client)
    s = client.post('/auth/requests', headers=h_a, json={'titulo': 'Privada A'}).json()
    h_b = entrar(client, 'empresa-b-frontend@example.com')
    assert client.get('/auth/requests/ui').status_code == 200
    ruta = '/auth/requests/' + s['id']
    assert client.get(ruta).status_code == client.get(ruta + '/messages').status_code == 404
    assert client.post(ruta + '/submit', headers=h_b, json={'revision': 1}).status_code == 404
    assert client.get('/auth/requests').json() == []


def test_formulario_unico_ayudas_sin_valores_precargados():
    html = (ROOT / 'app/templates/requests.html').read_text()
    elements = Elements(html).elements
    fields = ('actividad_proceso', 'problema', 'objetivo', 'impacto',
              'restricciones', 'recursos', 'presupuesto')
    attrs = {a['id']: a for _, a in elements if 'id' in a}
    for key in fields:
        assert f'help-{key}' in attrs[f'context-{key}']['aria-describedby'].split()
        assert f'<textarea id="context-{key}"' in html
        assert 'value' not in attrs[f'context-{key}']
    assert html.count('Ejemplo:') == 7
    assert html.index('id="context-form"') < html.index('id="chat-form"')
    assert 'id="analyze-context"' in html
    access = (ROOT / 'app/templates/access.html').read_text()
    assert access.count('id="show-requests"') == 1
    assert 'class="primary-button" id="show-requests"' in access


def test_aclaracion_ocupada_guardada_versionada_y_recuperada(client):
    h = entrar(client)
    s = client.post('/auth/requests', headers=h, json={'titulo': 'Aclaración'}).json()
    ruta = '/auth/requests/' + s['id']
    datos = {'actividad_proceso': 'Soporte', 'problema': 'Problema inicial', 'objetivo': 'Trazabilidad'}
    original = client.put(ruta + '/context', headers=h, json={'revision': 1, 'datos': datos}).json()
    op = client.post(ruta + '/messages', headers=h, json={'revision': 2,
        'operacion_id': 'f2222222-2222-4222-8222-222222222222', 'contenido': 'Aclaro el problema'})
    assert op.status_code == 200 and op.json()['estado'] == 'COMPLETADA'
    antes = client.get(ruta).json()
    assert antes['contextos'] == original['contextos']  # Recibir IA no crea versiones.
    propuesta = op.json()['resultado']['contexto_candidato']['problema']['valor']
    # El DOM prueba la aprobación; aquí se verifica su guardado real y edición posterior.
    datos['problema'] = propuesta + ' en sucursal norte'
    assert client.put(ruta + '/context', headers=h,
                      json={'revision': 2, 'datos': datos}).status_code == 409
    guardado = client.put(ruta + '/context', headers=h,
                          json={'revision': antes['revision'], 'datos': datos})
    assert guardado.status_code == 200
    actualizado = guardado.json()
    assert actualizado['contexto_actual']['version'] == 2
    assert actualizado['contexto_actual']['datos']['problema'] == datos['problema']
    assert actualizado['contextos'][0] == original['contexto_actual']
    assert actualizado['contexto_actual']['estado'] == 'BORRADOR'
    assert client.post(ruta + '/submit', headers=h,
                       json={'revision': actualizado['revision']}).status_code == 422
    assert client.get(ruta).json() == actualizado


def test_error_terminal_seguido_de_aclaracion_independiente(client):
    from app.core.interview_models import FalloLLM
    h = entrar(client)
    fake = FakeLLM(FalloLLM('TIMEOUT'), salida())
    client.app.state.entrevista_service = EntrevistaService(client.app.state.solicitud_service,
                                                           client.app.state.entrevistas, fake)
    s = client.post('/auth/requests', headers=h, json={'titulo': 'Continuidad'}).json()
    ruta = '/auth/requests/' + s['id']
    error = client.post(ruta + '/messages', headers=h, json={'revision': 1,
        'operacion_id': 'f3333333-3333-4333-8333-333333333333', 'contenido': 'Primer mensaje'})
    assert error.status_code == 504 and error.json()['estado'] == 'ERROR'
    revision = client.get(ruta).json()['revision']
    nueva = client.post(ruta + '/messages', headers=h, json={'revision': revision,
        'operacion_id': 'f4444444-4444-4444-8444-444444444444', 'contenido': 'Nueva aclaración'})
    assert nueva.status_code == 200 and nueva.json()['estado'] == 'COMPLETADA'
    historial = client.get(ruta + '/messages').json()
    assert [o['estado'] for o in historial['operaciones']] == ['ERROR', 'COMPLETADA']
    assert [m['contenido'] for m in historial['mensajes'] if m['emisor'] == 'CLIENTE'] == [
        'Primer mensaje', 'Nueva aclaración']
    assert len(fake.calls) == 2
    assert client.get(ruta).json()['contextos'] == []


@pytest.mark.parametrize('solo_texto', [False, True])
def test_orientacion_por_http_conservada_sin_cambiar_contexto_y_edicion_manual(client, solo_texto):
    from uuid import uuid4
    h = entrar(client)
    s = client.post('/auth/requests', headers=h, json={'titulo': 'Orientación inicial'}).json()
    ruta = '/auth/requests/' + s['id']
    datos = {'actividad_proceso': 'Soporte', 'problema': 'Casos perdidos', 'objetivo': 'Seguimiento'}
    antes = client.put(ruta + '/context', headers=h, json={'revision': 1, 'datos': datos}).json()
    texto = 'Necesidad: seguimiento. Ideas preliminares: registrar cada caso y revisar pendientes.'
    pregunta = '¿Cómo registran los casos actualmente?'
    raw = salida(respuesta=texto, pregunta=pregunta) if not solo_texto else texto
    fake = FakeLLM(*([raw] * (2 if solo_texto else 1)))
    client.app.state.entrevista_service = EntrevistaService(client.app.state.solicitud_service,
                                                           client.app.state.entrevistas, fake)
    respuesta = client.post(ruta + '/messages', headers=h, json={
        'revision': antes['revision'], 'operacion_id': str(uuid4()), 'contenido': 'Analiza mi necesidad'})
    assert respuesta.status_code == 200
    op = respuesta.json()
    assert op['estado'] == ('SOLO_TEXTO' if solo_texto else 'COMPLETADA')
    if not solo_texto:
        assert set(op['resultado']) == {'respuesta', 'pregunta', 'contexto_candidato', 'pendientes'}
        assert op['resultado']['pregunta'] == pregunta
    else:
        assert op['resultado'] is None
    historial = client.get(ruta + '/messages').json()
    assert historial['mensajes'][-1]['contenido'] == texto + ('' if solo_texto else '\n' + pregunta)
    assert client.get(ruta).json()['contextos'] == antes['contextos']
    datos['problema'] = 'Aclaración revisada manualmente'
    guardado = client.put(ruta + '/context', headers=h,
                          json={'revision': historial['revision'], 'datos': datos})
    assert guardado.status_code == 200
    assert guardado.json()['contexto_actual']['version'] == 2
    assert guardado.json()['contexto_actual']['estado'] == 'BORRADOR'
    assert client.get(ruta).json()['contexto_actual']['datos']['problema'] == datos['problema']
    assert client.get(ruta + '/messages').json()['mensajes'] == historial['mensajes']
