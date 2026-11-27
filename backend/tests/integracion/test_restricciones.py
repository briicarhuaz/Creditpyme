"""Restricciones, aislamiento por negocio, precisión decimal y zona horaria."""

from datetime import date, datetime, time, timezone
from decimal import Decimal as D

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, StatementError

from app.db.modelos import (
    Auditoria,
    CondicionCredito,
    DetalleVenta,
    EstadoCuenta,
    MovimientoCuenta,
    ObligacionPago,
    Pago,
    Usuario,
    Venta,
)
from app.finanzas import determinar_ciclo
from app.tiempo import a_hora_local, a_instante

from .datos import HASH_FICTICIO, crear_cliente, crear_condicion, crear_negocio, crear_producto, registrar_venta

pytestmark = pytest.mark.integracion


def violacion(sesion, restriccion: str, accion):
    """Ejecuta ``accion`` en un punto de guardado y exige que PostgreSQL la rechace con ``restriccion``."""
    with pytest.raises((IntegrityError, DBAPIError)) as exc:
        with sesion.begin_nested():
            accion()
            sesion.flush()
    nombre = getattr(getattr(exc.value.orig, "diag", None), "constraint_name", None)
    assert nombre == restriccion, f"se esperaba {restriccion}, PostgreSQL informó {nombre}: {exc.value.orig}"


@pytest.fixture
def base(sesion):
    """Dos negocios con un cliente, una condición y un producto cada uno, y una venta TEA-01 en el negocio A."""
    a = crear_negocio(sesion, "A", "20111111111")
    b = crear_negocio(sesion, "B", "20222222222")
    ca, cb = crear_cliente(sesion, a), crear_cliente(sesion, b)
    conda, condb = crear_condicion(sesion, ca), crear_condicion(sesion, cb)
    pa, pb = crear_producto(sesion, a, "P1", "2840.00"), crear_producto(sesion, b, "P1", "100.00")
    venta, _ = registrar_venta(sesion, a, ca, conda, [(pa, D("1"))], "CUOTAS", datetime(2026, 9, 5, 10, 0), 6)
    return dict(a=a, b=b, ca=ca, cb=cb, conda=conda, condb=condb, pa=pa, pb=pb, venta=venta)


def _venta(b, **cambios):
    datos = dict(
        id_negocio=b["a"].id_negocio, id_cliente=b["ca"].id_cliente, id_condicion=b["conda"].id_condicion,
        fecha_hora_venta=datetime(2026, 9, 5, 15, 0, tzinfo=timezone.utc), modalidad_financiamiento="CUOTAS",
        num_cuotas=6, dias_gracia=30, monto_venta=D("2840.00"), monto_financiado=D("2899.97"),
        tasa_aplicada=D("2.111642175"), fecha_corte_ciclo=datetime(2026, 10, 1, 4, 59, tzinfo=timezone.utc),
        fecha_pago_ciclo=date(2026, 10, 5),
    )
    datos.update(cambios)
    return Venta(**datos)


# ---------------- Aislamiento por negocio ----------------

def test_no_se_vende_un_producto_de_otro_negocio(sesion, base):
    v = base["venta"]
    violacion(sesion, "fk_detalle_venta_producto_negocio", lambda: sesion.add(DetalleVenta(
        id_negocio=base["a"].id_negocio, id_venta=v.id_venta, id_producto=base["pb"].id_producto,
        cantidad=D("1"), precio_unitario=D("100.00"), subtotal=D("100.00"))))


def test_no_se_registra_una_venta_a_un_cliente_de_otro_negocio(sesion, base):
    violacion(sesion, "fk_venta_cliente_negocio", lambda: sesion.add(
        _venta(base, id_cliente=base["cb"].id_cliente, id_condicion=base["condb"].id_condicion)))


def test_la_condicion_de_la_venta_debe_ser_del_mismo_cliente(sesion, base):
    violacion(sesion, "fk_venta_condicion_cliente", lambda: sesion.add(_venta(base, id_condicion=base["condb"].id_condicion)))


def test_no_se_paga_una_obligacion_desde_otro_negocio(sesion, base):
    ob = base["venta"].obligaciones[0]
    violacion(sesion, "fk_pago_obligacion_cliente", lambda: sesion.add(Pago(
        id_negocio=base["b"].id_negocio, id_cliente=base["cb"].id_cliente, id_obligacion=ob.id_obligacion,
        fecha_pago=datetime.now(timezone.utc),
        monto_pagado=D("519.67"), monto_interes_moratorio=D("0"), monto_interes_compensatorio=D("61.24"),
        monto_capital=D("458.43"), excedente=D("0"))))


