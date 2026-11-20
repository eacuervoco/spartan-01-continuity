"""Contrato SQL y límites transaccionales con conexiones aisladas; no usan PostgreSQL."""
from dataclasses import astuple, replace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.request_models import ConflictoSolicitud, DatosContexto, Solicitud
from app.infrastructure.postgres_requests import PostgresRequestRepository


def conexion():
    connect = MagicMock()
    conn = connect.return_value.__enter__.return_value
    cur = conn.cursor.return_value.__enter__.return_value
    return connect, conn, cur


def solicitud():
    return Solicitud.crear(uuid4(), uuid4(), "Título '); DROP TABLE solicitudes; --")


def sentencias(cur):
    return [(call.args[0], call.args[1] if len(call.args) > 1 else ())
            for call in cur.execute.call_args_list]


def test_crear_agregado_y_evento_en_una_transaccion_parametrizada():
    connect, conn, cur = conexion()
    s = solicitud()
    PostgresRequestRepository(connect).crear(s)
    assert connect.call_count == conn.cursor.call_count == 1
    sql = sentencias(cur)
    assert len(sql) == 3
    assert all(s.titulo not in comando for comando, _ in sql)
    assert sql[0][1] == (s.id, s.empresa_id, s.usuario_creador_id, s.titulo, "BORRADOR",
                         s.creado_en, s.actualizado_en, 1)
    assert "entrevistas" in sql[1][0] and "eventos_solicitud" in sql[2][0]
    connect.return_value.__exit__.assert_called_once_with(None, None, None)


@pytest.mark.parametrize("fallo", [2, 3])
def test_error_tardio_creacion_sale_con_excepcion_para_rollback(fallo):
    connect, _, cur = conexion()
    error = RuntimeError("fallo aislado")
    cur.execute.side_effect = [None] * (fallo - 1) + [error]
    with pytest.raises(RuntimeError):
        PostgresRequestRepository(connect).crear(solicitud())
    assert cur.execute.call_count == fallo
    args = connect.return_value.__exit__.call_args.args
    assert args[0] is RuntimeError and args[1] is error


def test_cas_perdido_no_escribe_hijos():
    connect, _, cur = conexion()
    cur.fetchone.return_value = None
    s = solicitud().editar_contexto(DatosContexto(problema="Uno"), uuid4())
    with pytest.raises(ConflictoSolicitud):
        PostgresRequestRepository(connect).guardar(s, 1)
    assert cur.execute.call_count == 1
    comando, params = sentencias(cur)[0]
    assert "empresa_id = %s AND revision = %s RETURNING id" in comando
    assert params[-3:] == (s.id, s.empresa_id, 1)
    assert connect.return_value.__exit__.call_args.args[0] is ConflictoSolicitud


@pytest.mark.parametrize("tipo", ["editar", "confirmar", "enviar"])
def test_guardar_delta_y_evento_en_misma_transaccion(tipo):
    connect, conn, cur = conexion()
    s = solicitud().editar_contexto(DatosContexto("Actividad", "Problema", "Objetivo"), uuid4())
    if tipo in ("confirmar", "enviar"):
        s = s.confirmar(1, s.usuario_creador_id)
    if tipo == "enviar":
        s = s.enviar(s.usuario_creador_id)
    PostgresRequestRepository(connect).guardar(s, s.revision - 1)
    assert connect.call_count == conn.cursor.call_count == 1
    sql = sentencias(cur)
    assert len(sql) == (2 if tipo == "enviar" else 3)
    assert "UPDATE public.solicitudes" in sql[0][0]
    assert "INSERT INTO public.eventos_solicitud" in sql[-1][0]
    if tipo == "editar":
        assert "INSERT INTO public.contexto_versiones" in sql[1][0]
        assert sql[1][1][3:10] == astuple(s.contexto_actual.datos)
    elif tipo == "confirmar":
        assert "SET confirmado_por = %s, confirmado_en = %s" in sql[1][0]
        assert "AND confirmado_en IS NULL" in sql[1][0]
        assert "SET problema" not in sql[1][0]
    connect.return_value.__exit__.assert_called_once_with(None, None, None)


