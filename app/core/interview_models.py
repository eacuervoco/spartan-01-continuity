"""Contrato de entrevista independiente del proveedor; propuestas nunca autorizan estados."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from .request_models import ConflictoSolicitud, Solicitud

Campo = Literal['actividad_proceso', 'problema', 'objetivo', 'impacto', 'restricciones', 'recursos', 'presupuesto']
CAMPOS = ('actividad_proceso', 'problema', 'objetivo', 'impacto', 'restricciones', 'recursos', 'presupuesto')
PREGUNTAS = (
    '¿Qué actividad o proceso empresarial deseas revisar?',
    '¿Qué problema has identificado en ese proceso?',
    '¿Qué objetivo esperas alcanzar?',
    '¿Qué impacto observable tiene el problema?',
    '¿Qué restricciones conoces? Puedes indicar que aún no las conoces.',
    'Si deseas declararlos, ¿con qué recursos cuentas?',
)
PROMPT_VERSION = 'rf03-entrevista-v3'


class EntrevistaInvalida(Exception):
    pass


class ModeloOcupado(Exception):
    pass


class FalloLLM(Exception):
    """Código público acotado; nunca transportar mensajes del proveedor."""
    def __init__(self, codigo='NO_DISPONIBLE'):
        self.codigo = codigo if codigo in ('TIMEOUT', 'NO_DISPONIBLE', 'RESPUESTA_INVALIDA') else 'NO_DISPONIBLE'
        super().__init__(self.codigo)


class Afirmacion(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    valor: str = Field(min_length=1, max_length=4000)
    tipo: Literal['DECLARADO', 'INFERIDO']
    fuente: UUID | None = None
    cita: str | None = Field(default=None, max_length=4000)


class SalidaEntrevista(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    respuesta: str = Field(min_length=1, max_length=8000)
    pregunta: str | None = Field(default=None, max_length=1000)
    contexto_candidato: dict[Campo, Afirmacion]
    pendientes: list[Campo] = Field(max_length=7)


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: str
    content: str


@dataclass(frozen=True, slots=True)
class GeneracionLLM:
    contenido: str
    modelo: str


class LLMProvider(Protocol):
    def generar(self, mensajes: tuple[ChatMessage, ...], esquema: dict) -> GeneracionLLM: ...


@dataclass(frozen=True, slots=True)
class LimitesEntrevista:
    entrada_chars: int = 2000
    historial_mensajes: int = 12
    historial_chars: int = 6000
    turnos: int = 30
    intentos: int = 2
    simultaneas: int = 1
    timeout: int = 300
    num_ctx: int = 4096
    num_predict: int = 384

    def __post_init__(self):
        if any(not isinstance(v, int) or v < 1 for v in (
            self.entrada_chars, self.historial_mensajes, self.historial_chars,
            self.turnos, self.intentos, self.simultaneas, self.timeout, self.num_ctx, self.num_predict,
        )) or self.entrada_chars > 8000 or self.historial_chars < self.entrada_chars:
            raise ValueError('Límites de entrevista inválidos')


@dataclass(frozen=True, slots=True)
class Mensaje:
    id: UUID
    entrevista_id: UUID
    operacion_id: UUID
    emisor: Literal['CLIENTE', 'IA']
    contenido: str
    fecha: datetime
    secuencia: int


@dataclass(frozen=True, slots=True)
class OperacionEntrevista:
    id: UUID
    entrevista_id: UUID
    contenido: str
    revision_entrada: int
    revision_reservada: int
    estado: str
    intentos: int
    token: UUID
    vence_en: datetime
    codigo_error: str | None = None
    resultado: dict | None = None
    modelo: str | None = None
    prompt_version: str = PROMPT_VERSION


def validar_contenido(contenido: str, limites: LimitesEntrevista) -> str:
    if (not isinstance(contenido, str) or not contenido.strip()
            or len(contenido.strip()) > limites.entrada_chars
            or any((ord(c) < 32 and c not in '\n\t\r') or 0xD800 <= ord(c) <= 0xDFFF for c in contenido)):
        raise EntrevistaInvalida('Mensaje vacío, demasiado largo o con caracteres inválidos')
    return contenido.strip()


def reservar(solicitud: Solicitud, anterior: OperacionEntrevista | None,
             operacion_id: UUID, contenido: str, revision: int, limites: LimitesEntrevista,
             activas: bool, turnos: int) -> tuple[OperacionEntrevista, bool]:
    """Decisión compartida memory/PG; el repositorio la ejecuta bajo bloqueo de raíz."""
    ahora = datetime.now(timezone.utc)
    if anterior:
        if anterior.contenido != contenido or anterior.revision_entrada != revision:
            raise ConflictoSolicitud('El identificador de operación ya se usó con otros datos')
        if anterior.estado in ('COMPLETADA', 'SOLO_TEXTO', 'DESACTUALIZADA'):
            return anterior, False
        if anterior.estado == 'EN_CURSO' and anterior.vence_en > ahora:
            raise ConflictoSolicitud('Operación en curso; consulta el historial antes de reintentar')
        if solicitud.revision != anterior.revision_reservada or solicitud.estado != 'BORRADOR':
            return replace(anterior, estado='DESACTUALIZADA', resultado=None), False
        solicitud._exigir_borrador()
        solicitud.exigir_revision(anterior.revision_reservada)
        if anterior.intentos >= limites.intentos:
            return replace(anterior, estado='ERROR', codigo_error=anterior.codigo_error or 'NO_DISPONIBLE'), False
        if activas:
            raise ConflictoSolicitud('Hay otra operación en curso')
        return replace(anterior, estado='EN_CURSO', intentos=anterior.intentos + 1,
                       token=uuid4(), vence_en=ahora + timedelta(seconds=limites.timeout * 2 + 30),
                       codigo_error=None), True
    solicitud._exigir_borrador()
    solicitud.exigir_revision(revision)
    if activas:
        raise ConflictoSolicitud('Hay otra operación en curso; reintenta su identificador original')
    if turnos >= limites.turnos:
        raise EntrevistaInvalida('Límite de turnos alcanzado; continúa con el contexto manual')
    return OperacionEntrevista(operacion_id, solicitud.entrevista.id, contenido, revision,
                              revision + 1, 'EN_CURSO', 1, uuid4(),
                              ahora + timedelta(seconds=limites.timeout * 2 + 30)), True


def finalizar(solicitud: Solicitud, actual: OperacionEntrevista, token: UUID,
              estado: str, resultado: dict | None, codigo: str | None, modelo: str | None):
    if actual.token != token or actual.estado != 'EN_CURSO':
        raise ConflictoSolicitud('La operación ya fue retomada o finalizada')
    if solicitud.revision != actual.revision_reservada or solicitud.estado != 'BORRADOR':
        estado, resultado = 'DESACTUALIZADA', None
    return replace(actual, estado=estado, resultado=resultado, codigo_error=codigo, modelo=modelo)


class InterviewRepository(Protocol):
    def iniciar(self, solicitud: Solicitud, operacion_id: UUID, contenido: str,
                revision: int, limites: LimitesEntrevista) -> tuple[OperacionEntrevista, bool]: ...
    def finalizar(self, solicitud: Solicitud, operacion: OperacionEntrevista, estado: str,
                  resultado: dict | None, texto: str | None, codigo: str | None,
                  modelo: str | None) -> OperacionEntrevista: ...
    def leer_historial(self, solicitud: Solicitud) -> tuple[int, tuple[Mensaje, ...], tuple[OperacionEntrevista, ...]]:
        """Revisión, mensajes y operaciones de una misma instantánea."""
        ...
    def historial(self, solicitud: Solicitud) -> tuple[Mensaje, ...]: ...
    def operaciones(self, solicitud: Solicitud) -> tuple[OperacionEntrevista, ...]: ...
