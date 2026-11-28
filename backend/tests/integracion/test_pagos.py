"""T2, Fase 2B-3: liquidación, pagos totales, atomicidad y aislamiento."""

import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal as D

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.modelos import Auditoria, MovimientoCuenta, Negocio, ObligacionPago, Pago, Venta
from app.finanzas.errores import DatoFinancieroInvalido
from app.servicios import pagos as servicio_pagos
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO
from .api_datos import CLAVE, poblar
from .api_util import auditoria, iniciar, ultimo_id_auditoria
from .datos import crear_cliente, crear_condicion, crear_producto
from .test_gestion_auditoria_codex import _en_paralelo, _usuario_real, api_real
from .test_gestion_clientes_condiciones import TEA_01

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def crear_venta(entorno, esc, caso=None, *, ficha=None, negocio=None, email=None, modalidad="UNICO", dia_corte=30):
    caso = caso or CASOS_PAGO_UNICO["TEA-02"]
    ficha, negocio = ficha or esc.cliente_a1, negocio or esc.negocio_a
    crear_condicion(entorno.sesion, ficha, limite=caso["limite"], tasa=caso["tasa"], mora=caso["mora"],
                    dia_corte=dia_corte)
    producto = crear_producto(entorno.sesion, negocio, uuid.uuid4().hex[:12], str(caso["monto"]))
    entorno.sesion.commit()
    entorno.app.state.reloj = RelojFijo(a_instante(caso["compra"], negocio.zona_horaria))
    h = iniciar(entorno, email or esc.admin_a.email)
    datos = {"id_cliente": ficha.id_cliente, "items": [{"id_producto": producto.id_producto, "cantidad": "1.00"}],
             "modalidad": modalidad, "numero_cuotas": caso["n"] if modalidad == "CUOTAS" else None}
    r = entorno.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": uuid.uuid4().hex}, json=datos)
    assert r.status_code == 201, r.text
    lista = entorno.http.get(f"/negocio/clientes/{ficha.id_cliente}/obligaciones", headers=h)
    assert lista.status_code == 200, lista.text
    return r.json(), h, lista.json()["obligaciones"]


@pytest.fixture
def venta_mora(entorno_api, esc):
    venta, h, obligaciones = crear_venta(entorno_api, esc)
    # 16/10 UTC todavía es 15/10 en Lima: el navegador no proporciona esta fecha.
    entorno_api.app.state.reloj = RelojFijo(datetime(2026, 10, 16, 0, 30, tzinfo=timezone.utc))
    return venta, h, obligaciones[0]


def pagar(entorno, h, obligacion, monto, **campos):
    return entorno.http.post(f"/negocio/obligaciones/{obligacion['id_obligacion']}/pagos", headers=h,
                             json={"monto_entregado": str(monto), **campos})


def foto(entorno, id_cliente):
    """Comprueba datos y estados, además del número de filas; excluye la auditoría de rechazo."""
    s = entorno.sesion
    s.expire_all()
    consultas = (
        select(Pago.id_pago, Pago.id_obligacion, Pago.monto_pagado, Pago.excedente).where(Pago.id_cliente == id_cliente)
        .order_by(Pago.id_pago),
        select(MovimientoCuenta.id_movimiento, MovimientoCuenta.tipo_movimiento, MovimientoCuenta.monto,
               MovimientoCuenta.saldo_resultante).where(MovimientoCuenta.id_cliente == id_cliente)
        .order_by(MovimientoCuenta.id_movimiento),
        select(ObligacionPago.id_obligacion, ObligacionPago.estado, ObligacionPago.dias_mora,
               ObligacionPago.interes_moratorio, ObligacionPago.saldo_inicial, ObligacionPago.amortizacion,
               ObligacionPago.interes_compensatorio, ObligacionPago.saldo_pendiente)
        .where(ObligacionPago.id_cliente == id_cliente).order_by(ObligacionPago.id_obligacion),
        select(Venta.id_venta, Venta.estado).where(Venta.id_cliente == id_cliente).order_by(Venta.id_venta),
    )
    return tuple(tuple(s.execute(consulta).all()) for consulta in consultas)


