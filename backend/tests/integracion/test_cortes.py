"""T3, Fase 2B-3: corte, instantánea inalterable y cuenta corriente.

Estas pruebas requieren PostgreSQL; no se ejecutan desde el sandbox de edición.
"""

import json
import threading
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal as D

import pytest
from alembic import command
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import cli
from app.db.modelos import Auditoria, EstadoCuenta, EstadoCuentaDetalle, Negocio, ObligacionPago
from app.finanzas.pagos import Obligacion, liquidar_obligacion
from app.servicios import cortes
from app.servicios.reloj import RelojFijo
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_CUOTAS, CASOS_PAGO_UNICO
from .api_datos import CLAVE, poblar
from .api_util import auditoria, iniciar, ultimo_id_auditoria
from .conftest import configuracion_alembic
from .datos import crear_cliente, crear_condicion, crear_producto
from .test_gestion_auditoria_codex import _en_paralelo, _usuario_real, api_real
from .test_gestion_clientes_condiciones import TEA_01
from .test_pagos import crear_venta, pagar

pytestmark = pytest.mark.integracion
CORTE = datetime(2026, 10, 30, 23, 59)
CORTE_UTC = datetime(2026, 10, 31, 4, 59, tzinfo=timezone.utc)


@pytest.fixture
def esc(entorno_api):
    return poblar(entorno_api.sesion)


def fijar(entorno, local):
    entorno.app.state.reloj = RelojFijo(a_instante(local))


def generar(entorno, h):
    r = entorno.http.post("/negocio/cortes", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def detalle(entorno, h, identificador):
    r = entorno.http.get(f"/negocio/estados-cuenta/{identificador}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def venta(entorno_api, esc):
    return crear_venta(entorno_api, esc)


@pytest.fixture
def octubre(entorno_api, esc):
    """Dos ventas reales del Hito 1 en la misma ficha y con sus respectivas condiciones."""
    cuotas, h, obligaciones = crear_venta(entorno_api, esc, CASOS_CUOTAS["TEA-01"], modalidad="CUOTAS")
    cambio = {**TEA_01, "limite_credito": "6500.00",
              "tasa_compensatoria": {"tipo": "EFECTIVA", "valor": "24", "periodo": "ANUAL"}}
    r = entorno_api.http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones", headers=h, json=cambio)
    assert r.status_code == 201, r.text
    caso = CASOS_PAGO_UNICO["TEA-02"]
    producto = crear_producto(entorno_api.sesion, esc.negocio_a, "CORTE_UNICO", str(caso["monto"]))
    entorno_api.sesion.commit()
    fijar(entorno_api, caso["compra"])
    r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": "corte-unico"}, json={
        "id_cliente": esc.cliente_a1.id_cliente,
        "items": [{"id_producto": producto.id_producto, "cantidad": "1.00"}], "modalidad": "UNICO"})
    assert r.status_code == 201, r.text
    unico = r.json()
    listado = entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/obligaciones", headers=h).json()
    o_unico = next(o for o in listado["obligaciones"] if o["id_venta"] == unico["id_venta"])
    return h, cuotas, obligaciones, o_unico


