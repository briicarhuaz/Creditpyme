"""T1, Fase 2B-3: ventas reales, valores del Hito 1, aislamiento y concurrencia."""

import threading
import uuid
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal as D

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.modelos import Auditoria, CondicionCredito, DetalleVenta, MovimientoCuenta, Negocio, ObligacionPago, Venta
from app.finanzas import Tasa, tasa_porcentual
from app.servicios import ventas as servicio_ventas
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO, CASOS_RECHAZO_LIMITE
from .api_datos import CLAVE, poblar
from .api_util import auditoria, iniciar, ultimo_id_auditoria
from .datos import crear_cliente, crear_condicion, crear_producto
from .test_gestion_auditoria_codex import _en_paralelo, _usuario_real, api_real
from .test_gestion_clientes_condiciones import TEA_01

pytestmark = pytest.mark.integracion


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def preparar(entorno, esc, caso=None, *, precio="100.00", condicion=True):
    s = entorno.sesion
    caso = caso or CASOS_CUOTAS["TEA-01"]
    c = crear_condicion(s, esc.cliente_a1, limite=caso["limite"], tasa=caso["tasa"], mora=caso["mora"]) if condicion else None
    p = crear_producto(s, esc.negocio_a, "VENTA", precio)
    if c is not None and caso["utilizado"]:
        deuda_previa(s, esc.negocio_a.id_negocio, esc.cliente_a1.id_cliente, c.id_condicion, caso["utilizado"])
    s.commit()
    entorno.app.state.reloj = RelojFijo(a_instante(caso["compra"], "America/Lima"))
    return p, iniciar(entorno, esc.admin_a.email)


def deuda_previa(s, id_negocio, id_cliente, id_condicion, capital):
    """Obligación equivalente al CU del caso, sin intereses ni cálculos del motor."""
    v = Venta(id_negocio=id_negocio, id_cliente=id_cliente, id_condicion=id_condicion,
              modalidad_financiamiento="UNICO", num_cuotas=1, dias_gracia=0,
              monto_venta=capital, monto_financiado=capital, tasa_aplicada=D("0"),
              fecha_hora_venta=a_instante(datetime(2026, 8, 1, 10)),
              fecha_corte_ciclo=a_instante(datetime(2026, 8, 30, 23, 59)), fecha_pago_ciclo=date(2026, 9, 5))
    s.add(v)
    s.flush()
    s.add(ObligacionPago(id_negocio=id_negocio, id_cliente=id_cliente, id_venta=v.id_venta,
                         tipo_obligacion="UNICO", numero_cuota=1, fecha_vencimiento=date(2026, 9, 5),
                         saldo_inicial=capital, interes_compensatorio=D("0.00"), amortizacion=capital,
                         monto_total=capital, saldo_pendiente=D("0.00")))
    s.flush()


def cuerpo(esc, producto, modalidad="CUOTAS", n=3):
    return {"id_cliente": esc.cliente_a1.id_cliente,
            "items": [{"id_producto": producto.id_producto, "cantidad": "1.00"}],
            "modalidad": modalidad, "numero_cuotas": n if modalidad == "CUOTAS" else None}


def post(entorno, h, datos, clave="venta-1"):
    return entorno.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": clave}, json=datos)


def foto(entorno):
    s = entorno.sesion
    s.expire_all()
    return tuple(s.scalar(select(func.count()).select_from(m))
                 for m in (Venta, DetalleVenta, ObligacionPago, MovimientoCuenta))