def test_tea02_liquidacion_pago_y_persistencia(entorno_api, esc, venta_mora):
    venta, h, obligacion = venta_mora
    caso = CASOS_PAGO_UNICO["TEA-02"]
    url = f"/negocio/clientes/{esc.cliente_a1.id_cliente}/obligaciones"
    antes = foto(entorno_api, esc.cliente_a1.id_cliente)
    listado = entorno_api.http.get(url, headers=h).json()
    o = listado["obligaciones"][0]
    assert o["vencida"] and o["estado"] == "VENCIDA" and o["dias_mora"] == 10
    assert D(o["interes_moratorio"]) == caso["mora_esperada"] == D("7.57")
    assert D(o["total_exigible"]) == caso["total"] == D("1528.33")
    assert listado["fecha_liquidacion"] == caso["pago_real"].isoformat()
    assert {k: D(v) for k, v in listado["totales"].items()} == {
        "capital": D("1500.00"), "compensatorio": D("20.76"), "moratorio": D("7.57"),
        "total_exigible": D("1528.33"), "exigible_a_la_fecha": D("1528.33"), "por_vencer": D("0.00")}
    detalle = entorno_api.http.get(f"/negocio/obligaciones/{o['id_obligacion']}", headers=h)
    assert detalle.status_code == 200 and detalle.json() == o
    assert foto(entorno_api, esc.cliente_a1.id_cliente) == antes  # GET no persiste VENCIDA ni mora
    assert entorno_api.http.get(url, headers=h, params={"estado": "PENDIENTE"}).json()["obligaciones"] == []
    assert entorno_api.http.get(url, headers=h, params={"estado": "VENCIDA"}).json()["obligaciones"] == [o]
    r = pagar(entorno_api, h, obligacion, "1530.00")
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["medio_pago"] == "EFECTIVO" and p["dias_mora"] == 10
    assert tuple(D(p[c]) for c in ("monto_interes_moratorio", "monto_interes_compensatorio", "monto_capital")) == (
        D("7.57"), D("20.76"), D("1500.00"))
    assert D(p["monto_pagado"]) == D("1530.00") and D(p["excedente"]) == D("1.67")
    assert D(p["total_exigible"]) == D("1528.33")
    assert p["estado_obligacion"] == "PAGADA" and p["estado_venta"] == "CANCELADA"
    assert D(venta["credito_utilizado"]) - D(p["credito_utilizado"]) == D("1500.00")
    assert D(p["credito_disponible"]) == D(caso["limite"])
    assert datetime.fromisoformat(p["fecha_pago"].replace("Z", "+00:00")) == entorno_api.app.state.reloj.ahora()
    s = entorno_api.sesion
    s.expire_all()
    guardada = s.get(ObligacionPago, obligacion["id_obligacion"])
    assert (guardada.estado, guardada.dias_mora, guardada.interes_moratorio) == ("PAGADA", 10, D("7.57"))
    assert (guardada.saldo_inicial, guardada.amortizacion, guardada.interes_compensatorio,
            guardada.saldo_pendiente) == (D("1500.00"), D("1500.00"), D("20.76"), D("0.00"))
    assert s.get(Venta, venta["id_venta"]).estado == "CANCELADA"
    pago = s.get(Pago, p["id_pago"])
    assert pago.monto_pagado == pago.monto_interes_moratorio + pago.monto_interes_compensatorio + pago.monto_capital + pago.excedente
    movimientos = s.scalars(select(MovimientoCuenta).where(MovimientoCuenta.id_cliente == esc.cliente_a1.id_cliente)
                             .order_by(MovimientoCuenta.id_movimiento)).all()
    assert [(m.tipo_movimiento, m.monto, m.saldo_resultante) for m in movimientos] == [
        ("VENTA", D("1500.00"), D("1500.00")), ("INTERES_COMP", D("20.76"), D("1520.76")),
        ("INTERES_MORA", D("7.57"), D("1528.33")), ("PAGO", D("1528.33"), D("0.00"))]
    assert movimientos[-2].id_venta == venta["id_venta"] and movimientos[-2].id_pago is None
    assert movimientos[-1].id_pago == pago.id_pago and movimientos[-1].id_venta is None
    eventos = auditoria(entorno_api, accion="PAGO", id_registro=pago.id_pago)
    assert len(eventos) == 1
    a = eventos[0]
    assert a.entidad == "pago" and a.id_negocio == esc.negocio_a.id_negocio
    assert a.detalle == {
        "id_obligacion": o["id_obligacion"], "id_venta": venta["id_venta"], "id_cliente": esc.cliente_a1.id_cliente,
        "fecha_pago_real": "2026-10-15", "dias_mora": 10, "interes_moratorio": "7.57",
        "interes_compensatorio": "20.76", "capital": "1500.00", "total_exigible": "1528.33",
        "monto_entregado": "1530.00", "excedente": "1.67", "medio_pago": "EFECTIVO"}
    assert entorno_api.http.get(url, headers=h).json()["obligaciones"] == []
    pagadas = entorno_api.http.get(url, headers=h, params={"estado": "PAGADA"}).json()
    assert all(D(v) == 0 for v in pagadas["totales"].values())
    pagada = pagadas["obligaciones"][0]
    assert (pagada["dias_mora"], D(pagada["interes_moratorio"]), D(pagada["total_exigible"])) == (10, D("7.57"), 0)
    assert pagada["pago"]["id_pago"] == p["id_pago"]
    entorno_api.app.state.reloj = RelojFijo(a_instante(datetime(2027, 1, 1, 10)))
    assert entorno_api.http.get(url, headers=h, params={"estado": "PAGADA"}).json()["obligaciones"] == [pagada]
    historial = entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/pagos", headers=h)
    assert historial.status_code == 200 and len(historial.json()) == 1
    assert historial.json()[0]["id_pago"] == p["id_pago"]
    assert historial.json()[0]["id_venta"] == venta["id_venta"] and historial.json()[0]["numero_cuota"] == 1