def test_octubre_limite_temporal_detalles_totales_y_auditoria(entorno_api, esc, octubre):
    h, _, cuotas, unico = octubre
    fijar(entorno_api, CORTE.replace(minute=58))
    generar(entorno_api, h)
    # A.1 evalúa septiembre antes de llegar a la hora de octubre; no anticipa octubre.
    s = entorno_api.sesion
    assert s.scalar(select(EstadoCuenta.id_estado_cuenta).where(
        EstadoCuenta.id_cliente == esc.cliente_a1.id_cliente, EstadoCuenta.fecha_corte == CORTE_UTC)) is None
    fijar(entorno_api, CORTE)
    resumen = generar(entorno_api, h)
    assert len(resumen["generados"]) == 1
    e = detalle(entorno_api, h, resumen["generados"][0])
    assert datetime.fromisoformat(e["fecha_corte"].replace("Z", "+00:00")) == CORTE_UTC
    assert datetime.fromisoformat(e["fecha_generacion"].replace("Z", "+00:00")) == CORTE_UTC
    assert e["fecha_pago"] == "2026-11-05"
    # Enunciado §6 (AUD-03): orden cronológico de compra; la venta en cuotas (05/09) precede al pago único.
    assert [d["id_obligacion"] for d in e["detalles"]] == [cuotas[0]["id_obligacion"], unico["id_obligacion"]]
    assert [d["orden"] for d in e["detalles"]] == [1, 2]
    # Por fecha de compra (05/09 cuota que vence el 05/11; 12/09 pago único que vence el 05/10).
    assert [d["fecha_vencimiento"] for d in e["detalles"]] == ["2026-11-05", "2026-10-05"]
    cuota = next(d for d in e["detalles"] if d["id_obligacion"] == cuotas[0]["id_obligacion"])
    assert D(cuota["capital"]) == D(CASOS_CUOTAS["TEA-01"]["filas"][0][3])
    for total, campo in (("total_capital", "capital"), ("total_compensatorio", "interes_compensatorio"),
                         ("total_moratorio", "interes_moratorio"), ("total_pagar", "total")):
        assert D(e[total]) == sum((D(d[campo]) for d in e["detalles"]), D("0.00"))
    assert D(e["total_pagar"]) == D(e["total_capital"]) + D(e["total_compensatorio"]) + D(e["total_moratorio"])
    for d in e["detalles"]:
        assert D(d["total"]) == D(d["capital"]) + D(d["interes_compensatorio"]) + D(d["interes_moratorio"])
    eventos = auditoria(entorno_api, accion="CORTE", id_registro=e["id_estado_cuenta"])
    assert len(eventos) == 1
    a = eventos[0]
    assert (a.entidad, a.id_negocio, a.id_usuario) == ("estado_cuenta", esc.negocio_a.id_negocio, esc.admin_a.id_usuario)
    assert a.detalle == {"id_cliente": esc.cliente_a1.id_cliente, "fecha_corte": CORTE_UTC.isoformat(),
                         "fecha_pago": "2026-11-05", "obligaciones": [d["id_obligacion"] for d in e["detalles"]],
                         "totales": {c: e[c] for c in ("total_capital", "total_compensatorio", "total_moratorio", "total_pagar")}}
    historial = entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/estados-cuenta", headers=h).json()
    assert [e["fecha_corte"] for e in historial] == sorted((e["fecha_corte"] for e in historial), reverse=True)
    assert all("detalles" not in e for e in historial)
    assert historial[0]["id_estado_cuenta"] == resumen["generados"][0]
    assert generar(entorno_api, h) == {"generados": [], "existentes": 2, "sin_deuda": 0}
    assert len(auditoria(entorno_api, accion="CORTE", id_registro=e["id_estado_cuenta"])) == 1