def verificar_cargos_y_auditoria(entorno, venta, caso, intereses, cuota):
    s = entorno.sesion
    movimientos = s.scalars(select(MovimientoCuenta).where(MovimientoCuenta.id_venta == venta["id_venta"])
                             .order_by(MovimientoCuenta.id_movimiento)).all()
    assert [(m.tipo_movimiento, m.monto) for m in movimientos] == [("VENTA", caso["monto"]), ("INTERES_COMP", intereses)]
    assert [m.saldo_resultante for m in movimientos] == [caso["monto"], caso["monto"] + intereses]
    eventos = auditoria(entorno, accion="VENTA", id_registro=venta["id_venta"])
    assert len(eventos) == 1
    a = eventos[0]
    assert a.entidad == "venta" and a.id_negocio == movimientos[0].id_negocio
    assert a.detalle["id_cliente"] == venta["id_cliente"]
    assert D(a.detalle["P"]) == caso["monto"]
    assert D(a.detalle["P′"]) == D(venta["monto_financiado"])
    assert a.detalle["modalidad"] == venta["modalidad_financiamiento"]
    assert a.detalle["cuotas"] == venta["num_cuotas"]
    assert D(a.detalle["cuota_base"]) == cuota
    assert D(a.detalle["tasa_aplicada"]) == D(venta["tasa_aplicada"])
    assert a.detalle["fecha_pago_ciclo"] == venta["fecha_pago_ciclo"]


@pytest.mark.parametrize("nombre", ["TEA-01", "TEA-03", "TEA-05", "TN-01", "TN-02"])
def test_cuotas_del_hito1(entorno_api, esc, nombre):
    caso = CASOS_CUOTAS[nombre]
    p, h = preparar(entorno_api, esc, caso, precio=str(caso["monto"]))
    r = post(entorno_api, h, cuerpo(esc, p, n=caso["n"]))
    assert r.status_code == 201, r.text
    v = r.json()
    assert not v["repetida"] and v["estado"] == "VIGENTE"
    assert v["id_cliente"] == esc.cliente_a1.id_cliente and v["num_cuotas"] == caso["n"]
    assert D(v["monto_venta"]) == caso["monto"]
    assert D(v["monto_financiado"]) == caso["capital_gracia"]
    assert v["dias_gracia"] == caso["dias_gracia"]
    assert v["fecha_pago_ciclo"] == caso["pago_ciclo"].isoformat()
    assert datetime.fromisoformat(v["fecha_hora_venta"].replace("Z", "+00:00")) == a_instante(caso["compra"])
    assert v["obligaciones"][0]["fecha_vencimiento"] == caso["primer_vencimiento"].isoformat()
    # El Hito 1 publica 7 decimales porcentuales; la persistencia conserva 9.
    assert tasa_porcentual(D(v["tasa_aplicada"]) / 100) == caso["tem_pct"]
    campos = ("saldo_inicial", "interes_compensatorio", "amortizacion", "monto_total", "saldo_pendiente")
    assert len(v["obligaciones"]) == len(caso["filas"])
    for o, fila in zip(v["obligaciones"], caso["filas"]):
        assert o["numero_cuota"] == fila[0] and o["estado"] == "PENDIENTE"
        assert tuple(D(o[c]) for c in campos) == tuple(D(x) for x in fila[1:])
    assert D(v["credito_utilizado"]) == caso["utilizado"] + caso["capital_gracia"]
    assert D(v["credito_disponible"]) == D(caso["limite"]) - D(v["credito_utilizado"])
    assert v["detalles"] == [{"id_producto": p.id_producto, "cantidad": "1.00",
                               "precio_unitario": str(caso["monto"]), "subtotal": str(caso["monto"])}]
    verificar_cargos_y_auditoria(entorno_api, v, caso, caso["interes_total"], caso["cuota"])