def test_pago_parcial_solo_persiste_auditoria(entorno_api, esc, venta_mora):
    _, h, obligacion = venta_mora
    antes, marca = foto(entorno_api, esc.cliente_a1.id_cliente), ultimo_id_auditoria(entorno_api)
    r = pagar(entorno_api, h, obligacion, "1528.32")
    assert r.status_code == 409 and r.json()["error"]["codigo"] == "PAGO_RECHAZADO"
    assert "PAGO_PARCIAL" in r.json()["error"]["mensaje"]
    assert "1528.33" in r.json()["error"]["mensaje"] and "1528.32" in r.json()["error"]["mensaje"]
    assert foto(entorno_api, esc.cliente_a1.id_cliente) == antes
    eventos = [a for a in auditoria(entorno_api, accion="PAGO_RECHAZADO") if a.id_auditoria > marca]
    assert len(eventos) == 1
    a = eventos[0]
    assert a.entidad == "pago" and a.id_registro is None and a.id_negocio == esc.negocio_a.id_negocio
    assert a.detalle == {"motivo": "PAGO_PARCIAL", "id_obligacion": obligacion["id_obligacion"],
                         "id_cliente": esc.cliente_a1.id_cliente, "total_exigible": "1528.33",
                         "monto_entregado": "1528.32"}


@pytest.mark.parametrize("dia", [1, 5])
def test_pago_exacto_sin_mora(entorno_api, esc, dia):
    _, h, obligaciones = crear_venta(entorno_api, esc)
    entorno_api.app.state.reloj = RelojFijo(a_instante(datetime(2026, 10, dia, 12)))
    r = pagar(entorno_api, h, obligaciones[0], "1520.76", medio_pago="TRANSFERENCIA")
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["dias_mora"] == 0 and p["medio_pago"] == "TRANSFERENCIA"
    assert D(p["monto_interes_moratorio"]) == D(p["excedente"]) == 0
    s = entorno_api.sesion
    s.expire_all()
    o = s.get(ObligacionPago, obligaciones[0]["id_obligacion"])
    assert o.dias_mora == 0 and o.interes_moratorio == D("0.00")
    movimientos = s.scalars(select(MovimientoCuenta).where(MovimientoCuenta.id_cliente == esc.cliente_a1.id_cliente)
                             .order_by(MovimientoCuenta.id_movimiento)).all()
    assert [m.tipo_movimiento for m in movimientos] == ["VENTA", "INTERES_COMP", "PAGO"]
    assert movimientos[-1].monto == D("1520.76") and movimientos[-1].saldo_resultante == 0


