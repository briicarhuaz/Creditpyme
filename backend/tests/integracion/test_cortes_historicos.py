"""Reconstrucción al instante del corte, independiente del día de ejecución."""

from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest
from alembic import command
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.db.modelos import EstadoCuenta, ObligacionPago
from app.finanzas.pagos import Obligacion, liquidar_obligacion
from app.tiempo import a_instante

from ..casos_hito1 import CASOS_PAGO_UNICO
from .api_datos import poblar
from .conftest import cabeza_migraciones, configuracion_alembic
from .test_cortes import CORTE, detalle, fijar, generar
from .test_gestion_clientes_condiciones import TEA_01
from .test_pagos import crear_venta, pagar

pytestmark = pytest.mark.integracion


@pytest.fixture
def cuenta(entorno_api):
    esc = poblar(entorno_api.sesion)
    venta, h, obligaciones = crear_venta(entorno_api, esc)
    return esc, venta, h, obligaciones[0]


def estados(entorno, h):
    id_negocio = entorno.http.get("/negocio/actual", headers=h).json()["id_negocio"]
    return {fila.fecha_corte: detalle(entorno, h, fila.id_estado_cuenta)
            for fila in entorno.sesion.scalars(select(EstadoCuenta).where(
                EstadoCuenta.id_negocio == id_negocio).order_by(EstadoCuenta.fecha_corte))}


def liquidacion(obligacion, local):
    return liquidar_obligacion(
        Obligacion(D(obligacion["amortizacion"]), D(obligacion["interes_compensatorio"]),
                   datetime.fromisoformat(obligacion["fecha_vencimiento"]).date()),
        local.date(), CASOS_PAGO_UNICO["TEA-02"]["mora"],
    )


def test_pago_posterior_no_borra_la_deuda_del_corte(entorno_api, cuenta):
    _, _, h, o = cuenta
    fecha_pago = datetime(2026, 11, 10, 12)
    fijar(entorno_api, fecha_pago)
    assert pagar(entorno_api, h, o, liquidacion(o, fecha_pago).total_exigible).status_code == 201
    fijar(entorno_api, datetime(2026, 11, 20, 12))
    generar(entorno_api, h)
    historicos = estados(entorno_api, h)
    assert set(historicos) == {a_instante(datetime(2026, 9, 30, 23, 59)), a_instante(CORTE)}
    octubre = historicos[a_instante(CORTE)]
    assert [d["id_obligacion"] for d in octubre["detalles"]] == [o["id_obligacion"]]
    assert D(octubre["total_pagar"]) == liquidacion(o, CORTE).total_exigible
    assert D(octubre["total_moratorio"]) < liquidacion(o, fecha_pago).interes_moratorio
    assert entorno_api.sesion.get(ObligacionPago, o["id_obligacion"]).estado == "PAGADA"


@pytest.mark.parametrize("desfase", [-1, 1])
def test_pago_antes_o_despues_del_instante_exacto(entorno_api, cuenta, desfase):
    _, _, h, o = cuenta
    fecha_pago = CORTE + timedelta(microseconds=desfase)
    fijar(entorno_api, fecha_pago)
    assert pagar(entorno_api, h, o, liquidacion(o, fecha_pago).total_exigible).status_code == 201
    fijar(entorno_api, datetime(2026, 11, 1, 12))
    generar(entorno_api, h)
    historicos = estados(entorno_api, h)
    assert (a_instante(CORTE) in historicos) == (desfase > 0)
    # El pago de octubre no elimina la obligación de septiembre.
    assert a_instante(datetime(2026, 9, 30, 23, 59)) in historicos


def test_recupera_meses_omitidos_sin_duplicar_y_con_mora_de_cada_corte(entorno_api, cuenta):
    _, _, h, o = cuenta
    fijar(entorno_api, datetime(2027, 1, 1, 12))
    resumen = generar(entorno_api, h)
    cortes = [datetime(2026, mes, 30, 23, 59) for mes in (9, 10, 11, 12)]
    historicos = estados(entorno_api, h)
    assert len(resumen["generados"]) == 4
    assert set(historicos) == {a_instante(c) for c in cortes}
    for corte in cortes:
        assert D(historicos[a_instante(corte)]["total_pagar"]) == liquidacion(o, corte).total_exigible
        assert historicos[a_instante(corte)]["fecha_pago"] == (
            "2027-01-05" if corte.month == 12 else f"2026-{corte.month + 1:02}-05")
    assert generar(entorno_api, h)["generados"] == []
    assert estados(entorno_api, h) == historicos


