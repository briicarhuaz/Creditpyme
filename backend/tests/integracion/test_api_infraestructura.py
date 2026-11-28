"""Infraestructura FastAPI: conectividad real, salud, errores uniformes, OpenAPI y CORS."""

import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Configuracion
from app.main import crear_app

from .conftest import cabeza_migraciones

pytestmark = pytest.mark.integracion


def _config(url: str, **extra) -> Configuracion:
    return Configuracion(url_base_datos=url, jwt_secreto=secrets.token_urlsafe(48), **extra)


def test_conectividad_real_http_fastapi_sqlalchemy_postgresql(motor):
    """Sin sustituciones: el cliente HTTP llama a la API, que consulta PostgreSQL con su propio motor."""
    app = crear_app(_config(motor.url.render_as_string(hide_password=False), entorno="pruebas"))
    with TestClient(app) as http:
        r = http.get("/salud")
    assert r.status_code == 200
    assert r.json() == {"estado": "ok", "base_datos": "ok", "version_esquema": cabeza_migraciones()}
    with motor.connect() as c:
        assert c.execute(text("SELECT current_database()")).scalar() == app.state.motor.url.database


def test_salud_informa_si_postgresql_no_responde(motor):
    url = motor.url.set(port=5499).render_as_string(hide_password=False)  # puerto local cerrado
    with TestClient(crear_app(_config(url, entorno="pruebas"))) as http:
        r = http.get("/salud")
    assert r.status_code == 503
    assert r.json()["error"]["codigo"] == "SERVICIO_NO_DISPONIBLE"
    assert "5499" not in r.text and "password" not in r.text.lower()  # no expone detalles de conexión


def test_formato_uniforme_de_errores(entorno_api):
    http = entorno_api.http
    r = http.get("/no-existe")
    assert r.status_code == 404 and r.json()["error"]["codigo"] == "NO_ENCONTRADO"
    r = http.post("/auth/login", json={"email": "x@y.pe"})  # falta la contraseña
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["codigo"] == "DATOS_INVALIDOS" and err["detalles"][0]["campo"] == "password"
    r = http.post("/auth/login", json={"email": "x@y.pe", "password": "a", "rol": "PLATAFORMA"})
    assert r.status_code == 422  # campos no previstos se rechazan (no se puede «pedir» un rol)
    r = http.get("/salud", headers={"Authorization": "Bearer x"})
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("entorno, visible", [("desarrollo", True), ("pruebas", True), ("produccion", False)])
def test_openapi_solo_fuera_de_produccion(motor, entorno, visible):
    # En producción CLOUDINARY_URL es obligatoria (disco efímero); aquí basta un valor bien formado.
    extra = {"cloudinary_url": "cloudinary://clave:secreto@nube"} if entorno == "produccion" else {}
    with TestClient(crear_app(_config(motor.url.render_as_string(hide_password=False), entorno=entorno, **extra))) as http:
        assert (http.get("/openapi.json").status_code == 200) is visible
        assert (http.get("/docs").status_code == 200) is visible


def test_cors_preparado_para_el_frontend(motor):
    origen = "http://127.0.0.1:8731"
    app = crear_app(_config(motor.url.render_as_string(hide_password=False), cors_origenes=(origen,)))
    with TestClient(app) as http:
        permitido = http.options("/auth/login", headers={"Origin": origen, "Access-Control-Request-Method": "POST",
                                                          "Access-Control-Request-Headers": "content-type"})
        ajeno = http.options("/auth/login", headers={"Origin": "http://malicioso.example",
                                                     "Access-Control-Request-Method": "POST"})
    assert permitido.status_code == 200 and permitido.headers["access-control-allow-origin"] == origen
    assert "access-control-allow-origin" not in ajeno.headers


@pytest.mark.parametrize("secreto, error", [
    ("", "al menos 32"),
    ("corto", "al menos 32"),
    ("reemplace-por-un-secreto-aleatorio-de-al-menos-32-caracteres", "texto de ejemplo"),  # plantilla anterior
    ("changeme-changeme-changeme-changeme-1234", "texto de ejemplo"),
    ("s" * 40, "poca variedad"),
    ("abababababababababababababababababab", "poca variedad"),
])
def test_configuracion_rechaza_secretos_vacios_cortos_de_ejemplo_o_repetitivos(secreto, error):
    with pytest.raises(RuntimeError, match=error):
        Configuracion(url_base_datos="postgresql+psycopg://x/y_pruebas", jwt_secreto=secreto)


def test_configuracion_acepta_secreto_aleatorio_y_lo_oculta():
    secreto = secrets.token_urlsafe(48)
    config = Configuracion(url_base_datos="x", jwt_secreto=secreto)
    assert secreto not in repr(config) and "jwt_secreto" not in repr(config)
    with pytest.raises(RuntimeError, match="CREDITPYME_ENTORNO"):
        Configuracion(url_base_datos="x", jwt_secreto=secreto, entorno="otro")


def test_la_plantilla_env_no_trae_un_secreto_utilizable():
    from pathlib import Path
    plantilla = (Path(__file__).resolve().parents[3] / ".env.example").read_text(encoding="utf-8")
    linea = next(l for l in plantilla.splitlines() if l.startswith("CREDITPYME_JWT_SECRETO="))
    assert linea == "CREDITPYME_JWT_SECRETO="