@pytest.mark.parametrize(("dia", "vencida", "dias", "estado"), [(5, False, 0, "PENDIENTE"), (6, True, 1, "VENCIDA")])
def test_listado_vencida_solo_despues_del_vencimiento(entorno_api, esc, dia, vencida, dias, estado):
    """La mora se cuenta después del vencimiento (P08): el mismo día del vencimiento no está vencida."""
    cliente, h, obligaciones = crear_venta(entorno_api, esc)
    assert obligaciones[0]["fecha_vencimiento"] == "2026-10-05"
    entorno_api.app.state.reloj = RelojFijo(a_instante(datetime(2026, 10, dia, 12)))
    r = entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/obligaciones", headers=h)
    assert r.status_code == 200, r.text
    o = r.json()["obligaciones"][0]
    assert (o["vencida"], o["dias_mora"], o["estado"]) == (vencida, dias, estado)


@pytest.mark.parametrize("orden", [(1, 2, 3, 4, 5, 6), (2, 1, 3, 4, 5, 6)])
def test_cuotas_credito_orden_y_cancelacion_final(entorno_api, esc, orden):
    caso = CASOS_CUOTAS["TEA-01"]
    venta, h, obligaciones = crear_venta(entorno_api, esc, caso, modalidad="CUOTAS")
    assert [o["numero_cuota"] for o in obligaciones] == list(range(1, 7))
    assert [o["fecha_vencimiento"] for o in obligaciones] == sorted(o["fecha_vencimiento"] for o in obligaciones)
    usado = D(venta["credito_utilizado"])
    for posicion, numero in enumerate(orden):
        o = obligaciones[numero - 1]
        r = pagar(entorno_api, h, o, o["monto_total"])
        assert r.status_code == 201, r.text
        p = r.json()
        assert usado - D(p["credito_utilizado"]) == D(caso["filas"][numero - 1][3]) == D(o["amortizacion"])
        usado = D(p["credito_utilizado"])
        assert p["estado_venta"] == ("CANCELADA" if posicion == 5 else "VIGENTE")
        assert p["estado_obligacion"] == "PAGADA" and p["dias_mora"] == 0
    assert usado == 0
    historial = entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/pagos", headers=h).json()
    assert [p["numero_cuota"] for p in historial] == list(orden)
    assert [p["fecha_pago"] for p in historial] == sorted(p["fecha_pago"] for p in historial)


def test_mora_de_la_version_de_la_venta_y_limite_vigente(entorno_api, esc, venta_mora):
    _, h, o = venta_mora
    nueva = {**TEA_01, "limite_credito": "6000.00",
             "tasa_moratoria": {"tipo": "EFECTIVA", "valor": "20", "periodo": "MENSUAL"}}
    r = entorno_api.http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones", headers=h, json=nueva)
    assert r.status_code == 201, r.text
    detalle = entorno_api.http.get(f"/negocio/obligaciones/{o['id_obligacion']}", headers=h).json()
    assert D(detalle["interes_moratorio"]) == D("7.57")
    r = pagar(entorno_api, h, o, "1528.33")
    assert r.status_code == 201, r.text
    assert D(r.json()["monto_interes_moratorio"]) == D("7.57")
    assert D(r.json()["credito_disponible"]) == D("6000.00")


