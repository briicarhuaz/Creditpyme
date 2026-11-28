"""Contrato CORS para el prototipo y verificación HTTP por TCP local real."""

import socket
import threading
import time
from dataclasses import replace

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.config import Configuracion
from app.main import crear_app

from .api_datos import CLAVE, poblar
from .conftest import cabeza_migraciones
from .datos import crear_condicion, crear_producto

pytestmark = pytest.mark.integracion
ORIGEN = "http://127.0.0.1:8731"


@pytest.mark.parametrize("origen", [
    "*", "null", "http://*.example", "file:///prototipo-v3/index.html",
    "http://127.0.0.1:8731/prototipo-v3", "http://127.0.0.1:8731/",
    "https://usuario:clave@ejemplo.test", "https://ejemplo.test?q=1",
    "https://ejemplo.test#seccion", "https://ejemplo.test:99999", "http://",
    "https://ejemplo.test con-espacios",
])
def test_configuracion_cors_rechaza_origenes_no_explicitos(entorno_api, origen):
    with pytest.raises(RuntimeError, match="CREDITPYME_CORS_ORIGENES"):
        replace(entorno_api.config, cors_origenes=(origen,))


def test_cors_configurable_por_entorno_sin_origenes_implicitos(entorno_api, monkeypatch):
    # No se imprime ni se obtiene el secreto real del proyecto.
    monkeypatch.setenv("CREDITPYME_JWT_SECRETO", entorno_api.config.jwt_secreto)
    monkeypatch.setenv("DATABASE_URL", entorno_api.config.url_base_datos)
    monkeypatch.setenv("CREDITPYME_ENTORNO", "pruebas")
    monkeypatch.setenv("CREDITPYME_CORS_ORIGENES", " http://localhost:8731, http://127.0.0.1:8731 ")
    assert Configuracion.desde_entorno().cors_origenes == ("http://localhost:8731", ORIGEN)
    monkeypatch.setenv("CREDITPYME_CORS_ORIGENES", "")
    config = Configuracion.desde_entorno()
    assert config.cors_origenes == ()
    with TestClient(crear_app(config)) as http:
        r = http.options("/negocio/ventas", headers={"Origin": ORIGEN, "Access-Control-Request-Method": "POST"})
    assert r.status_code == 405
    assert "access-control-allow-origin" not in r.headers


@pytest.mark.parametrize("origen,metodo,cabeceras", [
    ("http://localhost:8732", "POST", "authorization,content-type,idempotency-key"),
    ("https://ajeno.example", "POST", "authorization,content-type,idempotency-key"),
    (ORIGEN, "TRACE", "authorization"),
    (ORIGEN, "POST", "authorization,x-negocio"),
])
def test_preflight_rechaza_origen_metodo_o_cabecera_ajenos(entorno_api, origen, metodo, cabeceras):
    app = crear_app(replace(entorno_api.config, cors_origenes=(ORIGEN,)))
    with TestClient(app) as http:
        r = http.options("/negocio/ventas", headers={"Origin": origen, "Access-Control-Request-Method": metodo,
                                                    "Access-Control-Request-Headers": cabeceras})
    assert r.status_code == 400
    assert r.headers.get("access-control-allow-origin") != "*"
    assert "access-control-allow-credentials" not in r.headers
    if origen != ORIGEN:
        assert "access-control-allow-origin" not in r.headers