@pytest.mark.parametrize("nombre", ["TEA-02", "TN-03"])
def test_pago_unico_del_hito1(entorno_api, esc, nombre):
    caso = CASOS_PAGO_UNICO[nombre]
    p, h = preparar(entorno_api, esc, caso, precio=str(caso["monto"]))
    r = post(entorno_api, h, cuerpo(esc, p, "UNICO"))
    assert r.status_code == 201, r.text
    v = r.json()
    assert D(v["monto_venta"]) == D(v["monto_financiado"]) == caso["monto"]
    assert v["num_cuotas"] == 1 and v["dias_gracia"] == caso["dias"]
    assert v["fecha_pago_ciclo"] == caso["vencimiento"].isoformat()
    assert v["obligaciones"] == [{"numero_cuota": 1, "fecha_vencimiento": caso["vencimiento"].isoformat(),
                                  "saldo_inicial": str(caso["monto"]), "interes_compensatorio": str(caso["interes"]),
                                  "amortizacion": str(caso["monto"]), "monto_total": str(caso["monto_vencimiento"]),
                                  "saldo_pendiente": "0.00", "estado": "PENDIENTE"}]
    assert D(v["credito_utilizado"]) == caso["utilizado"] + caso["monto"]
    assert D(v["credito_disponible"]) == D(caso["limite"]) - D(v["credito_utilizado"])
    # La tasa del plazo se contrasta con el motor, sin sustituir importes esperados del caso.
    from app.finanzas import tasa_efectiva_dias
    esperada = (tasa_efectiva_dias(caso["tasa"], caso["dias"]) * 100).quantize(D("1e-9"), rounding=ROUND_HALF_UP)
    assert D(v["tasa_aplicada"]) == esperada
    verificar_cargos_y_auditoria(entorno_api, v, caso, caso["interes"], caso["monto_vencimiento"])


def verificar_rechazo(entorno, esc, h, datos, motivo, exceso=None):
    antes, marca = foto(entorno), ultimo_id_auditoria(entorno)
    r = post(entorno, h, datos)
    assert r.status_code == 409, r.text
    assert r.json()["error"]["codigo"] == "VENTA_RECHAZADA"
    assert motivo in r.json()["error"]["mensaje"]
    assert foto(entorno) == antes
    eventos = [a for a in auditoria(entorno, accion="VENTA_RECHAZADA") if a.id_auditoria > marca]
    assert len(eventos) == 1
    a = eventos[0]
    assert a.entidad == "venta" and a.id_registro is None and a.id_negocio == esc.negocio_a.id_negocio
    assert a.detalle["motivo"] == r.json()["error"]["mensaje"]
    assert a.detalle["id_cliente"] == datos["id_cliente"]
    assert a.detalle["items"] == datos["items"]
    if exceso is not None:
        assert D(a.detalle["exceso"]) == exceso
    return a


@pytest.mark.parametrize("nombre", ["TEA-04", "TN-04"])
def test_rechazo_limite_del_hito1(entorno_api, esc, nombre):
    monto, limite, usado, disponible, exceso = CASOS_RECHAZO_LIMITE[nombre]
    base = CASOS_CUOTAS["TEA-01" if nombre == "TEA-04" else "TN-01"]
    caso = {**base, "limite": limite, "utilizado": usado}
    p, h = preparar(entorno_api, esc, caso, precio=str(monto))
    a = verificar_rechazo(entorno_api, esc, h, cuerpo(esc, p), "La operación excede", exceso)
    assert D(a.detalle["credito_disponible"]) == disponible and D(a.detalle["P"]) == monto


def test_segunda_validacion_con_capital_financiado(entorno_api, esc):
    p, h = preparar(entorno_api, esc, precio="6400.00")
    verificar_rechazo(entorno_api, esc, h, cuerpo(esc, p, n=6), "El capital financiado excede")


