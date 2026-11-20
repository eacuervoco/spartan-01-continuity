"""RF03 manual. Sesión, CSRF y autorización empresarial antes de persistir."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.origin import verificar_origen
from app.api.session import COOKIE, usuario_autenticado
from app.core.request_models import (
    ConflictoSolicitud, ContextoIncompleto, DatosContexto, EmpresaRequerida,
    EstadoContexto, EstadoSolicitud, SolicitudNoEncontrada,
)
from app.core.request_service import SolicitudService
from app.core.interview_models import EntrevistaInvalida, ModeloOcupado, SalidaEntrevista


class RequestRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request):
            try:
                return await original(request)
            except RequestValidationError as exc:
                detalle = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]}
                           for e in exc.errors()]
                raise HTTPException(422, detail=detalle) from exc
            except SolicitudNoEncontrada as exc:
                raise HTTPException(404, detail="Solicitud no encontrada") from exc
            except (EmpresaRequerida, ConflictoSolicitud) as exc:
                raise HTTPException(409, detail=str(exc)) from exc
            except ModeloOcupado as exc:
                raise HTTPException(429, detail=str(exc), headers={"Retry-After": "5"}) from exc
            except (ContextoIncompleto, EntrevistaInvalida) as exc:
                raise HTTPException(422, detail=str(exc)) from exc
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(500, detail="Operación de solicitud temporalmente no disponible") from exc

        return handler


router = APIRouter(prefix="/auth/requests", tags=["Solicitudes"], route_class=RequestRoute)


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def texto_seguro(cls, valor):
        if isinstance(valor, str) and "\x00" in valor:
            raise ValueError("Texto inválido")
        return valor


class CrearSolicitud(Entrada):
    titulo: str = Field(min_length=1, max_length=150)


class DatosEntrada(Entrada):
    actividad_proceso: str | None = Field(default=None, max_length=4000)
    problema: str | None = Field(default=None, max_length=4000)
    objetivo: str | None = Field(default=None, max_length=4000)
    impacto: str | None = Field(default=None, max_length=4000)
    restricciones: str | None = Field(default=None, max_length=4000)
    recursos: str | None = Field(default=None, max_length=4000)
    presupuesto: str | None = Field(default=None, max_length=4000)


class RevisionEntrada(Entrada):
    revision: int = Field(ge=1, strict=True)


class GuardarContexto(RevisionEntrada):
    datos: DatosEntrada


class ConfirmarContexto(RevisionEntrada):
    version: int = Field(ge=1, strict=True)


class Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DatosSalida(DatosEntrada):
    model_config = ConfigDict(from_attributes=True)
    pendientes: tuple[str, ...]
    clasificacion: dict[str, Literal["DECLARADO", "PENDIENTE"]]


class ContextoSalida(Salida):
    id: UUID
    version: int
    datos: DatosSalida
    estado: EstadoContexto
    origen: Literal["MANUAL"] = "MANUAL"
    creado_por: UUID
    creado_en: datetime
    confirmado_por: UUID | None
    confirmado_en: datetime | None


class EntrevistaSalida(Salida):
    id: UUID
    creado_en: datetime


class EventoSalida(Salida):
    id: UUID
    revision: int
    tipo: str
    actor_id: UUID
    fecha: datetime
    estado: EstadoSolicitud
    contexto_version: int | None


class ResumenSolicitud(Salida):
    id: UUID
    titulo: str
    estado: EstadoSolicitud
    revision: int
    creado_en: datetime
    actualizado_en: datetime


class SolicitudSalida(ResumenSolicitud):
    entrevista: EntrevistaSalida
    contexto_actual: ContextoSalida | None
    contextos: tuple[ContextoSalida, ...]
    eventos: tuple[EventoSalida, ...]


def servicio(request: Request) -> SolicitudService:
    return request.app.state.solicitud_service


def proteger_escritura(request: Request, usuario_id: UUID = Depends(usuario_autenticado)) -> UUID:
    verificar_origen(request)
    if not request.app.state.csrf.valido(request.cookies[COOKIE], request.headers.get("x-csrf-token")):
        raise HTTPException(403, detail="Token CSRF inválido")
    return usuario_id


@router.post("", response_model=SolicitudSalida, status_code=201)
def crear(datos: CrearSolicitud, usuario_id: UUID = Depends(proteger_escritura),
          solicitudes: SolicitudService = Depends(servicio)):
    return solicitudes.crear(usuario_id, datos.titulo)


@router.get("", response_model=list[ResumenSolicitud])
def listar(usuario_id: UUID = Depends(usuario_autenticado),
           solicitudes: SolicitudService = Depends(servicio),
           limite: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0)):
    return solicitudes.listar(usuario_id, limite, offset)


@router.get("/{id}", response_model=SolicitudSalida)
def consultar(id: UUID, usuario_id: UUID = Depends(usuario_autenticado),
              solicitudes: SolicitudService = Depends(servicio)):
    return solicitudes.consultar(usuario_id, id)


@router.put("/{id}/context", response_model=SolicitudSalida)
def guardar_contexto(id: UUID, datos: GuardarContexto,
                     usuario_id: UUID = Depends(proteger_escritura),
                     solicitudes: SolicitudService = Depends(servicio)):
    return solicitudes.guardar_contexto(usuario_id, id, datos.revision,
                                       DatosContexto(**datos.datos.model_dump()))


@router.post("/{id}/confirm", response_model=SolicitudSalida)
def confirmar(id: UUID, datos: ConfirmarContexto, usuario_id: UUID = Depends(proteger_escritura),
              solicitudes: SolicitudService = Depends(servicio)):
    return solicitudes.confirmar(usuario_id, id, datos.revision, datos.version)


@router.post("/{id}/submit", response_model=SolicitudSalida)
def enviar(id: UUID, datos: RevisionEntrada, usuario_id: UUID = Depends(proteger_escritura),
           solicitudes: SolicitudService = Depends(servicio)):
    return solicitudes.enviar(usuario_id, id, datos.revision)


# RF03 Bloque 2: la propuesta de IA no es una ContextoVersion confirmada.


class MensajeEntrada(RevisionEntrada):
    operacion_id: UUID
    contenido: str = Field(min_length=1, max_length=8000)


class MensajeSalida(Salida):
    id: UUID
    entrevista_id: UUID
    operacion_id: UUID
    emisor: Literal['CLIENTE', 'IA']
    contenido: str
    fecha: datetime
    secuencia: int


class OperacionSalida(Salida):
    id: UUID
    estado: Literal['EN_CURSO', 'COMPLETADA', 'SOLO_TEXTO', 'ERROR', 'DESACTUALIZADA']
    revision_entrada: int
    revision_reservada: int
    intentos: int
    vence_en: datetime
    codigo_error: Literal['TIMEOUT', 'NO_DISPONIBLE', 'RESPUESTA_INVALIDA'] | None
    resultado: SalidaEntrevista | None
    modelo: str | None
    prompt_version: str


class HistorialSalida(Salida):
    revision: int
    mensajes: tuple[MensajeSalida, ...]
    operaciones: tuple[OperacionSalida, ...]
    formulario_manual_disponible: bool = True


def entrevista_service(request: Request):
    return request.app.state.entrevista_service


@router.get('/{id}/messages', response_model=HistorialSalida)
def historial_mensajes(id: UUID, usuario_id: UUID = Depends(usuario_autenticado),
                       entrevistas=Depends(entrevista_service)):
    return entrevistas.historial(usuario_id, id)


@router.post('/{id}/messages', response_model=OperacionSalida)
def enviar_mensaje(id: UUID, datos: MensajeEntrada, response: Response,
                   usuario_id: UUID = Depends(proteger_escritura),
                   entrevistas=Depends(entrevista_service)):
    operacion = entrevistas.conversar(usuario_id, id, datos.revision, datos.operacion_id, datos.contenido)
    if operacion.estado == 'ERROR':
        response.status_code = 504 if operacion.codigo_error == 'TIMEOUT' else 502
    elif operacion.estado == 'DESACTUALIZADA':
        response.status_code = 409
    return operacion
