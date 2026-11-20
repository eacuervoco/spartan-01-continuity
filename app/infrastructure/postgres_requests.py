"""RF03: SQL parametrizado, instantáneas coherentes y CAS transaccional por agregado."""
from collections.abc import Callable
from dataclasses import astuple
from uuid import UUID

from psycopg import Connection

from app.core.request_models import (
    ConflictoSolicitud, ContextoVersion, DatosContexto, Entrevista, EstadoSolicitud,
    EventoSolicitud, Solicitud,
)


class PostgresRequestRepository:
    def __init__(self, connect: Callable[[], Connection]):
        self._connect = connect

    @staticmethod
    def _evento(cur, solicitud):
        e = solicitud.eventos[-1]
        cur.execute(
            """INSERT INTO public.eventos_solicitud
               (id, solicitud_id, revision, tipo, actor_id, fecha, estado, contexto_version)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (e.id, solicitud.id, e.revision, e.tipo, e.actor_id, e.fecha, e.estado.value, e.contexto_version),
        )

    @staticmethod
    def _contexto(cur, solicitud):
        c = solicitud.contexto_actual
        cur.execute(
            """INSERT INTO public.contexto_versiones
               (id, solicitud_id, version, actividad_proceso, problema, objetivo, impacto,
                restricciones, recursos, presupuesto, creado_por, creado_en)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (c.id, solicitud.id, c.version, *astuple(c.datos), c.creado_por, c.creado_en),
        )

    def crear(self, solicitud: Solicitud) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO public.solicitudes
                       (id, empresa_id, usuario_creador_id, titulo, estado, creado_en, actualizado_en, revision)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (solicitud.id, solicitud.empresa_id, solicitud.usuario_creador_id, solicitud.titulo,
                     solicitud.estado.value, solicitud.creado_en, solicitud.actualizado_en, solicitud.revision),
                )
                cur.execute(
                    "INSERT INTO public.entrevistas (id, solicitud_id, creado_en) VALUES (%s, %s, %s)",
                    (solicitud.entrevista.id, solicitud.id, solicitud.entrevista.creado_en),
                )
                self._evento(cur, solicitud)

    @staticmethod
    def _cargar(cur, row):
        # La fila raíz ya ha sido filtrada por empresa; los hijos pertenecen a esa raíz.
        cur.execute(
            """SELECT id, version, actividad_proceso, problema, objetivo, impacto, restricciones,
                      recursos, presupuesto, creado_por, creado_en, confirmado_por, confirmado_en
               FROM public.contexto_versiones WHERE solicitud_id = %s ORDER BY version""", (row[0],),
        )
        contextos = tuple(ContextoVersion(r[0], r[1], DatosContexto(*r[2:9]), *r[9:])
                          for r in cur.fetchall())
        cur.execute(
            """SELECT id, revision, tipo, actor_id, fecha, estado, contexto_version
               FROM public.eventos_solicitud WHERE solicitud_id = %s ORDER BY revision""", (row[0],),
        )
        eventos = tuple(EventoSolicitud(*r[:5], EstadoSolicitud(r[5]), r[6]) for r in cur.fetchall())
        return Solicitud(*row[:4], EstadoSolicitud(row[4]), *row[5:8],
                         Entrevista(row[8], row[9]), contextos, eventos)

    _SELECT = """SELECT s.id, s.empresa_id, s.usuario_creador_id, s.titulo, s.estado,
                        s.creado_en, s.actualizado_en, s.revision, e.id, e.creado_en
                 FROM public.solicitudes s JOIN public.entrevistas e ON e.solicitud_id = s.id"""

    def buscar(self, solicitud_id: UUID, empresa_id: UUID) -> Solicitud | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                cur.execute(self._SELECT + " WHERE s.id = %s AND s.empresa_id = %s",
                            (solicitud_id, empresa_id))
                row = cur.fetchone()
                return self._cargar(cur, row) if row else None

    def listar(self, empresa_id: UUID, limite: int, offset: int) -> list[Solicitud]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                cur.execute(self._SELECT + """ WHERE s.empresa_id = %s
                            ORDER BY s.creado_en DESC, s.id DESC LIMIT %s OFFSET %s""",
                            (empresa_id, limite, offset))
                rows = cur.fetchall()
                return [self._cargar(cur, row) for row in rows]

    def guardar(self, solicitud: Solicitud, revision_esperada: int) -> None:
        if solicitud.revision != revision_esperada + 1:
            raise ConflictoSolicitud("Revisión inválida")
        with self._connect() as conn:
            with conn.cursor() as cur:
                # El UPDATE bloquea la raíz. Una carrera pierde el CAS sin tocar hijos.
                cur.execute(
                    """UPDATE public.solicitudes SET estado = %s, actualizado_en = %s, revision = %s
                       WHERE id = %s AND empresa_id = %s AND revision = %s RETURNING id""",
                    (solicitud.estado.value, solicitud.actualizado_en, solicitud.revision,
                     solicitud.id, solicitud.empresa_id, revision_esperada),
                )
                if cur.fetchone() is None:
                    raise ConflictoSolicitud("La solicitud cambió; vuelve a consultarla")
                tipo = solicitud.eventos[-1].tipo
                if tipo == "CONTEXTO_GUARDADO":
                    self._contexto(cur, solicitud)
                elif tipo == "CONTEXTO_CONFIRMADO":
                    c = solicitud.contexto_actual
                    cur.execute(
                        """UPDATE public.contexto_versiones SET confirmado_por = %s, confirmado_en = %s
                           WHERE id = %s AND solicitud_id = %s AND version = %s
                             AND confirmado_en IS NULL RETURNING id""",
                        (c.confirmado_por, c.confirmado_en, c.id, solicitud.id, c.version),
                    )
                    if cur.fetchone() is None:
                        raise ConflictoSolicitud("La versión ya no puede confirmarse")
                self._evento(cur, solicitud)