def test_el_mismo_codigo_de_producto_en_negocios_distintos_es_valido(sesion, base):
    assert base["pa"].codigo == base["pb"].codigo


# ---------------- Reglas del diccionario y del enunciado ----------------

def _pago(ob, **cambios):
    datos = dict(id_negocio=ob.id_negocio, id_cliente=ob.id_cliente, id_obligacion=ob.id_obligacion,
                 fecha_pago=datetime.now(timezone.utc),
                 monto_pagado=D("519.67"), monto_interes_moratorio=D("0.00"), monto_interes_compensatorio=D("61.24"),
                 monto_capital=D("458.43"), excedente=D("0.00"))
    datos.update(cambios)
    return Pago(**datos)


def test_un_solo_pago_por_obligacion(sesion, base):
    ob = base["venta"].obligaciones[0]
    sesion.add(_pago(ob))
    sesion.flush()
    violacion(sesion, "uq_pago_id_obligacion", lambda: sesion.add(_pago(ob)))


def test_la_imputacion_del_pago_debe_cuadrar(sesion, base):
    ob = base["venta"].obligaciones[0]
    violacion(sesion, "ck_pago_imputacion_cuadra", lambda: sesion.add(_pago(ob, monto_pagado=D("500.00"))))


def test_una_sola_condicion_activa_por_cliente(sesion, base):
    violacion(sesion, "ux_condicion_activa", lambda: crear_condicion(sesion, base["ca"]))
    # Cierre de vigencia (único cambio que admite el trigger de inmutabilidad, 0002).
    base["conda"].estado_condicion = "HISTORICA"
    base["conda"].fecha_fin_vigencia = datetime.now(timezone.utc)
    sesion.flush()
    nueva = crear_condicion(sesion, base["ca"])  # con la anterior como histórica, se admite
    assert nueva.estado_condicion == "ACTIVA"


def test_historica_requiere_fin_de_vigencia(sesion, base):
    violacion(sesion, "ck_condicion_credito_vigencia_coherente",
              lambda: setattr(base["conda"], "estado_condicion", "HISTORICA"))


@pytest.mark.parametrize("campo, valor", [
    ("limite_credito", D("1.00")), ("valor_tasa_compensatoria", D("99")), ("dia_corte", 15),
    ("moneda", "USD"), ("hora_corte", time(18, 0)), ("plazo_maximo_meses", 3),
])
def test_condicion_no_se_modifica_retroactivamente(sesion, base, campo, valor):
    """Trigger trg_condicion_inmutable (0002): cambiar las condiciones exige registrar una versión nueva."""
    with pytest.raises(DBAPIError, match="no se modifica"):
        with sesion.begin_nested():
            setattr(base["conda"], campo, valor)
            sesion.flush()


def test_condicion_historica_no_se_reactiva_ni_se_borra(sesion, base):
    base["conda"].estado_condicion = "HISTORICA"
    base["conda"].fecha_fin_vigencia = datetime.now(timezone.utc)
    sesion.flush()
    with pytest.raises(DBAPIError, match="histórica no se modifica"):
        with sesion.begin_nested():
            sesion.execute(text("UPDATE condicion_credito SET estado_condicion = 'ACTIVA', fecha_fin_vigencia = NULL "
                                "WHERE id_condicion = :c"), {"c": base["conda"].id_condicion})
    with pytest.raises(DBAPIError, match="no se eliminan"):
        with sesion.begin_nested():
            sesion.execute(text("DELETE FROM condicion_credito WHERE id_condicion = :c"),
                           {"c": base["condb"].id_condicion})


def _condicion_sql(sesion, base, **cambios):
    """INSERT directo de una condición (para probar los CHECK sin pasar por el modelo)."""
    datos = dict(id_cliente=base["cb"].id_cliente, moneda="PEN", limite_credito=D("100.00"), plazo_maximo_meses=6,
                 tipo_tasa_compensatoria="EFECTIVA", valor_tasa_compensatoria=D("10"),
                 periodo_tasa_compensatoria="ANUAL", frecuencia_capitalizacion=None,
                 tipo_tasa_moratoria="EFECTIVA", valor_tasa_moratoria=D("1"), periodo_tasa_moratoria="MENSUAL",
                 frecuencia_capitalizacion_moratoria=None, dia_corte=30, dia_pago=5, estado_condicion="HISTORICA",
                 fecha_fin_vigencia=datetime.now(timezone.utc))
    datos.update(cambios)
    sesion.add(CondicionCredito(**datos))


