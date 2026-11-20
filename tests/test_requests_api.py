"""RF03 HTTP con sesiones/CSRF reales y almacenamiento memory."""
from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

BASE = "/auth/requests"
DATOS = {"actividad_proceso": "Atención", "problema": "Pérdida de casos", "objetivo": "Seguimiento"}


def entrar(client, correo="rf03@example.com", empresa=True):
    clave = "ClaveRF03!2026_Segura"
    assert client.post("/auth/register", json={"nombre": "Cliente", "email": correo,
                       "password": clave, "confirmacion_password": clave}).status_code == 201
    assert client.post("/auth/login", json={"email": correo, "password": clave}).status_code == 200
    headers = {"X-CSRF-Token": client.get("/auth/csrf").json()["csrf_token"]}
    if empresa:
        assert client.post("/auth/companies", headers=headers,
                           json={"nombre": "Empresa", "ciudad": "Bogotá"}).status_code == 201
    return headers


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CONTINUITY_STORAGE", "memory")
    monkeypatch.setenv("CONTINUITY_ENV", "production")
    with TestClient(create_app(), base_url="https://testserver") as c:
        yield c


@pytest.fixture
def autorizado(client):
    return client, entrar(client)


def crear(client, headers):
    respuesta = client.post(BASE, headers=headers, json={"titulo": " Solicitud "})
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def test_flujo_manual_historial_y_versiones(autorizado):
    c, h = autorizado
    s = crear(c, h)
    ruta = BASE + "/" + s["id"]
    assert s["titulo"] == "Solicitud" and s["estado"] == "BORRADOR" and s["revision"] == 1
    assert s["contexto_actual"] is None and len(s["eventos"]) == 1
    assert c.get(BASE).json()[0]["id"] == s["id"]
    assert c.get(BASE, params={"limite": 1, "offset": 1}).json() == []
    assert c.get(ruta).json() == s
    respuesta = c.put(ruta + "/context", headers=h, json={"revision": 1, "datos": DATOS})
    assert respuesta.status_code == 200, respuesta.text
    s = respuesta.json()
    actual = s["contexto_actual"]
    assert actual["origen"] == "MANUAL" and actual["estado"] == "BORRADOR"
    assert actual["datos"]["presupuesto"] is None
    assert actual["datos"]["clasificacion"]["presupuesto"] == "PENDIENTE"
    assert actual["datos"]["clasificacion"]["problema"] == "DECLARADO"
    assert c.post(ruta + "/submit", headers=h, json={"revision": 2}).status_code == 422
    s = c.post(ruta + "/confirm", headers=h, json={"revision": 2, "version": 1}).json()
    confirmada = s["contexto_actual"]
    assert confirmada["estado"] == "CONFIRMADO" and confirmada["confirmado_por"]
    s = c.put(ruta + "/context", headers=h, json={"revision": 3, "datos": DATOS}).json()
    assert s["contextos"][0] == confirmada and s["contexto_actual"]["version"] == 2
    assert s["contexto_actual"]["confirmado_por"] is None
    assert c.post(ruta + "/confirm", headers=h, json={"revision": 4, "version": 1}).status_code == 409
    assert c.post(ruta + "/submit", headers=h, json={"revision": 4}).status_code == 422
    assert c.post(ruta + "/confirm", headers=h, json={"revision": 4, "version": 2}).status_code == 200
    s = c.post(ruta + "/submit", headers=h, json={"revision": 5}).json()
    assert s["estado"] == "RECIBIDA" and s["revision"] == 6
    assert s["eventos"][-1]["tipo"] == "RECIBIDA"
    assert len(s["eventos"]) == 6 and len(s["contextos"]) == 2
    assert c.get(ruta).json() == s
    assert c.post(ruta + "/submit", headers=h, json={"revision": 6}).status_code == 409
    assert c.put(ruta + "/context", headers=h, json={"revision": 6, "datos": DATOS}).status_code == 409
    assert c.post("/auth/logout", headers=h).status_code == 200
    assert c.get(ruta).status_code == 401
    assert c.post("/auth/login", json={"email": "rf03@example.com",
                                      "password": "ClaveRF03!2026_Segura"}).status_code == 200
    assert c.get(ruta).json() == s


OPERACIONES = [("post", "", {"titulo": "Solicitud"}), ("get", "", None),
               ("get", "/{id}", None),
               ("put", "/{id}/context", {"revision": 1, "datos": DATOS}),
               ("post", "/{id}/confirm", {"revision": 1, "version": 1}),
               ("post", "/{id}/submit", {"revision": 1})]


@pytest.mark.parametrize("metodo,sufijo,datos", OPERACIONES)
def test_sin_sesion(client, metodo, sufijo, datos):
    kwargs = {"json": datos} if datos is not None else {}
    assert getattr(client, metodo)(BASE + sufijo.format(id=uuid4()), **kwargs).status_code == 401


@pytest.mark.parametrize("metodo,sufijo,datos", [o for o in OPERACIONES if o[0] != "get"])
@pytest.mark.parametrize("defensa", ["sin_csrf", "csrf_invalido", "origen", "cross_site"])
def test_mutaciones_protegidas(autorizado, metodo, sufijo, datos, defensa):
    c, h = autorizado
    s = crear(c, h)
    headers = dict(h)
    if defensa == "sin_csrf":
        headers = {}
    elif defensa == "csrf_invalido":
        headers["X-CSRF-Token"] = "incorrecto"
    elif defensa == "origen":
        headers["Origin"] = "https://ajeno.example"
    else:
        headers["Sec-Fetch-Site"] = "cross-site"
    assert getattr(c, metodo)(BASE + sufijo.format(id=s["id"]), headers=headers, json=datos).status_code == 403
    assert c.get(BASE + "/" + s["id"]).json() == s
    assert len(c.get(BASE).json()) == 1