def test_doble_pago_secuencial(entorno_api, esc, venta_mora):
    _, h, o = venta_mora
    assert pagar(entorno_api, h, o, "1530.00").status_code == 201
    antes, marca = foto(entorno_api, esc.cliente_a1.id_cliente), ultimo_id_auditoria(entorno_api)
    r = pagar(entorno_api, h, o, "1530.00")
    assert r.status_code == 409 and r.json()["error"]["codigo"] == "PAGO_RECHAZADO"
    assert r.json()["error"]["mensaje"] == "OBLIGACION_YA_PAGADA"
    assert foto(entorno_api, esc.cliente_a1.id_cliente) == antes
    eventos = [a for a in auditoria(entorno_api, accion="PAGO_RECHAZADO") if a.id_auditoria > marca]
    assert len(eventos) == 1 and eventos[0].detalle == {
        "motivo": "OBLIGACION_YA_PAGADA", "id_obligacion": o["id_obligacion"],
        "id_cliente": esc.cliente_a1.id_cliente, "monto_entregado": "1530.00"}


def test_fallo_de_auditoria_revierte_todo_el_pago(entorno_api, esc, venta_mora, monkeypatch):
    _, h, o = venta_mora
    antes, marca = foto(entorno_api, esc.cliente_a1.id_cliente), ultimo_id_auditoria(entorno_api)

    def fallar(*args, **kwargs):
        raise RuntimeError("fallo simulado tras el pago, la obligación y los movimientos")

    with monkeypatch.context() as parche:
        parche.setattr(servicio_pagos, "registrar", fallar)
        assert pagar(entorno_api, h, o, "1530.00").status_code == 500
    assert foto(entorno_api, esc.cliente_a1.id_cliente) == antes
    assert ultimo_id_auditoria(entorno_api) == marca
    assert pagar(entorno_api, h, o, "1530.00").status_code == 201


def test_dato_financiero_invalido_responde_422(entorno_api, esc, venta_mora, monkeypatch):
    _, h, o = venta_mora
    antes = foto(entorno_api, esc.cliente_a1.id_cliente)

    def fallar(*args, **kwargs):
        raise DatoFinancieroInvalido("dato inválido del motor")

    monkeypatch.setattr(servicio_pagos, "liquidar_obligacion", fallar)
    r = pagar(entorno_api, h, o, "1530.00")
    assert (r.status_code, r.json()["error"]["codigo"]) == (422, "DATO_FINANCIERO_INVALIDO")
    assert foto(entorno_api, esc.cliente_a1.id_cliente) == antes


@pytest.mark.parametrize("datos", [
    {"monto_entregado": "1528.331"}, {"monto_entregado": "0"}, {"monto_entregado": "-1"},
    {"monto_entregado": "1530.00", "fecha_pago_real": "2026-10-05"},
    {"monto_entregado": "1530.00", "medio_pago": ""},
    {"monto_entregado": "1530.00", "medio_pago": "a"},
    {"monto_entregado": "1530.00", "medio_pago": "A" * 21},
    {"monto_entregado": "1530.00", "medio_pago": "TARJETA 1"},
    {"monto_entregado": "1530.00", "medio_pago": None},
])
def test_validacion_422(entorno_api, esc, venta_mora, datos):
    _, h, o = venta_mora
    antes = foto(entorno_api, esc.cliente_a1.id_cliente)
    r = entorno_api.http.post(f"/negocio/obligaciones/{o['id_obligacion']}/pagos", headers=h, json=datos)
    assert r.status_code == 422, r.text
    assert foto(entorno_api, esc.cliente_a1.id_cliente) == antes


