"""API de entrevistas: sesiones/CSRF reales, proveedor simulado y persistencia memory."""
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.interview_models import FalloLLM
from app.core.interview_service import EntrevistaService
from app.main import create_app
from test_interview_service import FakeLLM, salida
from test_requests_api import entrar


@pytest.fixture
def entorno(monkeypatch):
    monkeypatch.setenv('CONTINUITY_STORAGE', 'memory')
    monkeypatch.setenv('CONTINUITY_ENV', 'production')
    app = create_app()
    fake = FakeLLM()
    app.state.entrevista_service = EntrevistaService(app.state.solicitud_service, app.state.entrevistas, fake)
    with TestClient(app, base_url='https://testserver') as c:
        yield c, fake


@pytest.fixture
def autorizado(entorno):
    c, fake = entorno
    h = entrar(c)
    r = c.post('/auth/requests', headers=h, json={'titulo': 'Entrevista'})
    assert r.status_code == 201
    ruta = '/auth/requests/' + r.json()['id'] + '/messages'
    return c, h, fake, ruta


def payload(**cambios):
    return {'operacion_id': str(uuid4()), 'revision': 1, 'contenido': 'Se pierden casos', **cambios}


def test_conversacion_y_replay_http(autorizado):
    c, h, fake, ruta = autorizado
    datos = payload()
    r = c.post(ruta, headers=h, json=datos)
    assert r.status_code == 200, r.text
    assert r.json()['estado'] == 'COMPLETADA' and r.json()['resultado']
    assert 'token' not in r.json() and 'contenido' not in r.json()
    assert c.post(ruta, headers=h, json=datos).json() == r.json()
    assert len(fake.calls) == 1
    historial = c.get(ruta).json()
    assert historial['revision'] == 2 and historial['formulario_manual_disponible']
    assert [m['emisor'] for m in historial['mensajes']] == ['CLIENTE', 'IA']
    assert 'token' not in historial['operaciones'][0]
    solicitud = c.get(ruta.removesuffix('/messages')).json()
    assert solicitud['contexto_actual'] is None and solicitud['estado'] == 'BORRADOR'
    assert c.post('/auth/logout', headers=h).status_code == 200
    assert c.post('/auth/login', json={'email': 'rf03@example.com',
                                      'password': 'ClaveRF03!2026_Segura'}).status_code == 200
    assert c.get(ruta).json() == historial


@pytest.mark.parametrize('error,codigo,http', [(FalloLLM('TIMEOUT'), 'TIMEOUT', 504),
    (FalloLLM(), 'NO_DISPONIBLE', 502), (RuntimeError('contraseña-privada'), 'NO_DISPONIBLE', 502)])
def test_error_controlado_y_reintento(autorizado, error, codigo, http, caplog):
    c, h, fake, ruta = autorizado
    fake.respuestas = [error, salida()]
    datos = payload()
    r = c.post(ruta, headers=h, json=datos)
    assert r.status_code == http and r.json()['codigo_error'] == codigo
    assert 'contraseña-privada' not in r.text + caplog.text
    assert len(c.get(ruta).json()['mensajes']) == 1
    assert c.post(ruta, headers=h, json=datos).status_code == 200
    assert len(c.get(ruta).json()['mensajes']) == 2
    # El contexto manual sigue disponible tras un fallo del proveedor.
    assert c.put(ruta.removesuffix('/messages') + '/context', headers=h,
                 json={'revision': 2, 'datos': {'problema': 'Manual'}}).status_code == 200


def test_texto_recuperable_no_se_convierte_en_contexto(autorizado):
    c, h, fake, ruta = autorizado
    fake.respuestas = ['Gracias por explicar el problema.'] * 2
    r = c.post(ruta, headers=h, json=payload())
    assert r.status_code == 200 and r.json()['estado'] == 'SOLO_TEXTO'
    assert r.json()['resultado'] is None and r.json()['codigo_error'] == 'RESPUESTA_INVALIDA'
    assert c.get(ruta.removesuffix('/messages')).json()['contextos'] == []


@pytest.mark.parametrize('metodo', ['get', 'post'])
def test_sin_sesion(entorno, metodo):
    c, fake = entorno
    ruta = f'/auth/requests/{uuid4()}/messages'
    kwargs = {'json': payload()} if metodo == 'post' else {}
    assert getattr(c, metodo)(ruta, **kwargs).status_code == 401
    assert fake.calls == []


@pytest.mark.parametrize('defensa', ['sin_csrf', 'csrf_invalido', 'origen', 'cross_site', 'revocada'])
def test_seguridad_antes_de_persistir(autorizado, defensa):
    c, h, fake, ruta = autorizado
    headers = dict(h)
    if defensa == 'sin_csrf':
        headers = {}
    elif defensa == 'csrf_invalido':
        headers['X-CSRF-Token'] = 'incorrecto'
    elif defensa == 'origen':
        headers['Origin'] = 'https://ajeno.example'
    elif defensa == 'cross_site':
        headers['Sec-Fetch-Site'] = 'cross-site'
    else:
        c.app.state.sesiones.invalidar(c.cookies.get('continuity_session'))
    r = c.post(ruta, headers=headers, json=payload())
    assert r.status_code == (401 if defensa == 'revocada' else 403)
    assert not fake.calls
    if defensa != 'revocada':
        assert c.get(ruta).json()['mensajes'] == []


@pytest.mark.parametrize('metodo', ['get', 'post'])
def test_otra_empresa_no_revela_contenido(autorizado, metodo):
    c, h, fake, ruta = autorizado
    assert c.post(ruta, headers=h, json=payload()).status_code == 200
    h_b = entrar(c, 'otra-entrevista@example.com')
    kwargs = {'json': payload()} if metodo == 'post' else {}
    r = getattr(c, metodo)(ruta, headers=h_b, **kwargs)
    ausente = getattr(c, metodo)(f'/auth/requests/{uuid4()}/messages', headers=h_b, **kwargs)
    assert r.status_code == ausente.status_code == 404 and r.json() == ausente.json()
    assert len(fake.calls) == 1


@pytest.mark.parametrize('cambios', [{'contenido': ' '}, {'contenido': 'a' * 2001},
    {'contenido': 'control\x01'}, {'empresa_id': str(uuid4())}, {'revision': True}, {'revision': 999}])
def test_entrada_invalida_o_revision_obsoleta(autorizado, cambios):
    c, h, fake, ruta = autorizado
    r = c.post(ruta, headers=h, json=payload(**cambios))
    assert r.status_code == (409 if cambios.get('revision') == 999 else 422)
    assert not fake.calls and c.get(ruta).json()['mensajes'] == []


def test_limite_turnos_y_modelo_ocupado(autorizado):
    c, h, fake, ruta = autorizado
    servicio = c.app.state.entrevista_service
    servicio._capacidad.acquire()
    try:
        r = c.post(ruta, headers=h, json=payload())
        assert r.status_code == 429 and r.headers['retry-after'] == '5'
    finally:
        servicio._capacidad.release()
    servicio.limites = replace(servicio.limites, turnos=1)
    assert c.post(ruta, headers=h, json=payload()).status_code == 200
    assert c.post(ruta, headers=h, json=payload(revision=2)).status_code == 422
    assert len(fake.calls) == 1