def test_mora_al_corte_no_cambia_tras_pago_y_movimientos(entorno_api, esc, venta):
    _, h, obligaciones = venta
    o = obligaciones[0]
    # Una nueva versión no debe alterar la tasa moratoria de la venta original.
    nueva = {**TEA_01, "tasa_moratoria": {"tipo": "EFECTIVA", "valor": "20", "periodo": "MENSUAL"}}
    r = entorno_api.http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones", headers=h, json=nueva)
    assert r.status_code == 201, r.text
    fijar(entorno_api, CORTE)
    identificador = generar(entorno_api, h)["generados"][-1]
    antes = detalle(entorno_api, h, identificador)
    caso = CASOS_PAGO_UNICO["TEA-02"]
    obligacion_motor = Obligacion(D(o["amortizacion"]), D(o["interes_compensatorio"]), date(2026, 10, 5))
    esperado = liquidar_obligacion(obligacion_motor, CORTE.date(), caso["mora"])
    d = antes["detalles"][0]
    assert d["dias_mora"] == esperado.dias_mora
    assert D(d["interes_moratorio"]) == esperado.interes_moratorio
    assert D(d["total"]) == esperado.total_exigible
    entorno_api.sesion.expire_all()
    guardada = entorno_api.sesion.get(ObligacionPago, o["id_obligacion"])
    assert guardada.estado == "VENCIDA" and guardada.interes_moratorio is None and guardada.dias_mora is None
    assert (guardada.amortizacion, guardada.interes_compensatorio) == (caso["monto"], caso["interes"])
    fijar(entorno_api, datetime(2026, 11, 10, 12))
    al_pagar = liquidar_obligacion(obligacion_motor, date(2026, 11, 10), caso["mora"])
    r = pagar(entorno_api, h, o, al_pagar.total_exigible)
    assert r.status_code == 201, r.text
    assert D(r.json()["monto_interes_moratorio"]) == al_pagar.interes_moratorio > esperado.interes_moratorio
    assert detalle(entorno_api, h, identificador) == antes
    # Incluso ya pagada, repetir el mismo ciclo encuentra la fotografía anterior.
    assert generar(entorno_api, h)["existentes"] == 2
    movimientos = entorno_api.http.get(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/movimientos", headers=h)
    assert movimientos.status_code == 200, movimientos.text
    filas = movimientos.json()
    assert [m["tipo_movimiento"] for m in filas] == ["VENTA", "INTERES_COMP", "INTERES_MORA", "PAGO"]
    assert [(m["fecha"], m["id_movimiento"]) for m in filas] == sorted((m["fecha"], m["id_movimiento"]) for m in filas)
    saldo = D("0.00")
    for m in filas:
        saldo += D(m["monto"]) * (-1 if m["tipo_movimiento"] == "PAGO" else 1)
        assert D(m["saldo_resultante"]) == saldo
        assert (m["id_pago"] is not None) == (m["tipo_movimiento"] == "PAGO")
        assert (m["id_venta"] is None) == (m["tipo_movimiento"] == "PAGO")
    assert saldo == 0
    hc = iniciar(entorno_api, "cliente1@correo.pe")
    assert entorno_api.http.get("/cliente/movimientos", headers=hc).json() == filas


def test_orden_por_fecha_de_venta_con_igual_vencimiento(entorno_api, esc, venta):
    _, h, obligaciones = venta
    p = crear_producto(entorno_api.sesion, esc.negocio_a, "ORDEN_CORTE", "100.00")
    entorno_api.sesion.commit()
    nuevas = []
    for dia in (5, 13):
        fijar(entorno_api, datetime(2026, 9, dia, 10))
        r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": f"orden-{dia}"}, json={
            "id_cliente": esc.cliente_a1.id_cliente, "items": [{"id_producto": p.id_producto, "cantidad": "1.00"}],
            "modalidad": "UNICO"})
        assert r.status_code == 201, r.text
        nuevas.append(entorno_api.sesion.scalar(select(ObligacionPago.id_obligacion).where(
            ObligacionPago.id_venta == r.json()["id_venta"])))
    fijar(entorno_api, CORTE)
    e = detalle(entorno_api, h, generar(entorno_api, h)["generados"][0])
    assert [d["id_obligacion"] for d in e["detalles"]] == [nuevas[0], obligaciones[0]["id_obligacion"], nuevas[1]]
    assert [d["fecha_vencimiento"] for d in e["detalles"]] == ["2026-10-05"] * 3


