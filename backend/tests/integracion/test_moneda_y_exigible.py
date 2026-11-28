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


def test_simulacion_aprobada_siempre_es_registrable(entorno_api, esc):
    """AUD-05: caso del informe. Antes: simulación 200 y registro 500. Ahora ambos rechazan igual (409) y
    no se persiste nada."""
    from sqlalchemy import func, select

    from app.db.modelos import Venta
    ficha = esc.cliente_a1
    reloj(entorno_api, 2026, 11, 20, 9, 0)
    h = iniciar(entorno_api, esc.admin_a.email)
    tasa = {"tipo": "EFECTIVA", "valor": "24", "periodo": "ANUAL"}
    r = entorno_api.http.post(f"/negocio/clientes/{ficha.id_cliente}/condiciones", headers=h, json={
        "moneda": "PEN", "limite_credito": "9999999999.99", "plazo_maximo_meses": 12, "tasa_compensatoria": tasa,
        "tasa_moratoria": tasa, "dia_corte": 20, "hora_corte": "18:00", "dia_pago": 21})
    assert r.status_code == 201, r.text
    producto = crear_producto(entorno_api.sesion, esc.negocio_a, uuid.uuid4().hex[:12], "9900000000.00")
    entorno_api.sesion.commit()
    reloj(entorno_api, 2026, 11, 20, 18, 0)
    cuerpo = {"id_cliente": ficha.id_cliente, "items": [{"id_producto": producto.id_producto, "cantidad": "1.00"}],
              "modalidad": "CUOTAS", "numero_cuotas": 1}
    sim = entorno_api.http.post("/negocio/ventas/simulacion", headers=h, json=cuerpo)
    reg = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": uuid.uuid4().hex}, json=cuerpo)
    for resp in (sim, reg):
        assert resp.status_code == 409, resp.text
        assert resp.json()["error"]["mensaje"] == "MONTO_FUERA_DE_RANGO"
    s = entorno_api.sesion
    s.expire_all()
    assert s.scalar(select(func.count()).select_from(Venta).where(Venta.id_cliente == ficha.id_cliente)) == 0
    # Un importe que sí cabe se simula y se registra con los mismos valores.
    cuerpo["items"][0]["cantidad"] = "0.01"
    sim = entorno_api.http.post("/negocio/ventas/simulacion", headers=h, json=cuerpo)
    reg = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": uuid.uuid4().hex}, json=cuerpo)
    assert sim.status_code == 200 and reg.status_code == 201, (sim.text, reg.text)
    assert sim.json()["monto_financiado"] == reg.json()["monto_financiado"]


@pytest.mark.parametrize("nombre", ["   ", "\t \n"])
def test_nombre_de_cliente_solo_espacios_se_rechaza(entorno_api, esc, nombre):
    """AUD-06: 422 junto al campo y sin alta."""
    h = iniciar(entorno_api, esc.admin_a.email)
    antes = len(entorno_api.http.get("/negocio/clientes", headers=h).json())
    r = entorno_api.http.post("/negocio/clientes", headers=h, json={
        "nombres": nombre, "documento_identidad": "71234567", "telefono": None, "email": None})
    assert r.status_code == 422 and r.json()["error"]["detalles"][0]["campo"] == "nombres", r.text
    assert len(entorno_api.http.get("/negocio/clientes", headers=h).json()) == antes
    # Los espacios exteriores se recortan; el nombre útil se conserva.
    r = entorno_api.http.post("/negocio/clientes", headers=h, json={
        "nombres": "  Ana Pérez  ", "documento_identidad": "71234567", "telefono": None, "email": None})
    assert r.status_code == 201 and r.json()["nombres"] == "Ana Pérez"
    assert entorno_api.http.patch(f"/negocio/clientes/{r.json()['id_cliente']}", headers=h,
                                  json={"nombres": "   "}).status_code == 422