def test_http_tcp_real_salud_login_perfiles_venta_idempotente_y_cors(entorno_api):
    """Uvicorn + HTTP real + PostgreSQL aislado; sin registros en desarrollo.

    Las sesiones usan la conexión transaccional de la fixture, como el resto
    de la integración. La transacción exterior se revierte al finalizar.
    """
    esc = poblar(entorno_api.sesion)
    crear_condicion(entorno_api.sesion, esc.cliente_a1)
    producto = crear_producto(entorno_api.sesion, esc.negocio_a, "HTTP_REAL", "100.00")
    entorno_api.sesion.commit()
    id_cliente, id_producto = esc.cliente_a1.id_cliente, producto.id_producto
    app = crear_app(replace(entorno_api.config, cors_origenes=(ORIGEN,)))
    app.state.fabrica_sesiones = entorno_api.app.state.fabrica_sesiones
    assert app.state.motor.url.database == "creditpyme_pruebas"
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    puerto = sock.getsockname()[1]
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="error", access_log=False))
    hilo = threading.Thread(target=servidor.run, kwargs={"sockets": [sock]}, daemon=True)
    hilo.start()
    try:
        limite = time.monotonic() + 10
        while not servidor.started and hilo.is_alive() and time.monotonic() < limite:
            time.sleep(0.01)
        assert servidor.started, "Uvicorn no inició el servidor local"
        with httpx.Client(base_url=f"http://127.0.0.1:{puerto}", timeout=5, trust_env=False) as http:
            r = http.get("/salud", headers={"Origin": ORIGEN})
            assert r.status_code == 200
            assert r.json() == {"estado": "ok", "base_datos": "ok", "version_esquema": cabeza_migraciones()}
            assert r.headers["access-control-allow-origin"] == ORIGEN
            assert "access-control-allow-credentials" not in r.headers
            assert http.get("/docs").status_code == 200
            assert "/negocio/ventas" in http.get("/openapi.json").json()["paths"]
            r = http.options("/negocio/ventas", headers={"Origin": ORIGEN, "Access-Control-Request-Method": "POST",
                              "Access-Control-Request-Headers": "authorization,content-type,idempotency-key"})
            assert r.status_code == 200
            assert {"authorization", "content-type", "idempotency-key"} <= {
                h.strip().lower() for h in r.headers["access-control-allow-headers"].split(",")}
            roles = [(esc.admin_a.email, "NEGOCIO", "/negocio/actual", "/plataforma/negocios"),
                     (esc.plataforma.email, "PLATAFORMA", "/plataforma/negocios", "/negocio/actual"),
                     ("cliente1@correo.pe", "CLIENTE", "/cliente/cuentas", "/plataforma/negocios")]
            negocio_headers = None
            for email, rol, permitida, prohibida in roles:
                r = http.post("/auth/login", headers={"Origin": ORIGEN}, json={"email": email, "password": CLAVE})
                assert r.status_code == 200
                assert r.json()["rol"] == rol and r.headers["access-control-allow-origin"] == ORIGEN
                headers = {"Origin": ORIGEN, "Authorization": "Bearer " + r.json()["access_token"]}
                assert http.get("/auth/yo", headers=headers).status_code == 200
                assert http.get(permitida, headers=headers).status_code == 200
                denegada = http.get(prohibida, headers=headers)
                assert denegada.status_code == 403
                assert denegada.json()["error"]["codigo"] == "PERMISO_DENEGADO"
                assert denegada.headers["access-control-allow-origin"] == ORIGEN
                if rol == "NEGOCIO":
                    negocio_headers = headers
                if rol == "CLIENTE":
                    assert http.post("/negocio/cortes", headers=headers).status_code == 403
            r = http.get("/negocio/clientes", headers={"Origin": ORIGEN})
            assert r.status_code == 401 and r.headers["access-control-allow-origin"] == ORIGEN
            datos = {"id_cliente": id_cliente, "modalidad": "UNICO",
                     "items": [{"id_producto": id_producto, "cantidad": "1.00"}]}
            headers = {**negocio_headers, "Idempotency-Key": "http-real-venta"}
            venta = http.post("/negocio/ventas", headers=headers, json=datos)
            assert venta.status_code == 201
            assert venta.headers["access-control-allow-origin"] == ORIGEN
            repetida = http.post("/negocio/ventas", headers=headers, json=datos)
            assert repetida.status_code == 200 and repetida.json()["repetida"] is True
            assert repetida.json()["id_venta"] == venta.json()["id_venta"]
            ajena = http.get("/salud", headers={"Origin": "http://localhost:8732"})
            assert "access-control-allow-origin" not in ajena.headers
    finally:
        servidor.should_exit = True
        hilo.join(timeout=10)
        sock.close()
        assert not hilo.is_alive(), "El servidor de pruebas no terminó"
