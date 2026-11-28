"""Regresiones de la auditoría independiente del 28/11/2026.

- AUD-01: cada movimiento de la cuenta corriente conserva la moneda de su operación, también después de
  que la cuenta cambie de moneda; no hay conversión ni se reescriben importes.
- AUD-02: la línea y el disponible se informan en la moneda de la condición vigente, haya o no ventas.
- AUD-14: «exigible a la fecha» separa lo vencido (o que vence hoy) de las cuotas posteriores.
"""

import uuid
from datetime import datetime
from decimal import Decimal as D

import pytest

from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS
from .api_datos import CLAVE, poblar
from .api_util import iniciar
from .datos import crear_producto
from .test_pagos import crear_venta

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def reloj(entorno, *args):
    entorno.app.state.reloj = RelojFijo(a_instante(datetime(*args), "America/Lima"))


def condicion(entorno, h, id_cliente, moneda, limite):
    tasa = {"tipo": "EFECTIVA", "valor": "24", "periodo": "ANUAL"}
    r = entorno.http.post(f"/negocio/clientes/{id_cliente}/condiciones", headers=h, json={
        "moneda": moneda, "limite_credito": limite, "plazo_maximo_meses": 12, "tasa_compensatoria": tasa,
        "tasa_moratoria": {"tipo": "EFECTIVA", "valor": "1.5", "periodo": "MENSUAL"},
        "dia_corte": 20, "hora_corte": "18:00", "dia_pago": 26})
    assert r.status_code == 201, r.text


def test_moneda_historica_de_movimientos_y_moneda_vigente_de_la_linea(entorno_api, esc):
    ficha = esc.cliente_a1
    reloj(entorno_api, 2026, 9, 15, 10, 0)
    h = iniciar(entorno_api, esc.admin_a.email)
    hc = iniciar(entorno_api, "cliente1@correo.pe", CLAVE)
    condicion(entorno_api, h, ficha.id_cliente, "USD", "2000.00")

    # AUD-02: cuenta USD sin ventas → la línea es USD (antes el portal asumía PEN).
    cuenta = next(c for c in entorno_api.http.get("/cliente/obligaciones", headers=hc).json()
                  if c["id_cliente"] == ficha.id_cliente)
    assert cuenta["moneda_cuenta"] == "USD" and D(cuenta["credito_disponible"]) == D("2000.00")

    producto = crear_producto(entorno_api.sesion, esc.negocio_a, uuid.uuid4().hex[:12], "100.00")
    entorno_api.sesion.commit()
    r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": uuid.uuid4().hex}, json={
        "id_cliente": ficha.id_cliente, "items": [{"id_producto": producto.id_producto, "cantidad": "1.00"}],
        "modalidad": "UNICO", "numero_cuotas": None})
    assert r.status_code == 201, r.text
    venta = r.json()
    assert venta["moneda"] == "USD"
    obligacion = entorno_api.http.get(f"/negocio/clientes/{ficha.id_cliente}/obligaciones", headers=h).json()["obligaciones"][0]
    pago = entorno_api.http.post(f"/negocio/obligaciones/{obligacion['id_obligacion']}/pagos", headers=h,
                                 json={"monto_entregado": obligacion["total_exigible"]})
    assert pago.status_code == 201, pago.text

    # Sin deuda pendiente, la cuenta pasa a PEN.
    condicion(entorno_api, h, ficha.id_cliente, "PEN", "3000.00")
    for ruta, cabecera in ((f"/negocio/clientes/{ficha.id_cliente}/movimientos", h), ("/cliente/movimientos", hc)):
        movs = [m for m in entorno_api.http.get(ruta, headers=cabecera).json() if m["id_cliente"] == ficha.id_cliente]
        assert {m["tipo_movimiento"] for m in movs} >= {"VENTA", "PAGO"}
        assert {m["moneda"] for m in movs} == {"USD"}, movs           # AUD-01: no se reinterpreta como PEN
        assert D(next(m["monto"] for m in movs if m["tipo_movimiento"] == "VENTA")) == D("100.00")
    cuenta = next(c for c in entorno_api.http.get("/cliente/obligaciones", headers=hc).json()
                  if c["id_cliente"] == ficha.id_cliente)
    assert cuenta["moneda_cuenta"] == "PEN" and D(cuenta["credito_disponible"]) == D("3000.00")
    assert entorno_api.http.get(f"/negocio/clientes/{ficha.id_cliente}/obligaciones",
                                headers=h).json()["moneda_cuenta"] == "PEN"