def test_ciclo_de_vida_de_un_administrador_de_plataforma_creado_desde_la_aplicacion(entorno_api, esc):
    """Alta por otro administrador (sin SQL manual), clave temporal, perfil, permisos y desactivación."""
    http = entorno_api.http
    plat = iniciar(entorno_api, esc.plataforma.email)
    temporal, nueva, correo = "Temporal-Plataforma-2026", "Definitiva-Plataforma-2026", "nuevo.admin@creditpyme.pe"
    r = http.post("/plataforma/usuarios", headers=plat, json={"email": correo, "password": temporal, "rol": "PLATAFORMA"})
    assert r.status_code == 201 and r.json()["rol"] == "PLATAFORMA" and r.json()["debe_cambiar_clave"] is True
    id_nuevo = r.json()["id_usuario"]
    # Perfil distinto: no entra aunque la clave sea correcta.
    assert http.post("/auth/login", json={"email": correo, "password": temporal, "perfil": "NEGOCIO"}).status_code == 403
    primer = http.post("/auth/login", json={"email": correo, "password": temporal, "perfil": "PLATAFORMA"})
    assert primer.status_code == 200 and primer.json()["debe_cambiar_clave"] is True
    h = {"Authorization": "Bearer " + primer.json()["access_token"]}
    assert http.get("/plataforma/negocios", headers=h).status_code == 403          # bloqueado hasta cambiar la clave
    r = http.post("/auth/cambiar-clave", headers=h, json={"clave_actual": temporal, "clave_nueva": nueva})
    assert r.status_code == 200
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert http.get("/plataforma/negocios", headers=h).status_code == 200
    assert http.get("/plataforma/usuarios", headers=h).status_code == 200
    assert http.get("/negocio/actual", headers=h).status_code == 403
    assert http.get("/cliente/cuentas", headers=h).status_code == 403
    # El administrador original lo desactiva: la sesión vigente y los nuevos ingresos quedan bloqueados.
    assert http.post(f"/plataforma/usuarios/{id_nuevo}/desactivar", headers=plat).status_code == 200
    assert http.get("/plataforma/negocios", headers=h).status_code == 401
    assert http.post("/auth/login", json={"email": correo, "password": nueva, "perfil": "PLATAFORMA"}).status_code == 403


def test_usuarios_informan_su_negocio_asociado(entorno_api, esc):
    """AUD-12: administradores con su negocio, clientes con los negocios de sus fichas."""
    plat = iniciar(entorno_api, esc.plataforma.email)
    filas = {u["email"]: u for u in entorno_api.http.get("/plataforma/usuarios", headers=plat).json()}
    assert [(n["nombre_comercial"], n["relacion"]) for n in filas[esc.admin_a.email]["negocios"]] == [
        ("Bodega Santa Rosa", "ADMINISTRADOR")]
    assert {(n["nombre_comercial"], n["relacion"]) for n in filas["multi@correo.pe"]["negocios"]} == {
        ("Bodega Santa Rosa", "CLIENTE"), ("Minimarket Don Pepe", "CLIENTE")}
    assert filas[esc.plataforma.email]["negocios"] == []
    solo_negocio = entorno_api.http.get("/plataforma/usuarios?rol=NEGOCIO&estado=ACTIVO", headers=plat).json()
    assert solo_negocio and all(u["rol"] == "NEGOCIO" and u["estado"] == "ACTIVO" for u in solo_negocio)


def test_paneles_con_vencimientos_por_mes_cliente_y_clientes_por_negocio(entorno_api, esc):
    """AUD-11: P02 (vencimientos por mes y por cliente) y P14 (clientes por negocio) con datos reales."""
    from collections import defaultdict
    caso = CASOS_CUOTAS["TEA-01"]
    _, h, obligaciones = crear_venta(entorno_api, esc, caso, modalidad="CUOTAS")
    r = entorno_api.http.get("/negocio/resumen", headers=h).json()
    esperado = defaultdict(lambda: [D("0"), 0])
    for o in obligaciones:
        esperado[o["fecha_vencimiento"][:7]][0] += D(o["monto_total"]); esperado[o["fecha_vencimiento"][:7]][1] += 1
    assert {v["mes"]: [D(v["monto"]), v["cuotas"]] for v in r["vencimientos_por_mes"]} == dict(esperado)
    (cli,) = r["vencimientos_por_cliente"]
    assert cli["id_cliente"] == esc.cliente_a1.id_cliente and cli["cuotas"] == caso["n"]
    assert D(cli["monto"]) == sum(D(o["monto_total"]) for o in obligaciones)
    plat = iniciar(entorno_api, esc.plataforma.email)
    p = entorno_api.http.get("/plataforma/resumen", headers=plat).json()
    por = {n["nombre_comercial"]: n for n in p["clientes_por_negocio"]}
    from sqlalchemy import func, select

    from app.db.modelos import Cliente
    s = entorno_api.sesion
    assert por["Bodega Santa Rosa"]["clientes"] == s.scalar(
        select(func.count()).select_from(Cliente).where(Cliente.id_negocio == esc.negocio_a.id_negocio))
    assert p["clientes_total"] == s.scalar(select(func.count()).select_from(Cliente))
    assert entorno_api.http.get("/plataforma/resumen", headers=h).status_code == 403