def test_tasa_nominal_requiere_capitalizacion(sesion, base):
    violacion(sesion, "ck_condicion_credito_nominal_con_cap",
              lambda: _condicion_sql(sesion, base, tipo_tasa_compensatoria="NOMINAL", frecuencia_capitalizacion=None))
    violacion(sesion, "ck_condicion_credito_nominal_mora_con_cap",
              lambda: _condicion_sql(sesion, base, tipo_tasa_moratoria="NOMINAL",
                                     frecuencia_capitalizacion_moratoria=None))


def test_periodos_validos_incluido_cuatrimestral(sesion, base):
    _condicion_sql(sesion, base, periodo_tasa_compensatoria="CUATRIMESTRAL")  # 13 caracteres: VARCHAR(12) no lo admitía
    sesion.flush()
    violacion(sesion, "ck_condicion_credito_periodo_tasa_comp",
              lambda: _condicion_sql(sesion, base, periodo_tasa_compensatoria="SEMANAL"))


@pytest.mark.parametrize("campo, valor, restriccion", [
    ("monto_total", D("519.68"), "ck_obligacion_pago_monto_total"),
    ("saldo_pendiente", D("2441.55"), "ck_obligacion_pago_saldo_cuadra"),
    ("amortizacion", D("-1.00"), "ck_obligacion_pago_amortizacion"),
])
def test_cuadre_de_cada_cuota(sesion, base, campo, valor, restriccion):
    violacion(sesion, restriccion, lambda: setattr(base["venta"].obligaciones[0], campo, valor))


def test_numero_de_cuota_unico_por_venta(sesion, base):
    o = base["venta"].obligaciones[0]
    violacion(sesion, "uq_obligacion_pago_id_venta_numero_cuota", lambda: sesion.add(ObligacionPago(
        id_negocio=o.id_negocio, id_cliente=o.id_cliente, id_venta=o.id_venta, tipo_obligacion="CUOTA", numero_cuota=1,
        fecha_vencimiento=o.fecha_vencimiento, saldo_inicial=D("1.00"), interes_compensatorio=D("0.00"),
        amortizacion=D("1.00"), monto_total=D("1.00"), saldo_pendiente=D("0.00"))))


def test_p_y_p_prima(sesion, base):
    """P' >= P siempre; en pago único P' = P (6.3.7 y 7.11)."""
    violacion(sesion, "ck_venta_financiado_no_menor", lambda: sesion.add(_venta(base, monto_financiado=D("2800.00"))))
    violacion(sesion, "ck_venta_unico_sin_gracia", lambda: sesion.add(
        _venta(base, modalidad_financiamiento="UNICO", num_cuotas=1)))
    violacion(sesion, "ck_venta_unico_una_cuota", lambda: sesion.add(
        _venta(base, modalidad_financiamiento="UNICO", monto_financiado=D("2840.00"), num_cuotas=6)))


def test_subtotal_igual_a_cantidad_por_precio(sesion, base):
    v = base["venta"]
    violacion(sesion, "ck_detalle_venta_subtotal", lambda: sesion.add(DetalleVenta(
        id_negocio=v.id_negocio, id_venta=v.id_venta, id_producto=base["pa"].id_producto,
        cantidad=D("0.5"), precio_unitario=D("0.01"), subtotal=D("0.00"))))
    sesion.add(DetalleVenta(id_negocio=v.id_negocio, id_venta=v.id_venta, id_producto=base["pa"].id_producto,
                            cantidad=D("0.5"), precio_unitario=D("0.01"), subtotal=D("0.01")))  # medio hacia arriba
    sesion.flush()


def test_total_del_listado_debe_cuadrar(sesion, base):
    violacion(sesion, "ck_estado_cuenta_total_cuadra", lambda: sesion.add(EstadoCuenta(
        id_negocio=base["a"].id_negocio, id_cliente=base["ca"].id_cliente,
        fecha_corte=a_instante(datetime(2026, 10, 30, 23, 59)), fecha_pago=date(2026, 11, 5),
        total_capital=D("458.43"), total_compensatorio=D("61.24"), total_moratorio=D("0"), total_pagar=D("519.00"))))


