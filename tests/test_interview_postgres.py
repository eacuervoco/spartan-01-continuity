"""RF03 entrevista PostgreSQL: optativa, requiere 006 y permiso explícito de escrituras."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import psycopg
import pytest

from app.core.interview_models import ConflictoSolicitud, FalloLLM
from app.core.interview_service import EntrevistaService
from app.core.request_models import DatosContexto
from app.infrastructure.postgres_interviews import PostgresInterviewRepository
from test_interview_service import FakeLLM, salida
from test_postgres_requests import conectar, entorno  # fixtures con destino y rol comprobados

pytestmark = pytest.mark.skipif(os.getenv('CONTINUITY_RUN_INTERVIEW_PG_TESTS') != '1',
                               reason='Requiere 006 aplicada y autorización de escrituras PostgreSQL')


@pytest.fixture
def entrevista(conectar, entorno):
    solicitudes, _, usuario, otro = entorno
    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.mensajes'), to_regclass('public.operaciones_entrevista')")
            assert all(cur.fetchone()), 'Falta migración 006 autorizada'
    repo = PostgresInterviewRepository(conectar)
    fake = FakeLLM()
    servicio = EntrevistaService(solicitudes, repo, fake)
    s = solicitudes.crear(usuario, 'Entrevista PostgreSQL')
    return servicio, solicitudes, repo, fake, usuario, otro, s


def test_pg_mensajes_resultado_idempotencia_y_reconexion(conectar, entrevista):
    servicio, _, repo, _, uid, otro, s = entrevista
    opid = uuid4()
    op = servicio.conversar(uid, s.id, 1, opid, 'Se pierden casos')
    assert op.estado == 'COMPLETADA'
    nuevo_repo = PostgresInterviewRepository(conectar)
    assert nuevo_repo.historial(s) == repo.historial(s)
    assert [m.secuencia for m in nuevo_repo.historial(s)] == [1, 2]
    assert nuevo_repo.operaciones(s) == (op,)
    assert servicio.conversar(uid, s.id, 1, opid, 'Se pierden casos') == op
    from app.core.request_models import SolicitudNoEncontrada
    with pytest.raises(SolicitudNoEncontrada):
        servicio.historial(otro, s.id)


def test_pg_fallo_reintento_sin_duplicar_cliente(entrevista):
    servicio, _, repo, fake, uid, _, s = entrevista
    fake.respuestas = [FalloLLM('TIMEOUT'), salida()]
    opid = uuid4()
    assert servicio.conversar(uid, s.id, 1, opid, 'Problema').estado == 'ERROR'
    assert len(repo.historial(s)) == 1
    assert servicio.conversar(uid, s.id, 1, opid, 'Problema').estado == 'COMPLETADA'
    assert len(repo.historial(s)) == 2


def test_pg_fallo_insert_cliente_revierte_toda_reserva(entrevista, monkeypatch):
    servicio, solicitudes, repo, _, uid, _, s = entrevista
    def fallar(*args):
        raise RuntimeError('Fallo de INSERT simulado')
    monkeypatch.setattr(repo, '_mensaje', fallar)
    with pytest.raises(RuntimeError):
        servicio.conversar(uid, s.id, 1, uuid4(), 'Problema')
    assert solicitudes.consultar(uid, s.id) == s
    assert repo.operaciones(s) == repo.historial(s) == ()


def test_pg_edicion_durante_inferencia_descarta_candidato(entrevista):
    servicio, solicitudes, repo, fake, uid, _, s = entrevista
    fake.antes = lambda: solicitudes.guardar_contexto(uid, s.id, 2, DatosContexto(problema='Corrección'))
    op = servicio.conversar(uid, s.id, 1, uuid4(), 'Problema')
    assert op.estado == 'DESACTUALIZADA' and op.resultado is None
    assert len(repo.historial(s)) == 2


def test_pg_no_transaccion_abierta_en_llm_y_operacion_concurrente(conectar, entrevista):
    servicio, solicitudes, repo, fake, uid, _, s = entrevista
    opid, iniciado, liberar = uuid4(), Event(), Event()
    def bloquear():
        assert len(PostgresInterviewRepository(conectar).historial(s)) == 1
        iniciado.set()
        assert liberar.wait(15)
    fake.antes = bloquear
    otro_servicio = EntrevistaService(solicitudes, PostgresInterviewRepository(conectar), FakeLLM())
    with ThreadPoolExecutor(max_workers=1) as pool:
        tarea = pool.submit(servicio.conversar, uid, s.id, 1, opid, 'Problema')
        assert iniciado.wait(15)
        try:
            with pytest.raises(ConflictoSolicitud):
                otro_servicio.conversar(uid, s.id, 1, opid, 'Problema')
        finally:
            liberar.set()
        assert tarea.result().estado == 'COMPLETADA'
    assert len(repo.historial(s)) == 2


def test_pg_permisos_y_unicidad(conectar, entrevista):
    servicio, _, repo, _, uid, _, s = entrevista
    servicio.conversar(uid, s.id, 1, uuid4(), 'Problema')
    m = repo.historial(s)[0]
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conectar() as conn:
            with conn.cursor() as cur:
                cur.execute('''INSERT INTO public.mensajes
                    (id, entrevista_id, operacion_id, emisor, contenido, fecha, secuencia)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)''',
                    (uuid4(), m.entrevista_id, m.operacion_id, m.emisor, 'Duplicado', m.fecha, 99))
    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT has_table_privilege(current_user, 'public.mensajes', 'SELECT'),
                has_table_privilege(current_user, 'public.mensajes', 'INSERT'),
                has_table_privilege(current_user, 'public.mensajes', 'UPDATE'),
                has_table_privilege(current_user, 'public.mensajes', 'DELETE')""")
            assert cur.fetchone() == (True, True, False, False)
    assert len(repo.historial(s)) == 2