@pytest.mark.parametrize("metodo,sufijo,datos", OPERACIONES)
def test_sin_empresa(client, metodo, sufijo, datos):
    h = entrar(client, empresa=False)
    kwargs = {"json": datos} if datos is not None else {}
    assert getattr(client, metodo)(BASE + sufijo.format(id=uuid4()), headers=h, **kwargs).status_code == 409


@pytest.mark.parametrize("metodo,sufijo,datos", [o for o in OPERACIONES if "{id}" in o[1]])
def test_acceso_cruzado_indistinguible_de_inexistente(autorizado, metodo, sufijo, datos):
    c, h_a = autorizado
    s = crear(c, h_a)
    h_b = entrar(c, "rf03-otra@example.com")
    assert c.get(BASE).json() == []
    kwargs = {"json": datos} if datos is not None else {}
    ajena = getattr(c, metodo)(BASE + sufijo.format(id=s["id"]), headers=h_b, **kwargs)
    ausente = getattr(c, metodo)(BASE + sufijo.format(id=uuid4()), headers=h_b, **kwargs)
    assert ajena.status_code == ausente.status_code == 404
    assert ajena.json() == ausente.json() == {"detail": "Solicitud no encontrada"}
    uid = c.app.state.usuarios.buscar_por_correo("rf03@example.com").id
    assert c.app.state.solicitud_service.consultar(uid, UUID(s["id"])).revision == 1


@pytest.mark.parametrize("estado", ["revocada", "inactiva", "expirada"])
def test_sesion_no_vigente(autorizado, estado):
    c, h = autorizado
    s = crear(c, h)
    repo = c.app.state.sesiones
    token = c.cookies.get("continuity_session")
    if estado == "revocada":
        repo.invalidar(token)
    else:
        sesion = repo.buscar(token)
        fecha = sesion.creado_en - timedelta(hours=9 if estado == "expirada" else 1)
        repo.guardar(replace(sesion, creado_en=fecha, ultima_actividad_en=fecha,
                             expira_en=fecha + timedelta(hours=8)))
    assert c.get(BASE + "/" + s["id"]).status_code == 401
    assert c.put(BASE + "/" + s["id"] + "/context", headers=h,
                 json={"revision": 1, "datos": DATOS}).status_code == 401


@pytest.mark.parametrize("payload", [{"titulo": "  "}, {"titulo": "a" * 151},
                                     {"titulo": "Texto\x00"}, {"titulo": 123},
                                     {"titulo": "Solicitud", "empresa_id": str(uuid4())}])
def test_creacion_invalida_no_persiste(autorizado, payload):
    c, h = autorizado
    assert c.post(BASE, headers=h, json=payload).status_code == 422
    assert c.get(BASE).json() == []


@pytest.mark.parametrize("cambio", [{"revision": True}, {"revision": "1"}, {"revision": 0},
                                    {"revision": 999}, {"datos": {"problema": "a" * 4001}},
                                    {"datos": {"problema": "Texto\x00"}},
                                    {"datos": {"problema": 123}},
                                    {"datos": {"confirmado_por": str(uuid4())}},
                                    {"estado": "RECIBIDA"}])
def test_contexto_invalido_o_revision_antigua_no_modifica(autorizado, cambio):
    c, h = autorizado
    s = crear(c, h)
    respuesta = c.put(BASE + "/" + s["id"] + "/context", headers=h,
                      json={"revision": 1, "datos": DATOS, **cambio})
    assert respuesta.status_code == (409 if cambio.get("revision") == 999 else 422)
    assert c.get(BASE + "/" + s["id"]).json() == s
    detalle = respuesta.json()["detail"]
    if isinstance(detalle, list):
        assert all("input" not in error and "ctx" not in error for error in detalle)


@pytest.mark.parametrize("datos", [{}, {"problema": "Problema"}, {**DATOS, "objetivo": " "}])
def test_minimos_y_confirmacion_explicita(autorizado, datos):
    c, h = autorizado
    s = crear(c, h)
    ruta = BASE + "/" + s["id"]
    assert c.post(ruta + "/submit", headers=h, json={"revision": 1}).status_code == 422
    assert c.put(ruta + "/context", headers=h, json={"revision": 1, "datos": datos}).status_code == 200
    assert c.post(ruta + "/confirm", headers=h, json={"revision": 2, "version": 1}).status_code == 422
    assert c.post(ruta + "/submit", headers=h, json={"revision": 2}).status_code == 422
    assert c.get(ruta).json()["revision"] == 2


@pytest.mark.parametrize("parametros", [{"limite": 101}, {"limite": 0}, {"offset": -1}])
def test_paginacion_invalida(autorizado, parametros):
    c, _ = autorizado
    assert c.get(BASE, params=parametros).status_code == 422


def test_error_interno_no_filtra_contenido(autorizado, monkeypatch):
    c, h = autorizado

    def fallar(*args):
        raise RuntimeError("detalle-interno-sensible")

    monkeypatch.setattr(c.app.state.solicitudes, "crear", fallar)
    r = c.post(BASE, headers=h, json={"titulo": "Solicitud"})
    assert r.status_code == 500
    assert r.json() == {"detail": "Operación de solicitud temporalmente no disponible"}


def test_composicion_postgres_no_conecta(monkeypatch):
    import app.main as main
    from app.infrastructure.postgres_requests import PostgresRequestRepository

    def no_conectar():
        pytest.fail("La composición RF03 no debe conectar ni migrar")

    monkeypatch.setenv("CONTINUITY_STORAGE", "postgres")
    monkeypatch.setattr(main, "nueva_conexion", no_conectar)
    assert isinstance(main.create_app().state.solicitudes, PostgresRequestRepository)
