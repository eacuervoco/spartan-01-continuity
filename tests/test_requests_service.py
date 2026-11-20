"""RF03: reglas, aislamiento, versiones y contrato memory sin servicios externos."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

import pytest

from app.core.models import Empresa
from app.core.request_models import (
    ConflictoSolicitud, ContextoIncompleto, DatosContexto, EmpresaRequerida,
    EstadoContexto, EstadoSolicitud, Solicitud, SolicitudNoEncontrada,
)
from app.core.request_service import SolicitudService
from app.infrastructure.memory import MemoryCompanyRepository
from app.infrastructure.memory_requests import MemoryRequestRepository

COMPLETO = DatosContexto("Soporte empresarial", "Se pierden casos", "Centralizar seguimiento")


@pytest.fixture
def entorno():
    empresas, repo = MemoryCompanyRepository(), MemoryRequestRepository()
    usuario, otro = uuid4(), uuid4()
    for uid in (usuario, otro):
        empresas.crear(Empresa(uuid4(), uid, "Empresa", "Bogotá", datetime.now(timezone.utc)))
    return SolicitudService(repo, empresas), repo, usuario, otro


def test_creacion_empresa_historial_y_entrevista(entorno):
    servicio, repo, usuario, otro = entorno
    s = servicio.crear(usuario, " Mi solicitud ")
    assert s.id.version == s.entrevista.id.version == 4
    assert s.titulo == "Mi solicitud" and s.revision == 1
    assert s.estado == EstadoSolicitud.BORRADOR and s.contexto_actual is None
    assert s.usuario_creador_id == usuario and s.creado_en.tzinfo == timezone.utc
    assert s.eventos[0].tipo == "CREADA" and s.eventos[0].actor_id == usuario
    assert servicio.listar(usuario) == [s] and servicio.listar(otro) == []
    assert repo.buscar(s.id, s.empresa_id) == s
    with pytest.raises(FrozenInstanceError):
        s.titulo = "Otro"
    with pytest.raises(ConflictoSolicitud):
        repo.crear(s)


@pytest.mark.parametrize("titulo", ["", "  ", "a" * 151, "texto\x00", None])
def test_titulo_invalido(titulo):
    with pytest.raises(ValueError):
        Solicitud.crear(uuid4(), uuid4(), titulo)


@pytest.mark.parametrize("valor", [123, "a" * 4001, "texto\x00"])
def test_contexto_valida_textos(valor):
    with pytest.raises(ValueError):
        DatosContexto(problema=valor)


def test_pendientes_y_procedencia_sin_inventar():
    datos = DatosContexto(" Soporte ", " \t ", presupuesto=None)
    assert datos.actividad_proceso == "Soporte" and datos.problema is None
    assert datos.clasificacion["actividad_proceso"] == "DECLARADO"
    assert datos.clasificacion["presupuesto"] == "PENDIENTE"
    assert "problema" in datos.pendientes


@pytest.mark.parametrize("accion", ["crear", "listar", "consultar"])
def test_exige_empresa(entorno, accion):
    servicio, _, _, _ = entorno
    argumentos = {"crear": ("Título",), "listar": (), "consultar": (uuid4(),)}
    with pytest.raises(EmpresaRequerida):
        getattr(servicio, accion)(uuid4(), *argumentos[accion])


@pytest.mark.parametrize("accion", ["consultar", "guardar_contexto", "confirmar", "enviar"])
def test_no_acceso_cruzado(entorno, accion):
    servicio, _, usuario, otro = entorno
    s = servicio.crear(usuario, "Privada")
    args = {"consultar": (), "guardar_contexto": (1, COMPLETO), "confirmar": (1, 1), "enviar": (1,)}
    with pytest.raises(SolicitudNoEncontrada):
        getattr(servicio, accion)(otro, s.id, *args[accion])
    assert servicio.consultar(usuario, s.id) == s


def test_versiones_confirmacion_y_envio(entorno):
    servicio, _, usuario, _ = entorno
    s = servicio.crear(usuario, "Solicitud")
    s = servicio.guardar_contexto(usuario, s.id, s.revision, COMPLETO)
    primera = s.contexto_actual
    with pytest.raises(ContextoIncompleto, match="Confirma"):
        servicio.enviar(usuario, s.id, s.revision)
    s = servicio.confirmar(usuario, s.id, s.revision, 1)
    assert s.contexto_actual.confirmado_por == usuario and s.contexto_actual.confirmado_en
    confirmada = s.contexto_actual
    with pytest.raises(ConflictoSolicitud, match="ya está"):
        servicio.confirmar(usuario, s.id, s.revision, 1)
    s = servicio.guardar_contexto(usuario, s.id, s.revision, replace(COMPLETO, problema="Otro problema"))
    assert s.contextos[0] == confirmada and s.contexto_actual.version == 2
    assert s.contexto_actual.estado == EstadoContexto.BORRADOR
    assert s.contexto_actual.confirmado_por is None
    assert primera.datos == confirmada.datos
    with pytest.raises(ConflictoSolicitud, match="versión actual"):
        servicio.confirmar(usuario, s.id, s.revision, 1)
    with pytest.raises(ContextoIncompleto):
        servicio.enviar(usuario, s.id, s.revision)
    s = servicio.confirmar(usuario, s.id, s.revision, 2)
    s = servicio.enviar(usuario, s.id, s.revision)
    assert s.estado == EstadoSolicitud.RECIBIDA
    assert [e.revision for e in s.eventos] == list(range(1, s.revision + 1))
    assert s.eventos[-1].tipo == "RECIBIDA" and s.eventos[-1].contexto_version == 2
    assert servicio.consultar(usuario, s.id) == s
    for accion in (lambda: servicio.enviar(usuario, s.id, s.revision),
                   lambda: servicio.guardar_contexto(usuario, s.id, s.revision, COMPLETO),
                   lambda: servicio.confirmar(usuario, s.id, s.revision, 2)):
        with pytest.raises(ConflictoSolicitud, match="solo lectura"):
            accion()


@pytest.mark.parametrize("campo", ["actividad_proceso", "problema", "objetivo"])
def test_minimos_para_confirmar_y_enviar(entorno, campo):
    servicio, _, usuario, _ = entorno
    s = servicio.crear(usuario, "Parcial")
    s = servicio.guardar_contexto(usuario, s.id, s.revision, replace(COMPLETO, **{campo: None}))
    for accion in (lambda: servicio.confirmar(usuario, s.id, s.revision, 1),
                   lambda: servicio.enviar(usuario, s.id, s.revision)):
        with pytest.raises(ContextoIncompleto, match=campo):
            accion()
    assert servicio.consultar(usuario, s.id) == s


def test_sin_contexto_no_confirma_ni_envia(entorno):
    servicio, _, usuario, _ = entorno
    s = servicio.crear(usuario, "Vacía")
    with pytest.raises(ConflictoSolicitud):
        servicio.confirmar(usuario, s.id, 1, 1)
    with pytest.raises(ContextoIncompleto):
        servicio.enviar(usuario, s.id, 1)


def test_revision_antigua_no_modifica(entorno):
    servicio, _, usuario, _ = entorno
    s = servicio.crear(usuario, "Concurrente")
    nueva = servicio.guardar_contexto(usuario, s.id, 1, COMPLETO)
    with pytest.raises(ConflictoSolicitud):
        servicio.guardar_contexto(usuario, s.id, 1, DatosContexto())
    assert servicio.consultar(usuario, s.id) == nueva


def test_memory_cas_atomicidad_y_aislamiento(entorno):
    servicio, repo, usuario, _ = entorno
    anterior = servicio.crear(usuario, "Carrera")
    nuevas = [anterior.editar_contexto(COMPLETO, usuario) for _ in range(2)]
    barrera = Barrier(2)

    def guardar(s):
        barrera.wait(timeout=5)
        try:
            repo.guardar(s, anterior.revision)
            return s
        except ConflictoSolicitud:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        ganadoras = [s for s in pool.map(guardar, nuevas) if s]
    assert len(ganadoras) == 1
    assert repo.buscar(anterior.id, anterior.empresa_id) == ganadoras[0]
    assert repo.buscar(anterior.id, uuid4()) is None
    with pytest.raises(ConflictoSolicitud):
        repo.guardar(replace(ganadoras[0], empresa_id=uuid4()), 2)


def test_listado_paginado(entorno):
    servicio, _, usuario, _ = entorno
    solicitudes = [servicio.crear(usuario, f"Solicitud {i}") for i in range(3)]
    assert servicio.listar(usuario, 1, 1) == [solicitudes[1]]
    for limite, offset in [(0, 0), (101, 0), (1, -1)]:
        with pytest.raises(ValueError):
            servicio.listar(usuario, limite, offset)