@pytest.mark.parametrize("tipo", ["editar", "confirmar", "enviar"])
def test_error_evento_propaga_para_revertir_toda_la_escritura(tipo):
    connect, _, cur = conexion()
    s = solicitud().editar_contexto(DatosContexto("Actividad", "Problema", "Objetivo"), uuid4())
    if tipo in ("confirmar", "enviar"):
        s = s.confirmar(1, s.usuario_creador_id)
    if tipo == "enviar":
        s = s.enviar(s.usuario_creador_id)
    error = RuntimeError("fallo al registrar evento")
    cur.execute.side_effect = [None] * (1 if tipo == "enviar" else 2) + [error]
    with pytest.raises(RuntimeError):
        PostgresRequestRepository(connect).guardar(s, s.revision - 1)
    assert connect.return_value.__exit__.call_args.args[1] is error


def test_confirmacion_no_aplicable_revierte_cas():
    connect, _, cur = conexion()
    s = solicitud().editar_contexto(DatosContexto("Actividad", "Problema", "Objetivo"), uuid4())
    s = s.confirmar(1, s.usuario_creador_id)
    cur.fetchone.side_effect = [(s.id,), None]
    with pytest.raises(ConflictoSolicitud):
        PostgresRequestRepository(connect).guardar(s, 2)
    assert cur.execute.call_count == 2
    assert connect.return_value.__exit__.call_args.args[0] is ConflictoSolicitud


def filas(s):
    raiz = (s.id, s.empresa_id, s.usuario_creador_id, s.titulo, s.estado.value,
            s.creado_en, s.actualizado_en, s.revision, s.entrevista.id, s.entrevista.creado_en)
    contextos = [(c.id, c.version, *astuple(c.datos), c.creado_por, c.creado_en,
                  c.confirmado_por, c.confirmado_en) for c in s.contextos]
    eventos = [(e.id, e.revision, e.tipo, e.actor_id, e.fecha, e.estado.value,
                e.contexto_version) for e in s.eventos]
    return raiz, contextos, eventos


def test_lectura_reconstruye_historial_y_confirmacion_en_snapshot():
    connect, _, cur = conexion()
    s = solicitud().editar_contexto(DatosContexto("Actividad", "Problema", "Objetivo"), uuid4())
    s = s.confirmar(1, s.usuario_creador_id).editar_contexto(DatosContexto(), uuid4())
    raiz, contextos, eventos = filas(s)
    cur.fetchone.return_value = raiz
    cur.fetchall.side_effect = [contextos, eventos]
    assert PostgresRequestRepository(connect).buscar(s.id, s.empresa_id) == s
    sql = sentencias(cur)
    assert "REPEATABLE READ READ ONLY" in sql[0][0]
    assert "s.id = %s AND s.empresa_id = %s" in sql[1][0]
    assert sql[1][1] == (s.id, s.empresa_id)


def test_busqueda_ajena_o_ausente_no_lee_hijos():
    connect, _, cur = conexion()
    cur.fetchone.return_value = None
    assert PostgresRequestRepository(connect).buscar(uuid4(), uuid4()) is None
    assert cur.execute.call_count == 2 and cur.fetchall.call_count == 0


def test_listado_paginado_por_empresa():
    connect, _, cur = conexion()
    s = solicitud()
    raiz, contextos, eventos = filas(s)
    cur.fetchall.side_effect = [[raiz], contextos, eventos]
    assert PostgresRequestRepository(connect).listar(s.empresa_id, 10, 20) == [s]
    assert sentencias(cur)[1][1] == (s.empresa_id, 10, 20)
    assert "LIMIT %s OFFSET %s" in sentencias(cur)[1][0]


def test_revision_de_salida_invalida_no_conecta():
    connect, _, _ = conexion()
    with pytest.raises(ConflictoSolicitud):
        PostgresRequestRepository(connect).guardar(replace(solicitud(), revision=10), 1)
    connect.assert_not_called()