def test_no_incluye_pagadas_ni_venta_del_ciclo_futuro(entorno_api, esc, venta):
    _, h, obligaciones = venta
    fijar(entorno_api, datetime(2026, 10, 5, 12))
    assert pagar(entorno_api, h, obligaciones[0], obligaciones[0]["monto_total"]).status_code == 201
    p = crear_producto(entorno_api.sesion, esc.negocio_a, "FUTURO_CORTE", "100.00")
    entorno_api.sesion.commit()
    fijar(entorno_api, datetime(2026, 10, 31, 12))
    r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": "futuro-corte"}, json={
        "id_cliente": esc.cliente_a1.id_cliente, "items": [{"id_producto": p.id_producto, "cantidad": "1.00"}],
        "modalidad": "UNICO"})
    assert r.status_code == 201 and r.json()["fecha_pago_ciclo"] == "2026-12-05", r.text
    fijar(entorno_api, CORTE)
    resumen = generar(entorno_api, h)
    assert len(resumen["generados"]) == 1 and resumen["sin_deuda"] == 1
    # Pagada antes de octubre, pero aún pendiente en el corte de septiembre.
    e = detalle(entorno_api, h, resumen["generados"][0])
    assert datetime.fromisoformat(e["fecha_corte"].replace("Z", "+00:00")) == a_instante(datetime(2026, 9, 30, 23, 59))
    assert [d["id_obligacion"] for d in e["detalles"]] == [obligaciones[0]["id_obligacion"]]


def test_fin_de_mes_y_cambio_de_anio(entorno_api, esc):
    # El calendario debe pertenecer a la venta, no cambiarla retroactivamente.
    _, h, _ = crear_venta(entorno_api, esc, dia_corte=31)
    fijar(entorno_api, datetime(2026, 11, 30, 23, 59))
    e = detalle(entorno_api, h, generar(entorno_api, h)["generados"][-1])
    assert datetime.fromisoformat(e["fecha_corte"].replace("Z", "+00:00")) == a_instante(datetime(2026, 11, 30, 23, 59))
    assert e["fecha_pago"] == "2026-12-05"
    fijar(entorno_api, datetime(2027, 1, 1, 0))
    e = detalle(entorno_api, h, generar(entorno_api, h)["generados"][0])
    assert datetime.fromisoformat(e["fecha_corte"].replace("Z", "+00:00")) == a_instante(datetime(2026, 12, 31, 23, 59))


def test_inactivo_sin_condicion_sin_deuda_y_solo_deuda_futura(entorno_api, esc):
    # La primera cuota de TEA-01 vence en noviembre: en septiembre no es elegible.
    _, h, _ = crear_venta(entorno_api, esc, CASOS_CUOTAS["TEA-01"], modalidad="CUOTAS")
    crear_condicion(entorno_api.sesion, esc.cliente_a2)
    entorno_api.sesion.commit()
    fijar(entorno_api, datetime(2026, 9, 30, 23, 59))
    # Solo las ventas originan calendarios: una ficha sin deuda nunca genera ciclos ficticios.
    assert generar(entorno_api, h) == {"generados": [], "existentes": 0, "sin_deuda": 1}
    r = entorno_api.http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/desactivar", headers=h)
    assert r.status_code == 200, r.text
    fijar(entorno_api, CORTE)
    assert generar(entorno_api, h) == {"generados": [], "existentes": 0, "sin_deuda": 0}


def test_negocio_inactivo_se_omite(entorno_api, esc, venta):
    esc.negocio_a.estado = "INACTIVO"
    entorno_api.sesion.commit()
    assert cortes.generar(entorno_api.sesion, CORTE_UTC, esc.negocio_a.id_negocio) == {
        "generados": [], "existentes": 0, "sin_deuda": 0}