def test_movimiento_de_pago_requiere_su_pago(sesion, base):
    violacion(sesion, "ck_movimiento_cuenta_pago_referenciado", lambda: sesion.add(MovimientoCuenta(
        id_negocio=base["a"].id_negocio, id_cliente=base["ca"].id_cliente, tipo_movimiento="PAGO",
        monto=D("1.00"), saldo_resultante=D("0.00"))))


@pytest.mark.parametrize("ruc", ["2012345678", "2012345678A", "20 12345678"])
def test_ruc_de_11_digitos(sesion, ruc):
    violacion(sesion, "ck_negocio_ruc_formato", lambda: crear_negocio(sesion, "X", ruc))


def test_ruc_de_mas_de_11_caracteres_lo_rechaza_la_longitud(sesion):
    with pytest.raises(DBAPIError, match="value too long"):
        with sesion.begin_nested():
            crear_negocio(sesion, "X", "201234567890")


def test_correo_unico_sin_distinguir_mayusculas_y_con_formato(sesion):
    sesion.add(Usuario(email="Rosa@Correo.pe", password_hash=HASH_FICTICIO, rol="CLIENTE"))
    sesion.flush()
    violacion(sesion, "ux_usuario_email_minusculas",
              lambda: sesion.add(Usuario(email="rosa@correo.pe", password_hash=HASH_FICTICIO, rol="CLIENTE")))
    violacion(sesion, "ck_usuario_email_formato",
              lambda: sesion.add(Usuario(email="sin-arroba", password_hash=HASH_FICTICIO, rol="CLIENTE")))


def test_fecha_de_baja_no_anterior_a_la_afiliacion(sesion, base):
    violacion(sesion, "ck_negocio_fecha_baja", lambda: setattr(base["a"], "fecha_baja", date(2000, 1, 1)))


# ---------------- Auditoría inalterable ----------------

def test_auditoria_solo_admite_inserciones(sesion, base):
    reg = Auditoria(id_usuario=base["a"].id_usuario_admin, id_negocio=base["a"].id_negocio, entidad="venta",
                    id_registro=base["venta"].id_venta, accion="VENTA", detalle={"ok": True})
    sesion.add(reg)
    sesion.flush()
    for sql in (f"UPDATE auditoria SET accion = 'BAJA' WHERE id_auditoria = {reg.id_auditoria}",
                f"DELETE FROM auditoria WHERE id_auditoria = {reg.id_auditoria}",
                "TRUNCATE auditoria"):
        with pytest.raises(DBAPIError, match="inalterable"):
            with sesion.begin_nested():
                sesion.execute(text(sql))
    assert sesion.get(Auditoria, reg.id_auditoria).accion == "VENTA"


# ---------------- Precisión decimal ----------------

def test_precision_de_importes_y_tasas_ida_y_vuelta(sesion, base):
    _condicion_sql(sesion, base, valor_tasa_compensatoria=D("2.111642237"),  # 9 decimales en porcentaje
                   limite_credito=D("9999999999.99"))                        # máximo de NUMERIC(12,2)
    sesion.flush()
    sesion.expire_all()
    leido = sesion.scalars(select(CondicionCredito).where(CondicionCredito.limite_credito == D("9999999999.99"))).one()
    assert leido.valor_tasa_compensatoria == D("2.111642237")
    assert leido.limite_credito == D("9999999999.99")
    assert type(leido.limite_credito) is D
    suma = sesion.scalar(text("SELECT sum(amortizacion) FROM obligacion_pago WHERE id_venta = :v"),
                         {"v": base["venta"].id_venta})
    assert suma == D("2899.97")  # la suma en SQL tampoco pierde precisión


@pytest.mark.parametrize("valor, error", [(519.67, TypeError), (D("519.675"), ValueError)])
def test_se_rechaza_float_y_decimales_de_mas_antes_de_que_postgresql_redondee(sesion, base, valor, error):
    base["conda"].limite_credito = valor
    with pytest.raises(StatementError) as exc:
        sesion.flush()
    assert isinstance(exc.value.orig, error)
    sesion.rollback()


def test_postgresql_si_redondearia_en_silencio(sesion):
    """Evidencia del riesgo que evitan los tipos estrictos: NUMERIC(12,2) redondea 1.005 a 1.01 sin error."""
    assert sesion.scalar(text("SELECT CAST('1.005' AS NUMERIC(12,2))")) == D("1.01")


