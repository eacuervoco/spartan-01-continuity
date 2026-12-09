"""HTTP Ollama con transporte simulado: sin túneles ni inferencia real."""
import json
from io import BytesIO
from urllib.error import HTTPError, URLError

import pytest

from app.core.interview_models import ChatMessage, FalloLLM
from app.infrastructure.ollama import OllamaConfig, OllamaProvider, limites_desde_entorno


def test_payload_timeout_y_salida():
    recibidas = []

    def abrir(req, timeout):
        recibidas.append((req, timeout))
        return BytesIO(json.dumps({'done': True, 'message': {'content': 'Texto real'}}).encode())

    proveedor = OllamaProvider(abrir=abrir)
    r = proveedor.generar((ChatMessage('user', 'Información'),), {'type': 'object'})
    req, timeout = recibidas[0]
    body = json.loads(req.data)
    assert req.full_url == 'http://127.0.0.1:11435/api/chat' and req.method == 'POST'
    assert timeout == 300 and body['model'] == r.modelo == 'gemma3:1b'
    assert body['stream'] is False and body['format'] == {'type': 'object'}
    assert body['options'] == {'temperature': 0.2, 'num_ctx': 4096, 'num_predict': 384}
    assert body['messages'] == [{'role': 'user', 'content': 'Información'}]
    assert r.contenido == 'Texto real'


@pytest.mark.parametrize('error,codigo', [(TimeoutError('SECRETO'), 'TIMEOUT'),
    (URLError(TimeoutError('SECRETO')), 'TIMEOUT'), (URLError('SECRETO'), 'NO_DISPONIBLE'),
    (HTTPError('http://local', 500, 'SECRETO', {}, None), 'NO_DISPONIBLE'),
    (OSError('SECRETO'), 'NO_DISPONIBLE')])
def test_errores_sin_filtrar_proveedor(error, codigo):
    def abrir(*args, **kwargs):
        raise error
    with pytest.raises(FalloLLM) as r:
        OllamaProvider(abrir=abrir).generar((), {})
    assert str(r.value) == codigo and 'SECRETO' not in str(r.value)


@pytest.mark.parametrize('raw', [b'no-json', b'[]', b'{}', b'null', b'{"done":true,"message":{}}',
    b'{"done":false,"message":{"content":"Parcial"}}',
    b'{"done":true,"message":{"content":123}}', b'x' * 65537])
def test_envoltura_invalida(raw):
    with pytest.raises(FalloLLM, match='RESPUESTA_INVALIDA'):
        OllamaProvider(abrir=lambda *a, **kw: BytesIO(raw)).generar((), {})


def test_configuracion(monkeypatch):
    monkeypatch.setenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11435')
    monkeypatch.setenv('OLLAMA_MODEL', 'gemma3:1b')
    monkeypatch.setenv('OLLAMA_TIMEOUT_SECONDS', '300')
    monkeypatch.setenv('OLLAMA_NUM_PREDICT', '512')
    monkeypatch.setenv('OLLAMA_MAX_INPUT_CHARS', '1000')
    config = OllamaConfig.desde_entorno()
    assert config.num_predict == 512 and limites_desde_entorno(config).entrada_chars == 1000
    for url in ('file:///secret', 'http://usuario:clave@local', 'http://local/?secreto=1'):
        with pytest.raises(ValueError):
            OllamaConfig(base_url=url)


def test_defaults_entorno_proveedor_y_limites_coherentes(monkeypatch):
    for variable in ('OLLAMA_BASE_URL', 'OLLAMA_MODEL', 'OLLAMA_TIMEOUT_SECONDS',
                     'OLLAMA_NUM_CTX', 'OLLAMA_NUM_PREDICT', 'OLLAMA_MAX_CONCURRENT'):
        monkeypatch.delenv(variable, raising=False)
    config = OllamaConfig.desde_entorno()
    assert config == OllamaConfig()
    limites = limites_desde_entorno(config)
    assert (config.modelo, config.num_ctx, config.num_predict, config.timeout, limites.simultaneas) == (
        'gemma3:1b', 4096, 384, 300, 1)
    assert (limites.num_ctx, limites.num_predict, limites.timeout) == (
        config.num_ctx, config.num_predict, config.timeout)


def test_configuracion_efectiva_llega_al_transporte_y_limites(monkeypatch):
    # Valores de prueba distintos de los defaults para detectar parámetros fijados en código.
    for key, value in {'OLLAMA_NUM_CTX': '8192', 'OLLAMA_NUM_PREDICT': '512',
                       'OLLAMA_TIMEOUT_SECONDS': '42', 'OLLAMA_MAX_CONCURRENT': '2'}.items():
        monkeypatch.setenv(key, value)
    config = OllamaConfig.desde_entorno()
    recibidas = []

    def abrir(req, timeout):
        recibidas.append((json.loads(req.data), timeout))
        return BytesIO(b'{"done":true,"message":{"content":"Respuesta"}}')

    OllamaProvider(config, abrir=abrir).generar((), {})
    payload, timeout = recibidas[0]
    limites = limites_desde_entorno(config)
    assert (payload['options']['num_ctx'], payload['options']['num_predict'], timeout) == (8192, 512, 42)
    assert (limites.num_ctx, limites.num_predict, limites.timeout, limites.simultaneas) == (8192, 512, 42, 2)
