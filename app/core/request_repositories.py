"""Persistencia del agregado RF03: cada escritura incluye su evento atómicamente."""
from typing import Protocol
from uuid import UUID

from .request_models import Solicitud


class RequestRepository(Protocol):
    def crear(self, solicitud: Solicitud) -> None: ...
    def buscar(self, solicitud_id: UUID, empresa_id: UUID) -> Solicitud | None: ...
    def listar(self, empresa_id: UUID, limite: int, offset: int) -> list[Solicitud]: ...
    def guardar(self, solicitud: Solicitud, revision_esperada: int) -> None:
        """Todo o nada; una revisión concurrente produce ConflictoSolicitud."""
        ...
