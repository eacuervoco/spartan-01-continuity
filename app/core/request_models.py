"""RF03: agregado inmutable y reglas del contexto manual, sin HTTP ni BD."""
from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4


class SolicitudNoEncontrada(Exception):
    pass


class EmpresaRequerida(Exception):
    pass


class ConflictoSolicitud(Exception):
    pass


class ContextoIncompleto(Exception):
    pass


class EstadoSolicitud(StrEnum):
    BORRADOR = "BORRADOR"
    RECIBIDA = "RECIBIDA"


class EstadoContexto(StrEnum):
    BORRADOR = "BORRADOR"
    CONFIRMADO = "CONFIRMADO"


@dataclass(frozen=True, slots=True)
class DatosContexto:
    actividad_proceso: str | None = None
    problema: str | None = None
    objetivo: str | None = None
    impacto: str | None = None
    restricciones: str | None = None
    recursos: str | None = None
    presupuesto: str | None = None

    def __post_init__(self):
        for campo in fields(self):
            valor = getattr(self, campo.name)
            if valor is not None:
                if not isinstance(valor, str) or len(valor.strip()) > 4000 or "\x00" in valor:
                    raise ValueError(f"{campo.name}: texto inválido o superior a 4000 caracteres")
                object.__setattr__(self, campo.name, valor.strip() or None)

    @property
    def pendientes(self) -> tuple[str, ...]:
        return tuple(c.name for c in fields(self) if getattr(self, c.name) is None)

    @property
    def clasificacion(self) -> dict[str, str]:
        # Todo dato de este bloque procede del cliente. Nunca se inventan inferencias.
        return {c.name: "PENDIENTE" if getattr(self, c.name) is None else "DECLARADO"
                for c in fields(self)}

    def exigir_minimos(self):
        faltan = [c for c in ("actividad_proceso", "problema", "objetivo")
                  if getattr(self, c) is None]
        if faltan:
            raise ContextoIncompleto("Faltan campos mínimos: " + ", ".join(faltan))


@dataclass(frozen=True, slots=True)
class ContextoVersion:
    id: UUID
    version: int
    datos: DatosContexto
    creado_por: UUID
    creado_en: datetime
    confirmado_por: UUID | None = None
    confirmado_en: datetime | None = None

    def __post_init__(self):
        if self.version < 1 or ((self.confirmado_por is None) != (self.confirmado_en is None)):
            raise ValueError("Versión o confirmación inválida")

    @property
    def estado(self) -> EstadoContexto:
        return EstadoContexto.CONFIRMADO if self.confirmado_en else EstadoContexto.BORRADOR


@dataclass(frozen=True, slots=True)
class Entrevista:
    id: UUID
    creado_en: datetime


@dataclass(frozen=True, slots=True)
class EventoSolicitud:
    id: UUID
    revision: int
    tipo: str
    actor_id: UUID
    fecha: datetime
    estado: EstadoSolicitud
    contexto_version: int | None = None


@dataclass(frozen=True, slots=True)
class Solicitud:
    id: UUID
    empresa_id: UUID
    usuario_creador_id: UUID
    titulo: str
    estado: EstadoSolicitud
    creado_en: datetime
    actualizado_en: datetime
    revision: int
    entrevista: Entrevista
    contextos: tuple[ContextoVersion, ...] = ()
    eventos: tuple[EventoSolicitud, ...] = ()

    @classmethod
    def crear(cls, empresa_id: UUID, actor_id: UUID, titulo: str):
        if not isinstance(titulo, str) or not titulo.strip() or len(titulo.strip()) > 150 or "\x00" in titulo:
            raise ValueError("Título requerido, máximo 150 caracteres")
        ahora = datetime.now(timezone.utc)
        evento = EventoSolicitud(uuid4(), 1, "CREADA", actor_id, ahora, EstadoSolicitud.BORRADOR)
        return cls(uuid4(), empresa_id, actor_id, titulo.strip(), EstadoSolicitud.BORRADOR,
                   ahora, ahora, 1, Entrevista(uuid4(), ahora), eventos=(evento,))

    @property
    def contexto_actual(self) -> ContextoVersion | None:
        return self.contextos[-1] if self.contextos else None

    def exigir_revision(self, revision: int):
        if revision != self.revision:
            raise ConflictoSolicitud("La solicitud cambió; vuelve a consultarla")

    def _exigir_borrador(self):
        if self.estado != EstadoSolicitud.BORRADOR:
            raise ConflictoSolicitud("La solicitud recibida es de solo lectura")

    def _con_evento(self, tipo: str, actor_id: UUID, **cambios):
        ahora = datetime.now(timezone.utc)
        nueva = replace(self, revision=self.revision + 1, actualizado_en=ahora, **cambios)
        actual = nueva.contexto_actual
        evento = EventoSolicitud(uuid4(), nueva.revision, tipo, actor_id, ahora, nueva.estado,
                                 actual.version if actual else None)
        return replace(nueva, eventos=self.eventos + (evento,))

    def editar_contexto(self, datos: DatosContexto, actor_id: UUID):
        self._exigir_borrador()
        contexto = ContextoVersion(uuid4(), len(self.contextos) + 1, datos, actor_id,
                                   datetime.now(timezone.utc))
        return self._con_evento("CONTEXTO_GUARDADO", actor_id,
                               contextos=self.contextos + (contexto,))

    def confirmar(self, version: int, actor_id: UUID):
        self._exigir_borrador()
        actual = self.contexto_actual
        if actual is None or actual.version != version:
            raise ConflictoSolicitud("Solo se puede confirmar la versión actual")
        if actual.estado == EstadoContexto.CONFIRMADO:
            raise ConflictoSolicitud("La versión ya está confirmada")
        actual.datos.exigir_minimos()
        confirmado = replace(actual, confirmado_por=actor_id, confirmado_en=datetime.now(timezone.utc))
        return self._con_evento("CONTEXTO_CONFIRMADO", actor_id,
                               contextos=self.contextos[:-1] + (confirmado,))

    def enviar(self, actor_id: UUID):
        self._exigir_borrador()
        actual = self.contexto_actual
        if actual is None:
            raise ContextoIncompleto("Registra y confirma el contexto antes del envío")
        actual.datos.exigir_minimos()
        if actual.estado != EstadoContexto.CONFIRMADO:
            raise ContextoIncompleto("Confirma la versión actual antes del envío")
        return self._con_evento("RECIBIDA", actor_id, estado=EstadoSolicitud.RECIBIDA)