def test_aislamiento_negocio_y_perfiles(entorno_api, esc, venta_mora):
    _, h, o = venta_mora
    hb = iniciar(entorno_api, esc.admin_b.email)
    marca = ultimo_id_auditoria(entorno_api)
    antes = foto(entorno_api, esc.cliente_a1.id_cliente)
    urls = [f"/negocio/obligaciones/{o['id_obligacion']}",
            f"/negocio/clientes/{esc.cliente_a1.id_cliente}/obligaciones",
            f"/negocio/clientes/{esc.cliente_a1.id_cliente}/pagos"]
    for url in urls:
        assert entorno_api.http.get(url, headers=hb).status_code == 404
    assert pagar(entorno_api, hb, o, "1530.00").status_code == 404
    eventos = [a for a in auditoria(entorno_api, accion="ACCESO_DENEGADO") if a.id_auditoria > marca]
    assert len(eventos) == 4 and {a.detalle["motivo"] for a in eventos} == {"RECURSO_DE_OTRO_NEGOCIO"}
    assert foto(entorno_api, esc.cliente_a1.id_cliente) == antes
    for email in ("cliente1@correo.pe", esc.plataforma.email):
        hp = iniciar(entorno_api, email)
        assert pagar(entorno_api, hp, o, "1530.00").status_code == 403
        for url in urls:
            assert entorno_api.http.get(url, headers=hp).status_code == 403
    hp = iniciar(entorno_api, esc.plataforma.email)
    assert entorno_api.http.get("/cliente/obligaciones", headers=hp).status_code == 403
    assert entorno_api.http.get("/cliente/pagos", headers=hp).status_code == 403
    assert entorno_api.http.get("/negocio/obligaciones/9223372036854775807", headers=h).status_code == 404
    assert entorno_api.http.get(urls[1], headers=h, params={"estado": "OTRA"}).status_code == 422


def test_portal_solo_datos_propios_y_filtro_negocio(entorno_api, esc, venta_mora):
    _, h, o = venta_mora
    hc = iniciar(entorno_api, "cliente1@correo.pe")
    listado = entorno_api.http.get("/cliente/obligaciones", headers=hc)
    assert listado.status_code == 200
    cuentas = listado.json()
    assert len(cuentas) == 1 and cuentas[0]["id_cliente"] == esc.cliente_a1.id_cliente
    assert cuentas[0]["id_negocio"] == esc.negocio_a.id_negocio
    assert cuentas[0]["nombre_comercial"] == esc.negocio_a.nombre_comercial
    assert cuentas[0] == entorno_api.http.get(
        f"/negocio/clientes/{esc.cliente_a1.id_cliente}/obligaciones", headers=h).json()
    ajeno = iniciar(entorno_api, "cliente2@correo.pe")
    sin_deuda = entorno_api.http.get("/cliente/obligaciones", headers=ajeno).json()[0]
    assert sin_deuda["obligaciones"] == [] and sin_deuda["credito_disponible"] is None
    assert entorno_api.http.get("/cliente/pagos", headers=ajeno).json() == []
    assert pagar(entorno_api, h, o, "1530.00").status_code == 201
    historial = entorno_api.http.get("/cliente/pagos", headers=hc).json()
    assert len(historial) == 1 and historial[0]["id_obligacion"] == o["id_obligacion"]
    assert historial == entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/pagos", headers=h).json()
    assert entorno_api.http.get("/cliente/pagos", headers=ajeno).json() == []
    assert entorno_api.http.get("/cliente/obligaciones", headers=hc).json()[0]["obligaciones"] == []
    pagadas = entorno_api.http.get("/cliente/obligaciones", headers=hc, params={"estado": "PAGADA"}).json()
    assert pagadas[0]["obligaciones"][0]["pago"]["id_pago"] == historial[0]["id_pago"]
    for url in ("/cliente/obligaciones", "/cliente/pagos"):
        assert entorno_api.http.get(url, headers=hc, params={"id_negocio": esc.negocio_b.id_negocio}).status_code == 404
        assert entorno_api.http.get(url, headers=hc, params={"id_negocio": esc.negocio_a.id_negocio}).status_code == 200