def test_exigible_a_la_fecha_separa_las_cuotas_futuras(entorno_api, esc):
    caso = CASOS_CUOTAS["TEA-01"]
    _, h, obligaciones = crear_venta(entorno_api, esc, caso, modalidad="CUOTAS")
    primera = sorted(obligaciones, key=lambda o: o["fecha_vencimiento"])[0]
    venc = datetime.fromisoformat(primera["fecha_vencimiento"])
    reloj(entorno_api, venc.year, venc.month, venc.day + 3 if venc.day <= 25 else venc.day, 12, 0)
    r = entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/obligaciones", headers=h).json()
    hoy = r["fecha_liquidacion"]
    vencidas = [o for o in r["obligaciones"] if o["fecha_vencimiento"] <= hoy]
    futuras = [o for o in r["obligaciones"] if o["fecha_vencimiento"] > hoy]
    assert len(vencidas) == 1 and len(futuras) == caso["n"] - 1
    t = r["totales"]
    assert D(t["exigible_a_la_fecha"]) == sum(D(o["total_exigible"]) for o in vencidas)
    assert D(t["por_vencer"]) == sum(D(o["total_exigible"]) for o in futuras)
    assert D(t["exigible_a_la_fecha"]) + D(t["por_vencer"]) == D(t["total_exigible"])
    assert D(t["moratorio"]) > 0 and D(t["por_vencer"]) > 0


def test_listado_de_pago_ordena_las_compras_por_fecha(entorno_api, esc):
    """AUD-03 (enunciado §6): compra del 15/09 en cuotas antes que la del 16/09 en pago único, aunque esta
    venza antes. Totales y mora no cambian por el orden."""
    ficha = esc.cliente_a1
    reloj(entorno_api, 2026, 9, 15, 10, 0)
    h = iniciar(entorno_api, esc.admin_a.email)
    condicion(entorno_api, h, ficha.id_cliente, "PEN", "5000.00")
    producto = crear_producto(entorno_api.sesion, esc.negocio_a, uuid.uuid4().hex[:12], "1000.00")
    entorno_api.sesion.commit()

    def vender(modalidad, n):
        r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": uuid.uuid4().hex}, json={
            "id_cliente": ficha.id_cliente, "items": [{"id_producto": producto.id_producto, "cantidad": "1.00"}],
            "modalidad": modalidad, "numero_cuotas": n})
        assert r.status_code == 201, r.text
        return r.json()["id_venta"]
    venta_a = vender("CUOTAS", 3)
    reloj(entorno_api, 2026, 9, 16, 10, 0)
    venta_b = vender("UNICO", None)
    reloj(entorno_api, 2026, 10, 21, 9, 0)
    assert entorno_api.http.post("/negocio/cortes", headers=h).status_code == 200
    estados = entorno_api.http.get(f"/negocio/clientes/{ficha.id_cliente}/estados-cuenta", headers=h).json()
    octubre = next(e for e in estados if e["fecha_pago"] == "2026-10-26")
    detalle = entorno_api.http.get(f"/negocio/estados-cuenta/{octubre['id_estado_cuenta']}", headers=h).json()
    assert [d["id_venta"] for d in detalle["detalles"]] == [venta_a, venta_b]
    assert [d["orden"] for d in detalle["detalles"]] == [1, 2]
    assert D(detalle["total_pagar"]) == sum(D(d["total"]) for d in detalle["detalles"])
    assert D(next(d for d in detalle["detalles"] if d["id_venta"] == venta_b)["interes_moratorio"]) > 0


def test_cronograma_y_obligaciones_muestran_el_mismo_estado_sin_ejecutar_cortes(entorno_api, esc):
    """AUD-04: una cuota impaga vencida figura VENCIDA en el cronograma (negocio y cliente) igual que en
    obligaciones, sin depender del generador de cortes y sin escribir sobre el cronograma."""
    from app.db.modelos import ObligacionPago
    caso = CASOS_CUOTAS["TEA-01"]
    venta, h, obligaciones = crear_venta(entorno_api, esc, caso, modalidad="CUOTAS")
    primera = sorted(obligaciones, key=lambda o: o["fecha_vencimiento"])[0]
    venc = datetime.fromisoformat(primera["fecha_vencimiento"])
    reloj(entorno_api, venc.year, venc.month, min(venc.day + 5, 28), 12, 0)
    hc = iniciar(entorno_api, "cliente1@correo.pe", CLAVE)
    oblig = {o["numero_cuota"]: o["estado"] for o in entorno_api.http.get(
        f"/negocio/clientes/{esc.cliente_a1.id_cliente}/obligaciones", headers=h).json()["obligaciones"]}
    for ruta, cab in ((f"/negocio/ventas/{venta['id_venta']}", h), (f"/cliente/ventas/{venta['id_venta']}", hc)):
        crono = {c["numero_cuota"]: c["estado"] for c in entorno_api.http.get(ruta, headers=cab).json()["obligaciones"]}
        assert crono[1] == "VENCIDA" and crono[2] == "PENDIENTE", (ruta, crono)
        assert all(crono[k] == v for k, v in oblig.items()), (crono, oblig)
    listado = entorno_api.http.get("/negocio/ventas", headers=h).json()
    assert next(c for c in listado[0]["obligaciones"] if c["numero_cuota"] == 1)["estado"] == "VENCIDA"
    s = entorno_api.sesion
    s.expire_all()
    assert s.get(ObligacionPago, primera["id_obligacion"]).estado == "PENDIENTE"   # consulta, no escritura