@pytest.mark.parametrize("situacion,motivo", [
    ("producto_inactivo", "PRODUCTO_INACTIVO"), ("producto_ajeno", "PRODUCTO_NO_DISPONIBLE"),
    ("inexistente", "PRODUCTO_NO_DISPONIBLE"), ("modalidad", "La modalidad seleccionada"),
    ("cliente_inactivo", "CLIENTE_INACTIVO"), ("sin_condicion", "SIN_CONDICION_VIGENTE"),
    ("cuota_cero", "CRONOGRAMA_INVIABLE"),
])
def test_rechazos_de_negocio(entorno_api, esc, situacion, motivo):
    caso = CASOS_CUOTAS["TEA-01"]
    if situacion == "cuota_cero":
        caso = {**caso, "tasa": Tasa.efectiva("0", "ANUAL")}
    p, h = preparar(entorno_api, esc, caso, precio="0.02" if situacion == "cuota_cero" else "100.00",
                    condicion=situacion != "sin_condicion")
    if situacion == "producto_inactivo":
        p.estado = "INACTIVO"
    elif situacion == "producto_ajeno":
        p = crear_producto(entorno_api.sesion, esc.negocio_b, "AJENO", "100.00")
    elif situacion == "modalidad":
        p.modalidad_venta = "UNICO"
    elif situacion == "cliente_inactivo":
        esc.cliente_a1.estado_cliente = "INACTIVO"
    entorno_api.sesion.commit()
    datos = cuerpo(esc, p)
    if situacion == "inexistente":
        datos["items"][0]["id_producto"] = 2**63 - 1
    verificar_rechazo(entorno_api, esc, h, datos, motivo)


def test_idempotencia_y_consultas(entorno_api, esc):
    p, h = preparar(entorno_api, esc)
    datos = cuerpo(esc, p)
    primero = post(entorno_api, h, datos)
    assert primero.status_code == 201, primero.text
    v = primero.json()
    antes, marca = foto(entorno_api), ultimo_id_auditoria(entorno_api)
    segundo = post(entorno_api, h, datos)
    assert segundo.status_code == 200
    assert segundo.json() == {**v, "repetida": True}
    assert foto(entorno_api) == antes
    assert ultimo_id_auditoria(entorno_api) == marca
    distinto = {**datos, "items": [{"id_producto": p.id_producto, "cantidad": "2.00"}]}
    r = post(entorno_api, h, distinto)
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "CLAVE_IDEMPOTENCIA_REUTILIZADA")
    assert foto(entorno_api) == antes and ultimo_id_auditoria(entorno_api) == marca
    assert entorno_api.http.get(f"/negocio/ventas/{v['id_venta']}", headers=h).json() == v
    assert entorno_api.http.get("/negocio/ventas", headers=h,
                                params={"id_cliente": datos["id_cliente"], "estado": "VIGENTE"}).json() == [v]
    assert entorno_api.http.get("/negocio/ventas", headers=h, params={"estado": "CANCELADA"}).json() == []


def test_fallo_de_auditoria_revierte_toda_la_venta(entorno_api, esc, monkeypatch):
    p, h = preparar(entorno_api, esc)
    antes, marca = foto(entorno_api), ultimo_id_auditoria(entorno_api)

    def fallar(*args, **kwargs):
        raise RuntimeError("fallo simulado después de insertar la venta y sus cargos")

    with monkeypatch.context() as parche:
        parche.setattr(servicio_ventas, "registrar", fallar)
        assert post(entorno_api, h, cuerpo(esc, p)).status_code == 500
    assert foto(entorno_api) == antes and ultimo_id_auditoria(entorno_api) == marca
    # El rollback también libera la clave para un reintento posterior.
    assert post(entorno_api, h, cuerpo(esc, p)).status_code == 201


@pytest.mark.parametrize("cambio", ["sin_clave", "clave_vacia", "clave_larga", "clave_invalida", "sin_items",
                                    "repetido", "cantidad_cero", "cantidad_negativa", "decimales", "extra",
                                    "extra_item", "sin_numero", "numero_cero", "modalidad", "id_cero"])