def test_cambiar_tasas_despues_no_recalcula_la_venta_original(entorno_api, cuenta):
    esc, _, h, o = cuenta
    fijar(entorno_api, datetime(2026, 11, 10, 12))
    r = entorno_api.http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones", headers=h,
                             json={**TEA_01, "tasa_moratoria": {
                                 "tipo": "EFECTIVA", "valor": "20", "periodo": "MENSUAL"}})
    assert r.status_code == 201, r.text
    generar(entorno_api, h)
    octubre = estados(entorno_api, h)[a_instante(CORTE)]
    assert D(octubre["total_moratorio"]) == liquidacion(o, CORTE).interes_moratorio


def test_venta_posterior_no_se_filtra_a_un_corte_historico(entorno_api, cuenta):
    _, _, h, _ = cuenta
    # Cambiar solo el reloj de referencia nunca debe introducir ventas futuras.
    fijar(entorno_api, datetime(2026, 8, 30, 23, 59))
    assert generar(entorno_api, h)["generados"] == []
    assert estados(entorno_api, h) == {}


def test_pago_tardio_no_modifica_estados_existentes_al_recuperar_meses(entorno_api, cuenta):
    _, _, h, o = cuenta
    fijar(entorno_api, datetime(2026, 9, 30, 23, 59))
    generar(entorno_api, h)
    anteriores = estados(entorno_api, h)
    fecha_pago = datetime(2026, 12, 10, 12)
    fijar(entorno_api, fecha_pago)
    assert pagar(entorno_api, h, o, liquidacion(o, fecha_pago).total_exigible).status_code == 201
    generar(entorno_api, h)
    posteriores = estados(entorno_api, h)
    assert len(posteriores) == 3
    assert all(posteriores[fecha] == estado for fecha, estado in anteriores.items())
    assert a_instante(datetime(2026, 12, 30, 23, 59)) not in posteriores


def nueva_venta(entorno, cuenta, **cambios):
    esc, venta, h, _ = cuenta
    fijar(entorno, datetime(2026, 10, 10, 12))
    r = entorno.http.post(f"/negocio/clientes/{esc.cliente_a1.id_cliente}/condiciones", headers=h,
                         json={**TEA_01, **cambios})
    assert r.status_code == 201, r.text
    r = entorno.http.post("/negocio/ventas", headers={**h, "Idempotency-Key": "calendario-nuevo"}, json={
        "id_cliente": esc.cliente_a1.id_cliente, "modalidad": "UNICO",
        "items": [{"id_producto": venta["detalles"][0]["id_producto"], "cantidad": "1.00"}]})
    assert r.status_code == 201, r.text
    creada = r.json()
    creada["id_obligacion"] = entorno.sesion.scalar(select(ObligacionPago.id_obligacion).where(
        ObligacionPago.id_venta == creada["id_venta"]))
    return creada


def test_transicion_conserva_el_calendario_de_cada_venta(entorno_api, cuenta):
    _, _, h, original = cuenta
    nueva = nueva_venta(entorno_api, cuenta, dia_corte=20, hora_corte="18:00", dia_pago=25)
    fijar(entorno_api, datetime(2026, 11, 1, 12))
    generar(entorno_api, h)
    historicos = estados(entorno_api, h)
    assert set(historicos) == {a_instante(datetime(2026, 9, 30, 23, 59)),
                              a_instante(datetime(2026, 10, 20, 18)), a_instante(CORTE)}
    octubre_original = historicos[a_instante(CORTE)]
    octubre_nuevo = historicos[a_instante(datetime(2026, 10, 20, 18))]
    assert [d["id_obligacion"] for d in octubre_original["detalles"]] == [original["id_obligacion"]]
    assert octubre_original["fecha_pago"] == "2026-11-05"
    assert [d["id_obligacion"] for d in octubre_nuevo["detalles"]] == [nueva["id_obligacion"]]
    assert octubre_nuevo["fecha_pago"] == "2026-10-25"
    assert D(octubre_original["total_pagar"]) == liquidacion(original, CORTE).total_exigible