def test_aislamiento_negocios_clientes_y_perfiles(entorno_api, esc, venta):
    _, h, _ = venta
    fijar(entorno_api, CORTE)
    generados = generar(entorno_api, h)["generados"]
    identificador = generados[-1]
    urls = [f"/negocio/estados-cuenta/{identificador}",
            f"/negocio/clientes/{esc.cliente_a1.id_cliente}/estados-cuenta",
            f"/negocio/clientes/{esc.cliente_a1.id_cliente}/movimientos"]
    hb = iniciar(entorno_api, esc.admin_b.email)
    marca = ultimo_id_auditoria(entorno_api)
    for url in urls:
        assert entorno_api.http.get(url, headers=hb).status_code == 404
    eventos = [a for a in auditoria(entorno_api, accion="ACCESO_DENEGADO") if a.id_auditoria > marca]
    assert len(eventos) == 3 and {a.detalle["motivo"] for a in eventos} == {"RECURSO_DE_OTRO_NEGOCIO"}
    hc = iniciar(entorno_api, "cliente1@correo.pe")
    otro = iniciar(entorno_api, "cliente2@correo.pe")
    propio = entorno_api.http.get(f"/cliente/estados-cuenta/{identificador}", headers=hc)
    assert propio.status_code == 200 and propio.json() == detalle(entorno_api, h, identificador)
    assert entorno_api.http.get(f"/cliente/estados-cuenta/{identificador}", headers=otro).status_code == 404
    for url in ("/cliente/estados-cuenta", "/cliente/movimientos"):
        assert entorno_api.http.get(url, headers=otro).json() == []
        assert entorno_api.http.get(url, headers=hc, params={"id_negocio": esc.negocio_b.id_negocio}).status_code == 404
        assert entorno_api.http.get(url, headers=hc, params={"id_negocio": esc.negocio_a.id_negocio}).status_code == 200
    assert [e["id_estado_cuenta"] for e in entorno_api.http.get("/cliente/estados-cuenta", headers=hc).json()] == list(reversed(generados))
    assert entorno_api.http.get(f"/cliente/estados-cuenta/{identificador}", headers=hc,
                                params={"id_negocio": esc.negocio_b.id_negocio}).status_code == 404
    hp = iniciar(entorno_api, esc.plataforma.email)
    for headers in (hc, hp):
        assert entorno_api.http.post("/negocio/cortes", headers=headers).status_code == 403
        for url in urls:
            assert entorno_api.http.get(url, headers=headers).status_code == 403
    for url in ("/cliente/estados-cuenta", f"/cliente/estados-cuenta/{identificador}", "/cliente/movimientos"):
        assert entorno_api.http.get(url, headers=hp).status_code == 403


@pytest.mark.parametrize("extra", [
    {"json": {}}, {"json": {"fecha_hora": "2026-10-30T23:59"}},
    {"params": {"fecha_hora": "2026-10-30T23:59"}}, {"json": {"id_negocio": 1}},
])
def test_post_no_admite_fecha_ni_cuerpo(entorno_api, esc, venta, extra):
    _, h, _ = venta
    fijar(entorno_api, CORTE)
    assert entorno_api.http.post("/negocio/cortes", headers=h, **extra).status_code == 422
    assert auditoria(entorno_api, accion="CORTE", id_negocio=esc.negocio_a.id_negocio) == []


@pytest.mark.parametrize("tabla,clave", [("estado_cuenta", "id_estado_cuenta"),
                                         ("estado_cuenta_detalle", "id_detalle_estado")])
@pytest.mark.parametrize("operacion", ["UPDATE", "DELETE", "TRUNCATE"])
def test_disparadores_inalterables(entorno_api, esc, venta, tabla, clave, operacion):
    _, h, _ = venta
    fijar(entorno_api, CORTE)
    identificador = generar(entorno_api, h)["generados"][0]
    e = detalle(entorno_api, h, identificador)
    valor = identificador if tabla == "estado_cuenta" else e["detalles"][0]["id_detalle_estado"]
    consulta = {"UPDATE": f"UPDATE {tabla} SET {clave} = {clave} WHERE {clave} = :id",
                "DELETE": f"DELETE FROM {tabla} WHERE {clave} = :id",
                "TRUNCATE": f"TRUNCATE {tabla} CASCADE"}[operacion]
    with pytest.raises(IntegrityError, match="el estado de cuenta es inalterable"):
        with entorno_api.sesion.begin_nested():
            entorno_api.sesion.execute(text(consulta), {"id": valor})
    assert detalle(entorno_api, h, identificador) == e


