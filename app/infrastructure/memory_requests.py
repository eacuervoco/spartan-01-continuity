"""Repositorio RF03 por agregado inmutable, con comparación y guardado bajo bloqueo."""
from threading import RLock
from uuid import UUID

from app.core.request_models import ConflictoSolicitud, Solicitud


class MemoryRequestRepository:
    def __init__(self):
        self._lock = RLock()
        self._solicitudes: dict[UUID, Solicitud] = {}

    def crear(self, solicitud: Solicitud) -> None:
        with self._lock:
            if solicitud.id in self._solicitudes:
                raise ConflictoSolicitud("Solicitud duplicada")
            self._solicitudes[solicitud.id] = solicitud

    def buscar(self, solicitud_id: UUID, empresa_id: UUID) -> Solicitud | None:
        with self._lock:
            solicitud = self._solicitudes.get(solicitud_id)
            return solicitud if solicitud and solicitud.empresa_id == empresa_id else None

    def listar(self, empresa_id: UUID, limite: int, offset: int) -> list[Solicitud]:
        with self._lock:
            propias = sorted((s for s in self._solicitudes.values() if s.empresa_id == empresa_id),
                             key=lambda s: (s.creado_en, s.id), reverse=True)
            return propias[offset:offset + limite]

    def guardar(self, solicitud: Solicitud, revision_esperada: int) -> None:
        with self._lock:
            anterior = self.buscar(solicitud.id, solicitud.empresa_id)
            if (anterior is None or anterior.revision != revision_esperada
                    or solicitud.revision != revision_esperada + 1):
                raise ConflictoSolicitud("La solicitud cambió; vuelve a consultarla")
            self._solicitudes[solicitud.id] = solicitud