def test_portal_varios_negocios(entorno_api, esc):
    _, ha, oa = crear_venta(entorno_api, esc, ficha=esc.multi_a)
    _, hb, ob = crear_venta(entorno_api, esc, ficha=esc.multi_b, negocio=esc.negocio_b, email=esc.admin_b.email)
    hc = iniciar(entorno_api, "multi@correo.pe")
    cuentas = entorno_api.http.get("/cliente/obligaciones", headers=hc).json()
    assert {c["id_negocio"] for c in cuentas} == {esc.negocio_a.id_negocio, esc.negocio_b.id_negocio}
    assert {c["nombre_comercial"] for c in cuentas} == {esc.negocio_a.nombre_comercial, esc.negocio_b.nombre_comercial}
    assert {o["id_obligacion"] for c in cuentas for o in c["obligaciones"]} == {oa[0]["id_obligacion"], ob[0]["id_obligacion"]}
    entorno_api.app.state.reloj = RelojFijo(a_instante(datetime(2026, 10, 5, 12)))
    assert pagar(entorno_api, hb, ob[0], "1520.76").status_code == 201
    entorno_api.app.state.reloj = RelojFijo(a_instante(datetime(2026, 10, 5, 13)))
    assert pagar(entorno_api, ha, oa[0], "1520.76").status_code == 201
    historial = entorno_api.http.get("/cliente/pagos", headers=hc).json()
    assert [p["id_negocio"] for p in historial] == [esc.negocio_b.id_negocio, esc.negocio_a.id_negocio]
    for negocio in (esc.negocio_a, esc.negocio_b):
        filtrado = entorno_api.http.get("/cliente/obligaciones", headers=hc,
                                        params={"id_negocio": negocio.id_negocio, "estado": "PAGADA"}).json()
        assert len(filtrado) == 1 and filtrado[0]["id_negocio"] == negocio.id_negocio
        pagos = entorno_api.http.get("/cliente/pagos", headers=hc, params={"id_negocio": negocio.id_negocio}).json()
        assert len(pagos) == 1 and pagos[0]["id_negocio"] == negocio.id_negocio
    assert entorno_api.http.get("/cliente/pagos", headers=hc, params={"id_negocio": 2**63 - 1}).status_code == 404


@pytest.mark.parametrize("misma_obligacion", [True, False])
def test_pagos_concurrentes_con_commits_reales(api_real, motor, monkeypatch, misma_obligacion):
    id_usuario, email = _usuario_real(motor, "NEGOCIO")
    caso = CASOS_CUOTAS["TEA-01"]
    with Session(motor) as s, s.begin():
        negocio = Negocio(id_usuario_admin=id_usuario, nombre_comercial="Pagos concurrentes",
                          ruc=str(uuid.uuid4().int)[:11], rubro="Bodega", representante="Prueba")
        s.add(negocio)
        s.flush()
        ficha = crear_cliente(s, negocio)
        crear_condicion(s, ficha, limite=caso["limite"], tasa=caso["tasa"], mora=caso["mora"])
        producto = crear_producto(s, negocio, "PAGO_CONC", str(caso["monto"]))
        id_cliente, id_negocio, id_producto = ficha.id_cliente, negocio.id_negocio, producto.id_producto
    login = api_real.post("/auth/login", json={"email": email, "password": CLAVE})
    assert login.status_code == 200, login.text
    h = {"Authorization": "Bearer " + login.json()["access_token"]}
    api_real.app.state.reloj = RelojFijo(a_instante(caso["compra"]))
    r = api_real.post("/negocio/ventas", headers={**h, "Idempotency-Key": "pago-concurrente"}, json={
        "id_cliente": id_cliente, "items": [{"id_producto": id_producto, "cantidad": "1.00"}],
        "modalidad": "CUOTAS", "numero_cuotas": caso["n"]})
    assert r.status_code == 201, r.text
    id_venta = r.json()["id_venta"]
    obligaciones = api_real.get(f"/negocio/clientes/{id_cliente}/obligaciones", headers=h).json()["obligaciones"]
    original = servicio_pagos.obtener_propia
    barrera = threading.Barrier(2)

    def sincronizar(*args, **kwargs):
        obligacion = original(*args, **kwargs)
        barrera.wait(timeout=15)  # ambas peticiones leyeron PENDIENTE antes de bloquear
        return obligacion

    monkeypatch.setattr(servicio_pagos, "obtener_propia", sincronizar)
    objetivos = (obligaciones[0], obligaciones[0] if misma_obligacion else obligaciones[1])
    respuestas = _en_paralelo(*(lambda o=o: api_real.post(
        f"/negocio/obligaciones/{o['id_obligacion']}/pagos", headers=h,
        json={"monto_entregado": o["monto_total"]}) for o in objetivos))
    assert all(r is not None for r in respuestas)
    assert sorted(r.status_code for r in respuestas) == ([201, 409] if misma_obligacion else [201, 201]), [r.text for r in respuestas]
    if misma_obligacion:
        rechazo = next(r for r in respuestas if r.status_code == 409).json()["error"]
        assert rechazo["codigo"] == "PAGO_RECHAZADO" and rechazo["mensaje"] == "OBLIGACION_YA_PAGADA"
    esperados = 1 if misma_obligacion else 2
    with Session(motor) as s:
        assert s.scalar(select(func.count()).select_from(Pago).where(Pago.id_cliente == id_cliente)) == esperados
        assert s.scalar(select(func.count()).select_from(ObligacionPago).where(
            ObligacionPago.id_cliente == id_cliente, ObligacionPago.estado == "PAGADA")) == esperados
        assert s.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.id_negocio == id_negocio, Auditoria.accion == "PAGO")) == esperados
        assert s.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.id_negocio == id_negocio, Auditoria.accion == "PAGO_RECHAZADO")) == (1 if misma_obligacion else 0)
        movimientos = s.scalars(select(MovimientoCuenta).where(MovimientoCuenta.id_cliente == id_cliente)
                                 .order_by(MovimientoCuenta.id_movimiento)).all()
        assert [m.tipo_movimiento for m in movimientos] == ["VENTA", "INTERES_COMP"] + ["PAGO"] * esperados
        saldo_venta = D(caso["total_cuotas"])
        assert [m.saldo_resultante for m in movimientos[2:]] == [
            saldo_venta - D(caso["cuota"]) * i for i in range(1, esperados + 1)]
        capital_pagado = sum((p.monto_capital for p in s.scalars(select(Pago).where(Pago.id_cliente == id_cliente))), D("0.00"))
        assert servicio_pagos.ventas.credito_utilizado(s, id_negocio, id_cliente) == caso["capital_gracia"] - capital_pagado
        assert s.get(Venta, id_venta).estado == "VIGENTE"