def test_migracion_0004_baja_limpia_y_sube(motor):
    with motor.connect() as conexion:
        transaccion = conexion.begin()
        try:
            cfg = configuracion_alembic(conexion)
            command.downgrade(cfg, "0003")
            assert conexion.execute(text("SELECT count(*) FROM pg_proc WHERE proname='estado_cuenta_inalterable'")).scalar() == 0
            assert conexion.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'trg_estado_cuenta%'")).scalar() == 0
            command.upgrade(cfg, "0004")
            assert conexion.execute(text("SELECT count(*) FROM pg_proc WHERE proname='estado_cuenta_inalterable'")).scalar() == 1
            assert conexion.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'trg_estado_cuenta%'")).scalar() == 4
            assert conexion.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0004"
        finally:
            transaccion.rollback()


def test_fallo_auditoria_revierte_el_corte_y_vencidas(entorno_api, esc, venta, monkeypatch):
    _, h, obligaciones = venta
    fijar(entorno_api, CORTE)

    def fallar(*args, **kwargs):
        raise RuntimeError("fallo simulado al auditar el corte")

    with monkeypatch.context() as parche:
        parche.setattr(cortes, "registrar", fallar)
        assert entorno_api.http.post("/negocio/cortes", headers=h).status_code == 500
    entorno_api.sesion.expire_all()
    assert entorno_api.sesion.get(ObligacionPago, obligaciones[0]["id_obligacion"]).estado == "PENDIENTE"
    assert entorno_api.sesion.scalar(select(func.count()).select_from(EstadoCuenta).where(
        EstadoCuenta.id_cliente == esc.cliente_a1.id_cliente)) == 0
    assert auditoria(entorno_api, accion="CORTE", id_negocio=esc.negocio_a.id_negocio) == []
    assert len(generar(entorno_api, h)["generados"]) == 2


def test_unique_en_savepoint_conserva_los_otros_clientes(entorno_api, esc, monkeypatch):
    _, h, _ = crear_venta(entorno_api, esc, ficha=esc.cliente_a2)
    fijar(entorno_api, CORTE)
    anterior = generar(entorno_api, h)["generados"][0]
    crear_venta(entorno_api, esc)
    s = entorno_api.sesion
    original = s.scalar

    def omitir_preconsulta(consulta, *args, **kwargs):
        resultado = original(consulta, *args, **kwargs)
        # Simula un escritor que insertó tras la preconsulta: la UNIQUE real falla.
        if consulta.column_descriptions[0].get("entity") is EstadoCuenta and resultado == anterior:
            return None
        return resultado

    with monkeypatch.context() as parche:
        parche.setattr(s, "scalar", omitir_preconsulta)
        resumen = cortes.generar(s, CORTE_UTC, esc.negocio_a.id_negocio)
        assert len(resumen["generados"]) == 2 and resumen["existentes"] == 2
        s.commit()
    assert s.scalar(select(func.count()).select_from(EstadoCuenta).where(
        EstadoCuenta.id_negocio == esc.negocio_a.id_negocio)) == 4
    assert len(auditoria(entorno_api, accion="CORTE", id_negocio=esc.negocio_a.id_negocio)) == 4
    assert detalle(entorno_api, h, anterior)["id_cliente"] == esc.cliente_a2.id_cliente
    assert detalle(entorno_api, h, resumen["generados"][0])["id_cliente"] == esc.cliente_a1.id_cliente


@pytest.fixture
def cli_pruebas(entorno_api, monkeypatch):
    # El CLI usa la conexión de pruebas y sus savepoints; nunca consulta .env ni otra base.
    class MotorPruebas:
        def dispose(self):
            pass

    monkeypatch.setattr(cli, "url_base_datos", lambda: entorno_api.config.url_base_datos)
    monkeypatch.setattr(cli, "crear_motor", lambda **kwargs: MotorPruebas())
    monkeypatch.setattr(cli, "crear_fabrica_sesiones", lambda motor: entorno_api.app.state.fabrica_sesiones)


