"""RF03 PostgreSQL real, OPTATIVO: requiere autorización de destino y escrituras.

No migra ni limpia tablas. Deja fixtures sintéticos con UUID únicos.
Requiere 001, 003, 004 y 005 aplicadas por un migrador autorizado.
Sin CONTINUITY_RUN_REQUEST_PG_TESTS=1 no conecta ni lee secretos.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.core.request_models import ConflictoSolicitud, DatosContexto, Solicitud
from app.core.request_service import SolicitudService
from app.core.company_service import EmpresaService
from app.core.models import Credencial, Usuario
from app.infrastructure.postgres_companies import PostgresCompanyRepository
from app.infrastructure.postgres_requests import PostgresRequestRepository
from app.infrastructure.postgres_users import PostgresUserRepository

pytestmark = pytest.mark.skipif(
    os.getenv("CONTINUITY_RUN_REQUEST_PG_TESTS") != "1",
    reason="RF03 PostgreSQL requiere autorización expresa de destino y escrituras",
)

DATOS = DatosContexto("Atención empresarial", "Se pierden casos", "Trazabilidad")


@pytest.fixture
def conectar():
    # No se permite que un DSN arbitrario redirija esta suite.
    destino = tuple(os.getenv("CONTINUITY_TEST_DB_" + campo)
                    for campo in ("HOST", "PORT", "NAME", "USER"))
    if destino != ("127.0.0.1", "15432", "continuity_rf01_test", "continuity_app"):
        pytest.fail("Destino RF03 no autorizado", pytrace=False)
    if not os.getenv("CONTINUITY_TEST_DB_PASSWORD"):
        pytest.fail("Configuración de pruebas incompleta", pytrace=False)

    def abrir():
        try:
            return psycopg.connect(host=destino[0], port=int(destino[1]), dbname=destino[2],
                                   user=destino[3], password=os.environ["CONTINUITY_TEST_DB_PASSWORD"],
                                   connect_timeout=5)
        except Exception:
            pytest.fail("No se pudo conectar al destino RF03 aprobado", pytrace=False)

    with abrir() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user")
            assert cur.fetchone() == ("continuity_rf01_test", "continuity_app")
            cur.execute("""SELECT to_regclass('public.solicitudes'), to_regclass('public.entrevistas'),
                                  to_regclass('public.contexto_versiones'),
                                  to_regclass('public.eventos_solicitud')""")
            assert all(cur.fetchone()), "Falta aplicar la migración 005 autorizada"
    return abrir


@pytest.fixture
def entorno(conectar):
    empresas = PostgresCompanyRepository(conectar)
    usuarios = PostgresUserRepository(conectar)
    ids = []
    for _ in range(2):
        uid = uuid4()
        usuarios.crear_cuenta(Usuario(uid, "Cliente RF03", f"rf03-{uuid4().hex}@example.com",
                                     datetime.now(timezone.utc)), Credencial(uid, "hash-sintetico"))
        EmpresaService(empresas).registrar(uid, "Empresa RF03", "Bogotá")
        ids.append(uid)
    repo = PostgresRequestRepository(conectar)
    return SolicitudService(repo, empresas), repo, *ids


def test_pg_persistencia_versiones_confirmacion_y_envio(conectar, entorno):
    servicio, repo, usuario, _ = entorno
    s = servicio.crear(usuario, "Solicitud persistente")
    s = servicio.guardar_contexto(usuario, s.id, 1, DATOS)
    s = servicio.confirmar(usuario, s.id, 2, 1)
    confirmada = s.contexto_actual
    s = servicio.guardar_contexto(usuario, s.id, 3, replace(DATOS, problema="Otra necesidad"))
    assert s.contextos[0] == confirmada and s.contexto_actual.confirmado_en is None
    with pytest.raises(ConflictoSolicitud):
        servicio.confirmar(usuario, s.id, 4, 1)
    s = servicio.confirmar(usuario, s.id, 4, 2)
    s = servicio.enviar(usuario, s.id, 5)
    assert PostgresRequestRepository(conectar).buscar(s.id, s.empresa_id) == s
    assert repo.listar(s.empresa_id, 20, 0) == [s]
    assert s.estado == "RECIBIDA" and s.eventos[-1].tipo == "RECIBIDA"


def test_pg_aislamiento(entorno):
    servicio, repo, usuario, otro = entorno
    s = servicio.crear(usuario, "Privada")
    from app.core.request_models import SolicitudNoEncontrada
    with pytest.raises(SolicitudNoEncontrada):
        servicio.consultar(otro, s.id)
    assert servicio.listar(otro) == [] and repo.buscar(s.id, uuid4()) is None


def test_pg_cas_concurrente_solo_un_ganador(conectar, entorno):
    servicio, repo, usuario, _ = entorno
    anterior = servicio.crear(usuario, "Carrera PostgreSQL")
    candidatas = [anterior.editar_contexto(DATOS, usuario) for _ in range(2)]
    barrera = Barrier(2)

    def guardar(s):
        barrera.wait(timeout=10)
        try:
            PostgresRequestRepository(conectar).guardar(s, 1)
            return s
        except ConflictoSolicitud:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        ganadoras = [s for s in pool.map(guardar, candidatas) if s]
    assert len(ganadoras) == 1
    assert repo.buscar(anterior.id, anterior.empresa_id) == ganadoras[0]


def test_pg_error_evento_revierte_raiz_y_contexto(entorno, monkeypatch):
    servicio, repo, usuario, _ = entorno
    s = servicio.crear(usuario, "Atomicidad")

    def fallar(*args):
        raise RuntimeError("Fallo de evento simulado")

    monkeypatch.setattr(repo, "_evento", fallar)
    with pytest.raises(RuntimeError):
        servicio.guardar_contexto(usuario, s.id, 1, DATOS)
    assert repo.buscar(s.id, s.empresa_id) == s


def test_pg_error_creacion_no_deja_raiz_ni_entrevista(entorno, monkeypatch):
    servicio, repo, usuario, _ = entorno
    empresa = servicio._empresas.buscar_por_usuario(usuario)
    s = Solicitud.crear(empresa.id, usuario, "Creación atómica")

    def fallar(*args):
        raise RuntimeError("Fallo antes del commit")

    monkeypatch.setattr(repo, "_evento", fallar)
    with pytest.raises(RuntimeError):
        repo.crear(s)
    assert repo.buscar(s.id, s.empresa_id) is None
    with repo._connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM public.solicitudes WHERE id = %s", (s.id,))
            assert cur.fetchone() == (0,)
            cur.execute("SELECT count(*) FROM public.entrevistas WHERE solicitud_id = %s", (s.id,))
            assert cur.fetchone() == (0,)


def test_pg_fk_y_check_estado(conectar, entorno):
    servicio, repo, usuario, _ = entorno
    empresa = servicio._empresas.buscar_por_usuario(usuario)
    invalida = Solicitud.crear(uuid4(), usuario, "Empresa inexistente")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        repo.crear(invalida)
    assert repo.buscar(invalida.id, invalida.empresa_id) is None
    s = servicio.crear(usuario, "Restricciones")
    with pytest.raises(psycopg.errors.CheckViolation):
        with conectar() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE public.solicitudes SET estado = %s WHERE id = %s", ("APROBADA", s.id))
    assert repo.buscar(s.id, empresa.id) == s


def test_pg_permisos_minimos(conectar):
    with conectar() as conn:
        with conn.cursor() as cur:
            for tabla in ("solicitudes", "entrevistas", "contexto_versiones", "eventos_solicitud"):
                cur.execute("""SELECT has_table_privilege(current_user, %s, 'SELECT'),
                                      has_table_privilege(current_user, %s, 'INSERT'),
                                      has_table_privilege(current_user, %s, 'DELETE')""",
                            ("public." + tabla,) * 3)
                assert cur.fetchone() == (True, True, False)
            for tabla, columna, esperado in (("solicitudes", "revision", True),
                                             ("solicitudes", "titulo", False),
                                             ("contexto_versiones", "confirmado_en", True),
                                             ("contexto_versiones", "problema", False),
                                             ("eventos_solicitud", "tipo", False)):
                cur.execute("SELECT has_column_privilege(current_user, %s, %s, 'UPDATE')",
                            ("public." + tabla, columna))
                assert cur.fetchone() == (esperado,)


def test_pg_api_reingreso_nueva_aplicacion(conectar, monkeypatch):
    import app.main as main
    monkeypatch.setenv("CONTINUITY_STORAGE", "postgres")
    monkeypatch.setenv("CONTINUITY_ENV", "production")
    monkeypatch.setattr(main, "nueva_conexion", conectar)
    correo, clave = f"rf03-api-{uuid4().hex}@example.com", "ClaveRF03!2026_Segura"
    with TestClient(main.create_app(), base_url="https://testserver") as c:
        assert c.post("/auth/register", json={"nombre": "Cliente RF03", "email": correo,
                      "password": clave, "confirmacion_password": clave}).status_code == 201
        assert c.post("/auth/login", json={"email": correo, "password": clave}).status_code == 200
        h = {"X-CSRF-Token": c.get("/auth/csrf").json()["csrf_token"]}
        assert c.post("/auth/companies", headers=h,
                      json={"nombre": "Empresa API RF03", "ciudad": "Bogotá"}).status_code == 201
        s = c.post("/auth/requests", headers=h, json={"titulo": "Persistir"}).json()
        ruta = "/auth/requests/" + s["id"]
        assert c.put(ruta + "/context", headers=h, json={"revision": 1, "datos": {
            "actividad_proceso": "Atención", "problema": "Casos perdidos", "objetivo": "Trazabilidad"
        }}).status_code == 200
        assert c.post(ruta + "/confirm", headers=h, json={"revision": 2, "version": 1}).status_code == 200
        r = c.post(ruta + "/submit", headers=h, json={"revision": 3})
        assert r.status_code == 200 and r.json()["estado"] == "RECIBIDA"
        original = r.json()
        assert c.post("/auth/logout", headers=h).status_code == 200
    with TestClient(main.create_app(), base_url="https://testserver") as c:
        assert c.post("/auth/login", json={"email": correo, "password": clave}).status_code == 200
        assert c.get(ruta).json() == original