def test_mismo_instante_con_distintos_dias_de_pago_no_mezcla_calendarios(entorno_api, cuenta):
    esc, _, h, original = cuenta
    nueva = nueva_venta(entorno_api, cuenta, dia_pago=15)
    fijar(entorno_api, CORTE)
    generar(entorno_api, h)
    s = entorno_api.sesion
    filas = s.scalars(select(EstadoCuenta).where(
        EstadoCuenta.id_cliente == esc.cliente_a1.id_cliente, EstadoCuenta.fecha_corte == a_instante(CORTE),
    ).order_by(EstadoCuenta.fecha_pago)).all()
    assert [(e.fecha_pago.day, e.moneda) for e in filas] == [(5, "PEN"), (15, "PEN")]
    assert [d.id_obligacion for d in filas[0].detalles] == [original["id_obligacion"]]
    assert [d.id_obligacion for d in filas[1].detalles] == [nueva["id_obligacion"]]
    assert generar(entorno_api, h) == {"generados": [], "existentes": 3, "sin_deuda": 0}
    # No se destruyen fotografías para volver al esquema que solo permitía una.
    with pytest.raises(IntegrityError):
        with s.begin_nested():
            command.downgrade(configuracion_alembic(s.connection()), "0004")
    assert s.execute(text("SELECT version_num FROM alembic_version")).scalar() == cabeza_migraciones()
    assert s.get(EstadoCuenta, filas[1].id_estado_cuenta) is not None


def test_migracion_preserva_fotografias_previas_sin_inventar_moneda(entorno_api, cuenta):
    _, _, h, _ = cuenta
    fijar(entorno_api, datetime(2026, 9, 30, 23, 59))
    identificador = generar(entorno_api, h)["generados"][0]
    s = entorno_api.sesion
    cfg = configuracion_alembic(s.connection())
    command.downgrade(cfg, "0004")
    anterior = s.execute(text("SELECT to_jsonb(e) FROM estado_cuenta e WHERE id_estado_cuenta=:id"),
                         {"id": identificador}).scalar()
    command.upgrade(cfg, "0005")
    posterior = s.execute(text("SELECT to_jsonb(e) - 'moneda' FROM estado_cuenta e WHERE id_estado_cuenta=:id"),
                          {"id": identificador}).scalar()
    assert posterior == anterior
    s.expire_all()
    assert detalle(entorno_api, h, identificador)["moneda"] is None
    assert generar(entorno_api, h) == {"generados": [], "existentes": 1, "sin_deuda": 0}
    with pytest.raises(IntegrityError, match="inalterable"):
        with s.begin_nested():
            s.execute(text("UPDATE estado_cuenta SET moneda='PEN' WHERE id_estado_cuenta=:id"), {"id": identificador})


def test_historial_de_pago_incompleto_se_rechaza_sin_fotografias_ficticias(entorno_api, cuenta):
    _, _, h, o = cuenta
    s = entorno_api.sesion
    s.get(ObligacionPago, o["id_obligacion"]).estado = "PAGADA"
    s.commit()
    fijar(entorno_api, CORTE)
    r = entorno_api.http.post("/negocio/cortes", headers=h)
    assert r.status_code == 409, r.text
    assert r.json()["error"]["codigo"] == "HISTORIA_CORTE_INCONSISTENTE"
    assert estados(entorno_api, h) == {}


def test_cambio_incompatible_de_zona_no_reinterpreta_los_cortes(entorno_api, cuenta):
    esc, _, h, _ = cuenta
    esc.negocio_a.zona_horaria = "UTC"
    entorno_api.sesion.commit()
    fijar(entorno_api, CORTE)
    r = entorno_api.http.post("/negocio/cortes", headers=h)
    assert r.status_code == 409, r.text
    assert r.json()["error"]["codigo"] == "HISTORIA_CORTE_INCONSISTENTE"
    assert estados(entorno_api, h) == {}
