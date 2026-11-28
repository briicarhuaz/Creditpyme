"""Contratos mínimos de las fases 3A y 3B, sobre PostgreSQL aislado."""

import pytest
from sqlalchemy import select, func

from app.db.modelos import Auditoria, Usuario, Venta

from .api_datos import poblar
from .api_util import iniciar
from .test_pagos import crear_venta
from .test_ventas import preparar, cuerpo, foto

pytestmark = pytest.mark.integracion


@pytest.mark.parametrize("modalidad,n", [("UNICO", None), ("CUOTAS", 6)])
def test_vista_previa_reutiliza_motor_sin_persistir_y_coincide_con_registro(entorno_api, modalidad, n):
    esc = poblar(entorno_api.sesion)
    producto, h = preparar(entorno_api, esc)
    datos = cuerpo(esc, producto, modalidad=modalidad, n=n)
    antes = foto(entorno_api)
    auditorias = entorno_api.sesion.scalar(select(func.count()).select_from(Auditoria))
    previa = entorno_api.http.post("/negocio/ventas/simulacion", headers=h, json=datos)
    assert previa.status_code == 200, previa.text
    assert foto(entorno_api) == antes
    assert entorno_api.sesion.scalar(select(func.count()).select_from(Auditoria)) == auditorias
    r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": "desde-vista-previa"}, json=datos)
    assert r.status_code == 201, r.text
    for campo in ("monto_venta", "monto_financiado", "tasa_aplicada", "dias_gracia", "fecha_pago_ciclo",
                  "fecha_corte_ciclo", "obligaciones", "detalles", "moneda", "condicion_original"):
        assert previa.json()[campo] == r.json()[campo], campo


def test_vista_previa_rechaza_exceso_y_no_admite_precio_del_navegador(entorno_api):
    esc = poblar(entorno_api.sesion)
    producto, h = preparar(entorno_api, esc)
    d = cuerpo(esc, producto)
    antes = foto(entorno_api)
    d["items"][0]["cantidad"] = "100000.00"
    assert entorno_api.http.post("/negocio/ventas/simulacion", headers=h, json=d).status_code == 409
    assert foto(entorno_api) == antes
    d["items"][0]["cantidad"] = "1.00"
    d["items"][0]["precio_unitario"] = "0.01"
    assert entorno_api.http.post("/negocio/ventas/simulacion", headers=h, json=d).status_code == 422
    assert foto(entorno_api) == antes


def test_cronogramas_del_cliente_aislados_y_con_condicion_original(entorno_api):
    esc = poblar(entorno_api.sesion)
    venta, h, _ = crear_venta(entorno_api, esc)
    hc = iniciar(entorno_api, "cliente1@correo.pe")
    otro = iniciar(entorno_api, "cliente2@correo.pe")
    r = entorno_api.http.get(f"/cliente/ventas/{venta['id_venta']}", headers=hc)
    assert r.status_code == 200, r.text
    assert r.json()["obligaciones"] == venta["obligaciones"]
    assert r.json()["condicion_original"]["valor_tasa_compensatoria"] == "24.000000000"
    assert [v["id_venta"] for v in entorno_api.http.get("/cliente/ventas", headers=hc).json()] == [venta["id_venta"]]
    assert entorno_api.http.get("/cliente/ventas", headers=otro).json() == []
    assert entorno_api.http.get(f"/cliente/ventas/{venta['id_venta']}", headers=otro).status_code == 404
    assert entorno_api.http.get("/cliente/ventas", headers=hc, params={"id_negocio": esc.negocio_b.id_negocio}).status_code == 404
    assert entorno_api.http.post("/negocio/ventas/simulacion", headers=hc, json={}).status_code == 403
    assert entorno_api.http.get("/cliente/ventas", headers=h).status_code == 403


def test_logout_revoca_tokens_y_se_audita_sin_secretos(entorno_api):
    esc = poblar(entorno_api.sesion)
    h1, h2 = iniciar(entorno_api, esc.admin_a.email), iniciar(entorno_api, esc.admin_a.email)
    r = entorno_api.http.post("/auth/logout", headers=h1)
    assert r.status_code == 204
    assert entorno_api.http.get("/auth/yo", headers=h1).status_code == 401
    assert entorno_api.http.get("/auth/yo", headers=h2).status_code == 401
    evento = entorno_api.sesion.scalars(select(Auditoria).where(Auditoria.accion == "MODIFICACION")
                                       .order_by(Auditoria.id_auditoria.desc())).first()
    assert evento.detalle == {"operacion": "LOGOUT", "sesiones_revocadas": True}
    assert "Bearer" not in str(evento.detalle)


def test_logout_disponible_con_clave_temporal_y_estaticos_sin_secretos(entorno_api):
    esc = poblar(entorno_api.sesion)
    esc.admin_a.debe_cambiar_clave = True
    entorno_api.sesion.commit()
    h = iniciar(entorno_api, esc.admin_a.email)
    assert entorno_api.http.post("/auth/logout", headers=h).status_code == 204
    for path in ("/app/", "/app/negocio/clientes.html", "/app/js/app.js"):
        r = entorno_api.http.get(path)
        assert r.status_code == 200
        assert "CP_DATA" not in r.text
    assert entorno_api.http.get("/app/%2e%2e/.env").status_code == 404
    assert entorno_api.http.get("/app/%2e%2e/backend/app/config.py").status_code == 404