def test_validacion_422(entorno_api, esc, cambio):
    p, h = preparar(entorno_api, esc)
    datos = cuerpo(esc, p)
    claves = {"clave_vacia": "", "clave_larga": "a" * 65, "clave_invalida": "a b"}
    if cambio == "sin_items":
        datos["items"] = []
    elif cambio == "repetido":
        datos["items"] *= 2
    elif cambio in ("cantidad_cero", "cantidad_negativa", "decimales"):
        datos["items"][0]["cantidad"] = {"cantidad_cero": "0", "cantidad_negativa": "-1", "decimales": "1.001"}[cambio]
    elif cambio == "extra":
        datos["id_negocio"] = esc.negocio_b.id_negocio
    elif cambio == "extra_item":
        datos["items"][0]["precio_credito"] = "1"
    elif cambio == "sin_numero":
        datos["numero_cuotas"] = None
    elif cambio == "numero_cero":
        datos["numero_cuotas"] = 0
    elif cambio == "modalidad":
        datos["modalidad"] = "CONTADO"
    elif cambio == "id_cero":
        datos["id_cliente"] = 0
    antes = foto(entorno_api)
    headers = h if cambio == "sin_clave" else {**h, "Idempotency-Key": claves.get(cambio, "valida")}
    assert entorno_api.http.post("/negocio/ventas", headers=headers, json=datos).status_code == 422
    assert foto(entorno_api) == antes


def test_aislamiento_y_perfiles(entorno_api, esc):
    p, h = preparar(entorno_api, esc)
    r = post(entorno_api, h, cuerpo(esc, p))
    assert r.status_code == 201, r.text
    id_venta = r.json()["id_venta"]
    hb = iniciar(entorno_api, esc.admin_b.email)
    marca = ultimo_id_auditoria(entorno_api)
    assert entorno_api.http.get("/negocio/ventas", headers=hb).json() == []
    assert entorno_api.http.get("/negocio/ventas", headers=hb,
                                params={"id_cliente": esc.cliente_a1.id_cliente}).json() == []
    assert entorno_api.http.get(f"/negocio/ventas/{id_venta}", headers=hb).status_code == 404
    antes = foto(entorno_api)
    assert post(entorno_api, hb, cuerpo(esc, p), "ajena").status_code == 404
    assert foto(entorno_api) == antes
    eventos = [a for a in auditoria(entorno_api, accion="ACCESO_DENEGADO") if a.id_auditoria > marca]
    assert len(eventos) == 2
    assert {a.detalle["motivo"] for a in eventos} == {"RECURSO_DE_OTRO_NEGOCIO"}
    for email in ("cliente1@correo.pe", esc.plataforma.email):
        hp = iniciar(entorno_api, email)
        assert post(entorno_api, hp, cuerpo(esc, p)).status_code == 403
        assert entorno_api.http.get("/negocio/ventas", headers=hp).status_code == 403
        assert entorno_api.http.get(f"/negocio/ventas/{id_venta}", headers=hp).status_code == 403
    for valor in (0, -1, 2**63):
        assert entorno_api.http.get(f"/negocio/ventas/{valor}", headers=h).status_code == 422


def test_moneda_con_venta_real(entorno_api, esc):
    p, h = preparar(entorno_api, esc)
    assert post(entorno_api, h, cuerpo(esc, p)).status_code == 201
    url = f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones"
    antes = entorno_api.http.get(url, headers=h).json()
    r = entorno_api.http.post(url, headers=h, json={**TEA_01, "moneda": "USD"})
    assert (r.status_code, r.json()["error"]["codigo"]) == (409, "CAMBIO_DE_MONEDA_CON_DEUDA")
    assert entorno_api.http.get(url, headers=h).json() == antes
    assert entorno_api.http.post(url, headers=h, json=TEA_01).status_code == 201


def test_moneda_distinta_en_deuda_preexistente(entorno_api, esc):
    """Defensa ante datos históricos que ya mezclaban monedas antes de la regla D."""
    p, h = preparar(entorno_api, esc, {**CASOS_CUOTAS["TEA-01"], "utilizado": D("50.00")})
    s = entorno_api.sesion
    anterior = s.scalars(select(CondicionCredito).where(
        CondicionCredito.id_cliente == esc.cliente_a1.id_cliente)).one()
    campos = ("limite_credito", "plazo_maximo_meses", "tipo_tasa_compensatoria", "valor_tasa_compensatoria",
              "periodo_tasa_compensatoria", "frecuencia_capitalizacion", "tipo_tasa_moratoria",
              "valor_tasa_moratoria", "periodo_tasa_moratoria", "frecuencia_capitalizacion_moratoria",
              "dia_corte", "hora_corte", "dia_pago")
    valores = {campo: getattr(anterior, campo) for campo in campos}
    anterior.estado_condicion = "HISTORICA"
    anterior.fecha_fin_vigencia = func.now()
    s.flush()
    s.add(CondicionCredito(id_cliente=esc.cliente_a1.id_cliente, moneda="USD", **valores))
    s.commit()
    verificar_rechazo(entorno_api, esc, h, cuerpo(esc, p), "MONEDA_DISTINTA")


