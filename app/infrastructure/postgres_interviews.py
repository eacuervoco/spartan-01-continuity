"""Operaciones idempotentes RF03. Ninguna conexión se devuelve al servicio de inferencia."""
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from psycopg.types.json import Jsonb

from app.core.interview_models import Mensaje, OperacionEntrevista, finalizar, reservar
from app.core.request_models import SolicitudNoEncontrada
from .postgres_requests import PostgresRequestRepository


class PostgresInterviewRepository:
    def __init__(self, connect):
        self._connect = connect

    @staticmethod
    def _solicitud(cur, s, bloquear=False):
        cur.execute(PostgresRequestRepository._SELECT +
                    ' WHERE s.id = %s AND s.empresa_id = %s' + (' FOR UPDATE OF s' if bloquear else ''),
                    (s.id, s.empresa_id))
        row = cur.fetchone()
        if row is None:
            raise SolicitudNoEncontrada('Solicitud no encontrada')
        return PostgresRequestRepository._cargar(cur, row)

    _OPS = '''SELECT o.id, o.entrevista_id, m.contenido, o.revision_entrada, o.revision_reservada,
                     o.estado, o.intentos, o.token, o.vence_en, o.codigo_error,
                     o.resultado, o.modelo, o.prompt_version
              FROM public.operaciones_entrevista o JOIN public.mensajes m
                ON m.entrevista_id = o.entrevista_id AND m.operacion_id = o.id AND m.emisor = 'CLIENTE' '''

    @staticmethod
    def _actualizar(cur, op):
        cur.execute('''UPDATE public.operaciones_entrevista SET estado = %s, intentos = %s,
                          token = %s, vence_en = %s, codigo_error = %s, resultado = %s, modelo = %s
                       WHERE entrevista_id = %s AND id = %s''',
                    (op.estado, op.intentos, op.token, op.vence_en, op.codigo_error,
                     Jsonb(op.resultado) if op.resultado is not None else None,
                     op.modelo, op.entrevista_id, op.id))

    @staticmethod
    def _mensaje(cur, s, op, emisor, contenido):
        cur.execute('SELECT COALESCE(MAX(secuencia), 0) + 1 FROM public.mensajes WHERE entrevista_id = %s',
                    (s.entrevista.id,))
        secuencia = cur.fetchone()[0]
        cur.execute('''INSERT INTO public.mensajes
                       (id, entrevista_id, operacion_id, emisor, contenido, fecha, secuencia)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)''',
                    (uuid4(), s.entrevista.id, op.id, emisor, contenido,
                     datetime.now(timezone.utc), secuencia))

    def iniciar(self, solicitud, operacion_id, contenido, revision, limites):
        with self._connect() as conn:
            with conn.cursor() as cur:
                s = self._solicitud(cur, solicitud, bloquear=True)
                cur.execute(self._OPS + ' WHERE o.entrevista_id = %s ORDER BY m.secuencia', (s.entrevista.id,))
                propias = [OperacionEntrevista(*r) for r in cur.fetchall()]
                anterior = next((o for o in propias if o.id == operacion_id), None)
                ahora = datetime.now(timezone.utc)
                for o in propias:
                    if o.id != operacion_id and o.estado == 'EN_CURSO' and o.vence_en <= ahora:
                        self._actualizar(cur, replace(o, estado='ERROR', codigo_error='NO_DISPONIBLE'))
                activas = any(o.id != operacion_id and o.estado == 'EN_CURSO' and o.vence_en > ahora
                              for o in propias)
                op, ejecutar = reservar(s, anterior, operacion_id, contenido, revision, limites,
                                       activas, len(propias))
                if anterior is None:
                    nueva = s._con_evento('MENSAJE_CLIENTE', s.usuario_creador_id)
                    cur.execute('''UPDATE public.solicitudes SET revision = %s, actualizado_en = %s
                                   WHERE id = %s AND empresa_id = %s AND revision = %s''',
                                (nueva.revision, nueva.actualizado_en, s.id, s.empresa_id, revision))
                    PostgresRequestRepository._evento(cur, nueva)
                    cur.execute('''INSERT INTO public.operaciones_entrevista
                        (id, entrevista_id, revision_entrada, revision_reservada, estado, intentos,
                         token, vence_en, prompt_version) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                        (op.id, op.entrevista_id, op.revision_entrada, op.revision_reservada,
                         op.estado, op.intentos, op.token, op.vence_en, op.prompt_version))
                    self._mensaje(cur, s, op, 'CLIENTE', contenido)
                elif op != anterior:
                    self._actualizar(cur, op)
                return op, ejecutar

    def finalizar(self, solicitud, operacion, estado, resultado, texto, codigo, modelo):
        with self._connect() as conn:
            with conn.cursor() as cur:
                s = self._solicitud(cur, solicitud, bloquear=True)
                cur.execute(self._OPS + ' WHERE o.entrevista_id = %s AND o.id = %s',
                            (s.entrevista.id, operacion.id))
                actual = OperacionEntrevista(*cur.fetchone())
                op = finalizar(s, actual, operacion.token, estado, resultado, codigo, modelo)
                if texto:
                    self._mensaje(cur, s, op, 'IA', texto)
                self._actualizar(cur, op)
                return op

    @staticmethod
    def _historial(cur, solicitud):
        cur.execute('''SELECT m.id, m.entrevista_id, m.operacion_id, m.emisor,
                              m.contenido, m.fecha, m.secuencia
                       FROM public.mensajes m JOIN public.entrevistas e ON e.id = m.entrevista_id
                       JOIN public.solicitudes s ON s.id = e.solicitud_id
                       WHERE s.id = %s AND s.empresa_id = %s ORDER BY m.secuencia''',
                    (solicitud.id, solicitud.empresa_id))
        return tuple(Mensaje(*r) for r in cur.fetchall())

    def _operaciones(self, cur, solicitud):
        cur.execute(self._OPS + ''' JOIN public.entrevistas e ON e.id = o.entrevista_id
            JOIN public.solicitudes s ON s.id = e.solicitud_id
            WHERE s.id = %s AND s.empresa_id = %s ORDER BY m.secuencia''',
                    (solicitud.id, solicitud.empresa_id))
        return tuple(OperacionEntrevista(*r) for r in cur.fetchall())

    def leer_historial(self, solicitud):
        with self._connect() as conn:
            with conn.cursor() as cur:
                # READ COMMITTED permitiría mezclar finalizaciones entre los SELECT.
                cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                cur.execute('SELECT revision FROM public.solicitudes WHERE id = %s AND empresa_id = %s',
                            (solicitud.id, solicitud.empresa_id))
                row = cur.fetchone()
                if row is None:
                    raise SolicitudNoEncontrada('Solicitud no encontrada')
                return row[0], self._historial(cur, solicitud), self._operaciones(cur, solicitud)

    def historial(self, solicitud):
        with self._connect() as conn:
            with conn.cursor() as cur:
                return self._historial(cur, solicitud)

    def operaciones(self, solicitud):
        with self._connect() as conn:
            with conn.cursor() as cur:
                return self._operaciones(cur, solicitud)
