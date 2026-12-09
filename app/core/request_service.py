"""Casos de uso RF03. La empresa siempre se resuelve desde el usuario confiable."""
from uuid import UUID

from .repositories import CompanyRepository
from .request_repositories import RequestRepository
from .request_models import DatosContexto, EmpresaRequerida, Solicitud, SolicitudNoEncontrada


class SolicitudService:
    def __init__(self, solicitudes: RequestRepository, empresas: CompanyRepository):
        self._solicitudes = solicitudes
        self._empresas = empresas

    def _empresa(self, usuario_id: UUID) -> UUID:
        empresa = self._empresas.buscar_por_usuario(usuario_id)
        if empresa is None:
            raise EmpresaRequerida("Registra tu empresa antes de crear o consultar solicitudes")
        return empresa.id

    def contexto_empresa(self, usuario_id: UUID) -> dict:
        """Lista permitida para entrevista; nunca NIT, correo ni identificadores."""
        empresa = self._empresas.buscar_por_usuario(usuario_id)
        if empresa is None:
            raise EmpresaRequerida("Registra tu empresa antes de consultar solicitudes")
        return {"sector": empresa.sector, "ciudad": empresa.ciudad}

    def crear(self, usuario_id: UUID, titulo: str) -> Solicitud:
        solicitud = Solicitud.crear(self._empresa(usuario_id), usuario_id, titulo)
        self._solicitudes.crear(solicitud)
        return solicitud

    def listar(self, usuario_id: UUID, limite: int = 20, offset: int = 0) -> list[Solicitud]:
        if not 1 <= limite <= 100 or offset < 0:
            raise ValueError("Paginación inválida")
        return self._solicitudes.listar(self._empresa(usuario_id), limite, offset)

    def consultar(self, usuario_id: UUID, solicitud_id: UUID) -> Solicitud:
        solicitud = self._solicitudes.buscar(solicitud_id, self._empresa(usuario_id))
        if solicitud is None:
            raise SolicitudNoEncontrada("Solicitud no encontrada")
        return solicitud

    def _cambiar(self, usuario_id, solicitud_id, revision, operacion):
        anterior = self.consultar(usuario_id, solicitud_id)
        anterior.exigir_revision(revision)
        nueva = operacion(anterior)
        self._solicitudes.guardar(nueva, revision)
        return nueva

    def guardar_contexto(self, usuario_id: UUID, solicitud_id: UUID, revision: int,
                         datos: DatosContexto) -> Solicitud:
        return self._cambiar(usuario_id, solicitud_id, revision,
                             lambda s: s.editar_contexto(datos, usuario_id))

    def confirmar(self, usuario_id: UUID, solicitud_id: UUID, revision: int, version: int) -> Solicitud:
        return self._cambiar(usuario_id, solicitud_id, revision,
                             lambda s: s.confirmar(version, usuario_id))

    def enviar(self, usuario_id: UUID, solicitud_id: UUID, revision: int) -> Solicitud:
        return self._cambiar(usuario_id, solicitud_id, revision, lambda s: s.enviar(usuario_id))