def test_desbordamiento_de_importe(sesion, base):
    base["conda"].limite_credito = D("10000000000.00")  # 11 dígitos enteros > NUMERIC(12,2)
    with pytest.raises(DBAPIError, match="numeric field overflow"):
        sesion.flush()
    sesion.rollback()


# ---------------- Fechas, horas y zona horaria ----------------

def test_conversion_entre_hora_local_y_utc():
    """Solo la conversión: 10:00 en Lima (UTC-5, sin horario de verano) = 15:00 UTC, ida y vuelta."""
    local = datetime(2026, 10, 31, 10, 0)
    instante = a_instante(local, "America/Lima")
    assert instante == datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc)
    assert a_hora_local(instante, "America/Lima") == local


def test_venta_tea05_guarda_el_ciclo_calculado_con_la_hora_local(sesion, base):
    """TEA-05: compra el 31/10/2026 a las 10:00 (Lima), después del corte del 30/10 23:59 -> ciclo de noviembre.

    Se guarda una venta completa y se comparan sus fechas ALMACENADAS con los valores del Hito 1 (Tabla 18).
    """
    a, ca, conda = base["a"], base["ca"], base["conda"]
    prod = crear_producto(sesion, a, "TEA05", "1000.00")
    venta, _ = registrar_venta(sesion, a, ca, conda, [(prod, D("1"))], "CUOTAS", datetime(2026, 10, 31, 10, 0), 3,
                               credito_utilizado=D("2899.97"))
    sesion.flush()
    sesion.expire_all()
    v = sesion.get(Venta, venta.id_venta)
    assert v.fecha_hora_venta == datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc)
    assert a_hora_local(v.fecha_corte_ciclo, a.zona_horaria) == datetime(2026, 11, 30, 23, 59)
    assert v.fecha_pago_ciclo == date(2026, 12, 5)
    assert v.dias_gracia == 35
    assert (v.monto_venta, v.monto_financiado) == (D("1000.00"), D("1024.68"))
    assert [o.fecha_vencimiento for o in v.obligaciones] == [date(2027, 1, 5), date(2027, 2, 5), date(2027, 3, 5)]
    assert [o.monto_total for o in v.obligaciones] == [D("356.09"), D("356.09"), D("356.08")]
    # La hora local leída de la base reproduce el ciclo con el motor
    local = a_hora_local(v.fecha_hora_venta, a.zona_horaria)
    assert determinar_ciclo(local, conda.dia_corte, conda.hora_corte, conda.dia_pago).fecha_pago == v.fecha_pago_ciclo


@pytest.mark.parametrize("hora, pago_esperado", [(time(23, 59, 0), date(2026, 11, 5)), (time(23, 59, 1), date(2026, 12, 5))])
def test_ambos_lados_de_la_hora_de_corte_persistidos(sesion, base, hora, pago_esperado):
    """7.8: compra exactamente a la hora de corte -> ciclo actual; un segundo después -> siguiente."""
    prod = crear_producto(sesion, base["a"], "CORTE", "100.00")
    venta, _ = registrar_venta(sesion, base["a"], base["ca"], base["conda"], [(prod, D("1"))], "UNICO",
                               datetime.combine(date(2026, 10, 30), hora), credito_utilizado=D("2899.97"))
    assert venta.fecha_pago_ciclo == pago_esperado


def test_la_hora_de_corte_es_local_y_el_corte_se_guarda_como_instante(sesion, base):
    v = sesion.get(Venta, base["venta"].id_venta)
    assert base["conda"].hora_corte == time(23, 59)
    # Corte del 30/09/2026 a las 23:59 en Lima = 01/10/2026 04:59 UTC
    assert v.fecha_corte_ciclo == datetime(2026, 10, 1, 4, 59, tzinfo=timezone.utc)


def test_se_rechazan_instantes_sin_zona_horaria(sesion, base):
    base["venta"].fecha_hora_venta = datetime(2026, 9, 5, 10, 0)
    with pytest.raises(StatementError) as exc:
        sesion.flush()
    assert isinstance(exc.value.orig, ValueError)
    sesion.rollback()


def test_la_sesion_trabaja_en_utc(sesion):
    assert sesion.scalar(text("SHOW timezone")) == "UTC"
