"""Preparación del despliegue (Render + Neon): cabeceras de seguridad e IP del cliente detrás del proxy."""

import secrets
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Configuracion
from app.db.modelos import Auditoria
from app.main import crear_app, ip_del_cliente

pytestmark = pytest.mark.integracion


def configuracion(motor, tmp_path, **cambios) -> Configuracion:
    base = dict(url_base_datos=motor.url.render_as_string(hide_password=False), jwt_secreto=secrets.token_urlsafe(48),
                entorno="pruebas", dir_medios=tmp_path / "medios")
    return Configuracion(**{**base, **cambios})


def test_cabeceras_de_seguridad_en_la_api_y_en_el_frontend(motor, tmp_path):
    with TestClient(crear_app(configuracion(motor, tmp_path))) as http:
        for ruta in ("/salud", "/app/index.html", "/auth/yo"):
            h = http.get(ruta).headers
            csp = h["Content-Security-Policy"]
            assert "frame-ancestors 'none'" in csp and "script-src 'self'" in csp and "object-src 'none'" in csp
            assert "https://fonts.googleapis.com" in csp and "https://fonts.gstatic.com" in csp
            assert h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff"
            assert h["Referrer-Policy"] == "strict-origin-when-cross-origin" and h["Cache-Control"] == "no-store"
            assert "Strict-Transport-Security" not in h          # solo en producción (HTTPS del proveedor)


def test_produccion_agrega_hsts_oculta_la_documentacion_y_no_abre_cors(motor, tmp_path):
    with TestClient(crear_app(configuracion(motor, tmp_path, entorno="produccion", medios="bd"))) as http:
        r = http.get("/salud")
        assert r.status_code == 200 and r.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert http.get("/docs").status_code == 404 and http.get("/openapi.json").status_code == 404
        # Mismo origen: sin orígenes configurados no se responde a otros sitios.
        pre = http.options("/auth/login", headers={"Origin": "https://otro.example", "Access-Control-Request-Method": "POST"})
        assert "access-control-allow-origin" not in {k.lower() for k in pre.headers}


def test_cloudinary_solo_se_permite_en_imagenes_si_esta_configurado(motor, tmp_path):
    con = configuracion(motor, tmp_path, entorno="produccion", cloudinary_url="cloudinary://clave:secreto@nube")
    with TestClient(crear_app(con)) as http:
        csp = http.get("/salud").headers["Content-Security-Policy"]
    assert "img-src 'self' data: blob: https://res.cloudinary.com" in csp
    assert "res.cloudinary.com" not in csp.split("img-src")[0]


@pytest.mark.parametrize("cabecera,saltos,esperada", [
    ("203.0.113.7", 1, "203.0.113.7"),
    ("6.6.6.6, 203.0.113.7", 1, "203.0.113.7"),          # la entrada falsificada por el cliente se ignora
    ("6.6.6.6, 203.0.113.7, 10.0.0.2", 2, "203.0.113.7"),
    ("203.0.113.7", 2, None),                            # menos entradas que proxies: no se confía
    (None, 1, None), ("", 1, None), ("203.0.113.7", 0, None),
])
def test_ip_del_cliente_se_toma_desde_la_derecha(cabecera, saltos, esperada):
    assert ip_del_cliente(cabecera, saltos) == esperada


@pytest.mark.parametrize("saltos", [-1, 6])
def test_saltos_de_proxy_fuera_de_rango(motor, tmp_path, saltos):
    with pytest.raises(RuntimeError):
        configuracion(motor, tmp_path, saltos_proxy=saltos)


def test_la_auditoria_registra_la_ip_real_aunque_el_cliente_falsifique_la_cabecera(motor, tmp_path):
    marca = f"proxy.{uuid.uuid4().hex[:8]}@integracion.test"
    with TestClient(crear_app(configuracion(motor, tmp_path, saltos_proxy=1))) as http:
        r = http.post("/auth/login", json={"email": marca, "password": "Incorrecta-2026"},
                      headers={"X-Forwarded-For": "6.6.6.6, 203.0.113.7"})
        assert r.status_code == 401
    with Session(motor) as s:
        filas = [a for a in s.scalars(select(Auditoria).where(Auditoria.accion == "LOGIN_FALLIDO")
                                      .order_by(Auditoria.id_auditoria.desc()).limit(50))
                 if (a.detalle or {}).get("email") == marca]
    assert [str(a.ip) for a in filas] == ["203.0.113.7"]
