"""RF03 manual. Sesión, CSRF y autorización empresarial antes de persistir."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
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
            except ContextoIncompleto as exc:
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