def test_cli_transaccion_idempotencia_y_actor_nulo(entorno_api, esc, venta, cli_pruebas, capsys):
    _, h, _ = venta
    argumentos = ["corte", "--fecha-hora", "2026-10-30T23:59", "--id-negocio", str(esc.negocio_a.id_negocio)]
    assert cli.main(argumentos) == 0
    primero = json.loads(capsys.readouterr().out)
    assert len(primero["generados"]) == 2
    identificador = primero["generados"][-1]
    e = detalle(entorno_api, h, identificador)
    assert datetime.fromisoformat(e["fecha_corte"].replace("Z", "+00:00")) == CORTE_UTC
    assert cli.main(argumentos) == 0
    assert json.loads(capsys.readouterr().out) == {"generados": [], "existentes": 2, "sin_deuda": 0}
    fijar(entorno_api, CORTE)
    assert generar(entorno_api, h)["existentes"] == 2
    eventos = auditoria(entorno_api, accion="CORTE", id_registro=identificador)
    assert len(eventos) == 1 and eventos[0].id_usuario is None


def test_cli_zona_por_negocio_y_sin_fecha(entorno_api, esc, cli_pruebas, monkeypatch, capsys):
    # La zona es la original al vender. Cambiarla después invalida el historial.
    esc.negocio_b.zona_horaria = "UTC"
    crear_venta(entorno_api, esc, ficha=esc.multi_a)
    crear_venta(entorno_api, esc, ficha=esc.multi_b, negocio=esc.negocio_b, email=esc.admin_b.email)
    assert cli.main(["corte", "--fecha-hora", "2026-10-30T23:59"]) == 0
    assert len(json.loads(capsys.readouterr().out)["generados"]) >= 2
    estados = entorno_api.sesion.scalars(select(EstadoCuenta).where(
        EstadoCuenta.id_cliente.in_([esc.multi_a.id_cliente, esc.multi_b.id_cliente]))).all()
    assert {(e.id_negocio, e.fecha_corte, e.fecha_generacion) for e in estados} == {
        (n.id_negocio, a_instante(datetime(2026, mes, 30, 23, 59), n.zona_horaria),
         a_instante(CORTE, n.zona_horaria)) for n in (esc.negocio_a, esc.negocio_b) for mes in (9, 10)}
    monkeypatch.setattr(cli, "RelojSistema", lambda: RelojFijo(CORTE_UTC))
    assert cli.main(["corte"]) == 0
    assert json.loads(capsys.readouterr().out)["existentes"] >= 2
    assert entorno_api.sesion.scalar(select(func.count()).select_from(EstadoCuenta).where(
        EstadoCuenta.id_cliente.in_([esc.multi_a.id_cliente, esc.multi_b.id_cliente]))) == 4
    hc = iniciar(entorno_api, "multi@correo.pe")
    listado = entorno_api.http.get("/cliente/estados-cuenta", headers=hc).json()
    assert {e["id_negocio"] for e in listado} == {esc.negocio_a.id_negocio, esc.negocio_b.id_negocio}
    for negocio in (esc.negocio_a, esc.negocio_b):
        filtrados = entorno_api.http.get("/cliente/estados-cuenta", headers=hc,
                                         params={"id_negocio": negocio.id_negocio}).json()
        assert len(filtrados) == 2 and {e["id_negocio"] for e in filtrados} == {negocio.id_negocio}
        movimientos = entorno_api.http.get("/cliente/movimientos", headers=hc,
                                           params={"id_negocio": negocio.id_negocio}).json()
        assert movimientos and {m["id_negocio"] for m in movimientos} == {negocio.id_negocio}


@pytest.mark.parametrize("fecha", ["2026-10-30", "2026-10-30T23:59Z", "2026-10-30T23:59-05:00", "invalida"])
def test_cli_rechaza_fecha_sin_hora_o_con_zona(fecha):
    with pytest.raises(SystemExit) as exc:
        cli.main(["corte", "--fecha-hora", fecha])
    assert exc.value.code == 2