def test_cambio_de_moneda_sin_deuda_y_con_deuda_pagada(entorno_api, esc):
    p, h = preparar(entorno_api, esc)
    url = f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones"
    assert entorno_api.http.post(url, headers=h, json={**TEA_01, "moneda": "USD"}).status_code == 201
    r = post(entorno_api, h, cuerpo(esc, p, "UNICO"))
    assert r.status_code == 201, r.text
    for o in entorno_api.sesion.scalars(select(ObligacionPago).where(ObligacionPago.id_venta == r.json()["id_venta"])):
        o.estado = "PAGADA"  # estado equivalente para probar exclusivamente la regla de moneda
    entorno_api.sesion.commit()
    assert entorno_api.http.post(url, headers=h, json=TEA_01).status_code == 201


def test_cargos_acumulan_saldo_sin_interes_y_credito_excluye_pagadas(entorno_api, esc):
    p, h = preparar(entorno_api, esc, {**CASOS_CUOTAS["TEA-01"], "tasa": Tasa.efectiva("0", "ANUAL")})
    primero = post(entorno_api, h, cuerpo(esc, p, "UNICO"))
    assert primero.status_code == 201, primero.text
    for o in entorno_api.sesion.scalars(select(ObligacionPago).where(
            ObligacionPago.id_venta == primero.json()["id_venta"])):
        o.estado = "PAGADA"
    entorno_api.sesion.commit()
    segundo = post(entorno_api, h, cuerpo(esc, p, "UNICO"), "segunda")
    assert segundo.status_code == 201, segundo.text
    assert D(segundo.json()["credito_utilizado"]) == D("100.00")
    s = entorno_api.sesion
    movimientos = s.scalars(select(MovimientoCuenta).where(MovimientoCuenta.id_cliente == esc.cliente_a1.id_cliente)
                             .order_by(MovimientoCuenta.id_movimiento)).all()
    assert [(m.tipo_movimiento, m.monto, m.saldo_resultante) for m in movimientos] == [
        ("VENTA", D("100.00"), D("100.00")), ("VENTA", D("100.00"), D("200.00"))]
    # VENCIDA también consume capital, aunque saldo_pendiente del pago único sea cero.
    obligacion = s.scalars(select(ObligacionPago).where(
        ObligacionPago.id_venta == segundo.json()["id_venta"])).one()
    obligacion.estado = "VENCIDA"
    s.commit()
    assert D(entorno_api.http.get(f"/negocio/ventas/{segundo.json()['id_venta']}", headers=h)
             .json()["credito_utilizado"]) == D("100.00")


def test_precio_de_credito_subtotales_y_todos_los_items(entorno_api, esc):
    p, h = preparar(entorno_api, esc, precio="113.33")
    p.precio_contado = D("1.00")
    q = crear_producto(entorno_api.sesion, esc.negocio_a, "CENTIMO", "0.01")
    entorno_api.sesion.commit()
    datos = cuerpo(esc, p, "UNICO")
    datos["items"] = [{"id_producto": p.id_producto, "cantidad": "3.00"},
                      {"id_producto": q.id_producto, "cantidad": "0.50"}]
    r = post(entorno_api, h, datos)
    assert r.status_code == 201, r.text
    assert D(r.json()["monto_venta"]) == D("340.00")
    assert [(D(d["precio_unitario"]), D(d["subtotal"])) for d in r.json()["detalles"]] == [
        (D("113.33"), D("339.99")), (D("0.01"), D("0.01"))]