def test_credito_agregado_coincide_con_cada_cliente_y_respeta_aislamiento(entorno_api, esc):
    """Regresión RNF-05: la pantalla Clientes usa una sola consulta con la misma regla de crédito."""
    _, h, obligaciones = crear_venta(entorno_api, esc)
    entorno_api.app.state.reloj = RelojFijo(a_instante(datetime(2026, 10, 1, 12)))
    assert pagar(entorno_api, h, obligaciones[0], "1520.76").status_code == 201
    crear_venta(entorno_api, esc, CASOS_CUOTAS["TEA-01"], ficha=esc.cliente_a2, modalidad="CUOTAS")
    lista = entorno_api.http.get("/negocio/clientes/credito", headers=h)
    assert lista.status_code == 200, lista.text
    filas = {f["id_cliente"]: f for f in lista.json()}
    propios = entorno_api.http.get("/negocio/clientes", headers=h).json()
    assert set(filas) == {c["id_cliente"] for c in propios}
    con_condicion = 0
    for c in propios:
        uno = entorno_api.http.get(f"/negocio/clientes/{c['id_cliente']}/obligaciones", headers=h).json()
        assert D(filas[c["id_cliente"]]["credito_utilizado"]) == D(uno["credito_utilizado"])
        disponible, esperado = filas[c["id_cliente"]]["credito_disponible"], uno["credito_disponible"]
        assert (disponible is None and esperado is None) or D(disponible) == D(esperado)
        con_condicion += filas[c["id_cliente"]]["moneda"] is not None
    assert con_condicion == 2 and any(f["moneda"] is None for f in filas.values())
    assert D(filas[esc.cliente_a2.id_cliente]["credito_utilizado"]) > 0
    assert D(filas[esc.cliente_a1.id_cliente]["credito_utilizado"]) == 0
    otro = iniciar(entorno_api, esc.admin_b.email)
    ajenos = {f["id_cliente"] for f in entorno_api.http.get("/negocio/clientes/credito", headers=otro).json()}
    assert ajenos.isdisjoint(filas)
    cliente = iniciar(entorno_api, "multi@correo.pe")
    assert entorno_api.http.get("/negocio/clientes/credito", headers=cliente).status_code == 403
    assert entorno_api.http.get("/negocio/clientes/credito").status_code == 401
