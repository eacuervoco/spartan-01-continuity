"""SQL de entrevistas aislado: comprobar atomicidad, permisos de alcance y parámetros."""
from dataclasses import replace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.interview_models import LimitesEntrevista, reservar
from app.core.request_models import ConflictoSolicitud, Solicitud, SolicitudNoEncontrada
from app.infrastructure.postgres_interviews import PostgresInterviewRepository


def entorno(monkeypatch):
    connect = MagicMock()
    cur = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    repo = PostgresInterviewRepository(connect)
    s = Solicitud.crear(uuid4(), uuid4(), 'Necesidad')
    monkeypatch.setattr(repo, '_solicitud', lambda *args, **kwargs: s)
    return connect, cur, repo, s


def test_inicio_cliente_evento_y_revision_atomicamente(monkeypatch):
    connect, cur, repo, s = entorno(monkeypatch)
    cur.fetchall.return_value = []
    cur.fetchone.return_value = (1,)
    op, ejecutar = repo.iniciar(s, uuid4(), "Dato '); DROP TABLE mensajes;--", 1, LimitesEntrevista())
    assert ejecutar and op.estado == 'EN_CURSO'
    consultas = [c.args for c in cur.execute.call_args_list]
    assert len(consultas) == 6
    assert 'UPDATE public.solicitudes' in consultas[1][0]
    assert 'eventos_solicitud' in consultas[2][0]
    assert 'operaciones_entrevista' in consultas[3][0]
    assert 'INSERT INTO public.mensajes' in consultas[-1][0]
    assert 'DROP TABLE' not in consultas[-1][0]
    assert consultas[-1][1][3] == 'CLIENTE' and consultas[-1][1][-1] == 1
    assert connect.call_count == 1
    connect.return_value.__exit__.assert_called_once_with(None, None, None)


def test_fallo_cliente_revierte_operacion_evento_y_revision(monkeypatch):
    connect, cur, repo, s = entorno(monkeypatch)
    cur.fetchall.return_value = []
    cur.fetchone.return_value = (1,)
    cur.execute.side_effect = [None] * 5 + [RuntimeError('Fallo de INSERT')]
    with pytest.raises(RuntimeError):
        repo.iniciar(s, uuid4(), 'Cliente', 1, LimitesEntrevista())
    assert connect.return_value.__exit__.call_args.args[0] is RuntimeError


def test_error_al_finalizar_revierte_ia_y_estado(monkeypatch):
    connect, cur, repo, original = entorno(monkeypatch)
    op, _ = reservar(original, None, uuid4(), 'Cliente', 1, LimitesEntrevista(), False, 0)
    s = original._con_evento('MENSAJE_CLIENTE', original.usuario_creador_id)
    monkeypatch.setattr(repo, '_solicitud', lambda *a, **kw: s)
    cur.fetchone.side_effect = [tuple(getattr(op, k) for k in op.__dataclass_fields__), (2,)]
    cur.execute.side_effect = [None, None, None, RuntimeError('Fallo de UPDATE')]
    with pytest.raises(RuntimeError):
        repo.finalizar(s, op, 'COMPLETADA', {}, 'IA', None, 'gemma3:1b')
    assert connect.return_value.__exit__.call_args.args[0] is RuntimeError


def test_finalizacion_desactualizada_no_aplica_candidato(monkeypatch):
    _, cur, repo, original = entorno(monkeypatch)
    op, _ = reservar(original, None, uuid4(), 'Cliente', 1, LimitesEntrevista(), False, 0)
    actual = replace(original, revision=3)
    monkeypatch.setattr(repo, '_solicitud', lambda *a, **kw: actual)
    cur.fetchone.side_effect = [tuple(getattr(op, k) for k in op.__dataclass_fields__), (2,)]
    result = repo.finalizar(actual, op, 'COMPLETADA', {}, 'IA', None, 'gemma3:1b')
    assert result.estado == 'DESACTUALIZADA' and result.resultado is None
    assert cur.execute.call_args.args[1][0] == 'DESACTUALIZADA'


def test_lecturas_filtran_empresa_y_secuencia(monkeypatch):
    _, cur, repo, s = entorno(monkeypatch)
    cur.fetchall.return_value = []
    assert repo.historial(s) == repo.operaciones(s) == ()
    for call in cur.execute.call_args_list:
        sql, params = call.args
        assert 's.id = %s AND s.empresa_id = %s' in sql
        assert 'ORDER BY m.secuencia' in sql
        assert params == (s.id, s.empresa_id)


def test_bloqueo_raiz_filtrado_por_empresa():
    cur = MagicMock()
    cur.fetchone.return_value = None
    s = Solicitud.crear(uuid4(), uuid4(), 'Privada')
    with pytest.raises(SolicitudNoEncontrada):
        PostgresInterviewRepository._solicitud(cur, s, bloquear=True)
    assert 'FOR UPDATE OF s' in cur.execute.call_args.args[0]
    assert cur.execute.call_args.args[1] == (s.id, s.empresa_id)


def test_historial_completo_una_instantanea_solo_lectura(monkeypatch):
    connect, cur, repo, s = entorno(monkeypatch)
    op, _ = reservar(s, None, uuid4(), 'Cliente', 1, LimitesEntrevista(), False, 0)
    op = replace(op, estado='COMPLETADA', resultado={'respuesta': 'IA'})
    from app.core.interview_models import Mensaje
    from datetime import datetime, timezone
    mensajes = [Mensaje(uuid4(), s.entrevista.id, op.id, emisor, texto,
                        datetime.now(timezone.utc), i)
                for i, (emisor, texto) in enumerate([('CLIENTE', 'Cliente'), ('IA', 'IA')], 1)]
    cur.fetchone.return_value = (2,)
    cur.fetchall.side_effect = [[tuple(getattr(m, k) for k in m.__dataclass_fields__) for m in mensajes],
                               [tuple(getattr(op, k) for k in op.__dataclass_fields__)]]
    revision, leidos, operaciones = repo.leer_historial(s)
    assert revision == 2 and leidos == tuple(mensajes) and operaciones == (op,)
    assert connect.call_count == 1
    consultas = [c.args for c in cur.execute.call_args_list]
    assert consultas[0] == ('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY',)
    assert len(consultas) == 4
    for sql, params in consultas[1:]:
        assert sql.lstrip().startswith('SELECT') and 'empresa_id = %s' in sql
        assert params == (s.id, s.empresa_id)
    connect.return_value.__exit__.assert_called_once_with(None, None, None)


def test_historial_completo_no_expone_solicitud_ajena(monkeypatch):
    _, cur, repo, s = entorno(monkeypatch)
    cur.fetchone.return_value = None
    with pytest.raises(SolicitudNoEncontrada):
        repo.leer_historial(s)
    cur.fetchall.assert_not_called()


def test_historial_completo_no_devuelve_lectura_parcial_si_falla(monkeypatch):
    connect, cur, repo, s = entorno(monkeypatch)
    cur.fetchone.return_value = (2,)
    cur.fetchall.side_effect = [[], RuntimeError('Lectura fallida')]
    with pytest.raises(RuntimeError, match='Lectura fallida'):
        repo.leer_historial(s)
    assert connect.return_value.__exit__.call_args.args[0] is RuntimeError