def test_cortes_concurrentes_con_commits_reales(api_real, motor, monkeypatch):
    id_usuario, email = _usuario_real(motor, "NEGOCIO")
    caso = CASOS_PAGO_UNICO["TEA-02"]
    with Session(motor) as s, s.begin():
        negocio = Negocio(id_usuario_admin=id_usuario, nombre_comercial="Cortes concurrentes",
                          ruc=str(uuid.uuid4().int)[:11], rubro="Bodega", representante="Prueba")
        s.add(negocio)
        s.flush()
        ficha = crear_cliente(s, negocio)
        crear_condicion(s, ficha, tasa=caso["tasa"], mora=caso["mora"])
        producto = crear_producto(s, negocio, "CORTE_CONC", str(caso["monto"]))
        id_cliente, id_negocio, id_producto = ficha.id_cliente, negocio.id_negocio, producto.id_producto
    r = api_real.post("/auth/login", json={"email": email, "password": CLAVE})
    assert r.status_code == 200, r.text
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    api_real.app.state.reloj = RelojFijo(a_instante(caso["compra"]))
    r = api_real.post("/negocio/ventas", headers={**h, "Idempotency-Key": "corte-concurrente"}, json={
        "id_cliente": id_cliente, "items": [{"id_producto": id_producto, "cantidad": "1.00"}], "modalidad": "UNICO"})
    assert r.status_code == 201, r.text
    api_real.app.state.reloj = RelojFijo(CORTE_UTC)
    original = cortes.generar
    barrera = threading.Barrier(2)

    def sincronizar(*args, **kwargs):
        barrera.wait(timeout=15)  # ambas peticiones compiten antes del cerrojo del cliente
        return original(*args, **kwargs)

    monkeypatch.setattr(cortes, "generar", sincronizar)
    respuestas = _en_paralelo(*(lambda: api_real.post("/negocio/cortes", headers=h) for _ in range(2)))
    assert all(r is not None and r.status_code == 200 for r in respuestas)
    assert sorted(len(r.json()["generados"]) for r in respuestas) == [0, 2]
    assert sum(r.json()["existentes"] for r in respuestas) == 2
    with Session(motor) as s:
        assert s.scalar(select(func.count()).select_from(EstadoCuenta).where(
            EstadoCuenta.id_cliente == id_cliente, EstadoCuenta.fecha_corte == CORTE_UTC)) == 1
        assert s.scalar(select(func.count()).select_from(EstadoCuentaDetalle).where(
            EstadoCuentaDetalle.id_cliente == id_cliente)) == 2
        assert s.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.id_negocio == id_negocio, Auditoria.accion == "CORTE")) == 2


def test_mismo_vencimiento_se_ordena_por_fecha_de_compra(entorno_api, esc):
    """Enunciado, punto 6, y 7.12: el listado ordena las compras por fecha, no por orden de registro."""
    caso = CASOS_PAGO_UNICO["TEA-02"]
    tardia, h, _ = crear_venta(entorno_api, esc, {**caso, "compra": datetime(2026, 9, 20, 16, 0)})
    producto = crear_producto(entorno_api.sesion, esc.negocio_a, "ORDEN_TEMPRANA", str(caso["monto"]))
    entorno_api.sesion.commit()
    fijar(entorno_api, datetime(2026, 9, 12, 10, 0))
    r = entorno_api.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": "orden-temprana"}, json={
        "id_cliente": esc.cliente_a1.id_cliente,
        "items": [{"id_producto": producto.id_producto, "cantidad": "1.00"}], "modalidad": "UNICO"})
    assert r.status_code == 201, r.text
    temprana = r.json()
    assert tardia["id_venta"] < temprana["id_venta"]          # registrada antes, comprada después
    assert tardia["fecha_pago_ciclo"] == temprana["fecha_pago_ciclo"] == "2026-10-05"
    fijar(entorno_api, CORTE)
    resumen = generar(entorno_api, h)
    assert len(resumen["generados"]) == 2
    filas = detalle(entorno_api, h, resumen["generados"][0])["detalles"]
    s = entorno_api.sesion
    s.expire_all()
    ventas_en_orden = [s.get(ObligacionPago, f["id_obligacion"]).id_venta for f in filas]
    assert ventas_en_orden == [temprana["id_venta"], tardia["id_venta"]]
    assert [f["orden"] for f in filas] == [1, 2]
