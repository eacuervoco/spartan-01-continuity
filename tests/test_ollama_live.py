"""Inferencia REAL separada, optativa y con datos sintéticos. Nunca usa PostgreSQL.

Activación explícita: CONTINUITY_RUN_OLLAMA_TEST=1. Puede tardar 300 s por llamada;
si el JSON es imperfecto hay una sola recuperación adicional. No instala modelos.
"""
import os
from uuid import uuid4

import pytest

from app.infrastructure.ollama import OllamaConfig, OllamaProvider
from test_interview_service import entorno

pytestmark = pytest.mark.skipif(os.getenv('CONTINUITY_RUN_OLLAMA_TEST') != '1',
                               reason='Integración Ollama real optativa, fuera de la suite habitual')


def test_gemma_real_http_y_persistencia_memory(entorno):
    servicio, solicitudes, repo, _, uid, _, s = entorno
    servicio._proveedor = OllamaProvider(OllamaConfig(
        base_url='http://127.0.0.1:11435', modelo='gemma3:1b', timeout=300,
        num_ctx=2048, num_predict=256))
    op = servicio.conversar(uid, s.id, 1, uuid4(),
                            'Somos una PYME de soporte. Se pierden solicitudes de clientes '
                            'y queremos poder seguir cada caso. El presupuesto aún no está definido.')
    assert op.estado in ('COMPLETADA', 'SOLO_TEXTO')
    mensajes = repo.historial(s)
    assert len(mensajes) == 2 and mensajes[1].emisor == 'IA' and mensajes[1].contenido.strip()
    assert op.modelo == 'gemma3:1b' and repo.operaciones(s)[0] == op
    assert solicitudes.consultar(uid, s.id).contexto_actual is None