@pytest.mark.parametrize("misma_clave", [False, True])
def test_concurrencia_con_commits_reales(api_real, motor, monkeypatch, misma_clave):
    id_u, email = _usuario_real(motor, "NEGOCIO")
    with Session(motor) as s, s.begin():
        neg = Negocio(id_usuario_admin=id_u, nombre_comercial="Concurrente", ruc=str(uuid.uuid4().int)[:11],
                      rubro="Bodega", representante="Prueba")
        s.add(neg)
        s.flush()
        cli = crear_cliente(s, neg)
        crear_condicion(s, cli, limite="150.00", tasa=Tasa.efectiva("0", "ANUAL"))
        p = crear_producto(s, neg, "CONC", "100.00")
        id_cliente, id_negocio, id_producto = cli.id_cliente, neg.id_negocio, p.id_producto
    token = api_real.post("/auth/login", json={"email": email, "password": CLAVE}).json()["access_token"]
    api_real.app.state.reloj = RelojFijo(a_instante(datetime(2026, 9, 5, 10), "America/Lima"))
    original = servicio_ventas.clientes.obtener_propio
    barrera = threading.Barrier(2)

    def sincronizar(*args, **kwargs):
        ficha = original(*args, **kwargs)
        barrera.wait(timeout=15)  # ambas peticiones pasan la primera consulta de idempotencia
        return ficha

    monkeypatch.setattr(servicio_ventas.clientes, "obtener_propio", sincronizar)
    datos = {"id_cliente": id_cliente, "items": [{"id_producto": id_producto, "cantidad": "1.00"}],
             "modalidad": "UNICO", "numero_cuotas": None}
    claves = ("concurrente", "concurrente" if misma_clave else "otra")
    respuestas = _en_paralelo(*(lambda clave=clave: api_real.post(
        "/negocio/ventas", headers={"Authorization": f"Bearer {token}", "Idempotency-Key": clave}, json=datos)
        for clave in claves))
    assert all(r is not None for r in respuestas)
    assert sorted(r.status_code for r in respuestas) == ([200, 201] if misma_clave else [201, 409]), [r.text for r in respuestas]
    if misma_clave:
        assert respuestas[0].json()["id_venta"] == respuestas[1].json()["id_venta"]
        assert sorted(r.json()["repetida"] for r in respuestas) == [False, True]
    with Session(motor) as s:
        assert servicio_ventas.credito_utilizado(s, id_negocio, id_cliente) == D("100.00")
        assert s.scalar(select(func.count()).select_from(Venta).where(Venta.id_cliente == id_cliente)) == 1
        assert s.scalar(select(func.count()).select_from(ObligacionPago).where(ObligacionPago.id_cliente == id_cliente)) == 1
        assert s.scalar(select(func.count()).select_from(MovimientoCuenta).where(MovimientoCuenta.id_cliente == id_cliente)) == 1
        assert s.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.id_negocio == id_negocio, Auditoria.accion == "VENTA")) == 1


def test_listado_optimizado_devuelve_lo_mismo_que_cada_venta(entorno_api):
    """Regresión RNF-05: la carga anticipada y la caché por cliente no cambian la respuesta."""
    esc = poblar(entorno_api.sesion)
    producto, h = preparar(entorno_api, esc)
    for n in (None, 3, 6):
        r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": uuid.uuid4().hex},
                                  json=cuerpo(esc, producto, modalidad="CUOTAS" if n else "UNICO", n=n))
        assert r.status_code == 201, r.text
    lista = entorno_api.http.get("/negocio/ventas", headers=h).json()
    assert len(lista) == 3
    for v in lista:
        assert entorno_api.http.get(f"/negocio/ventas/{v['id_venta']}", headers=h).json() == v
    por_cliente = entorno_api.http.get("/negocio/ventas", headers=h,
                                       params={"id_cliente": esc.cliente_a1.id_cliente}).json()
    assert por_cliente == [v for v in lista if v["id_cliente"] == esc.cliente_a1.id_cliente]
