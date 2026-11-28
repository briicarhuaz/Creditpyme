"""Resumen de cartera del negocio para la pantalla de inicio (prototipo aprobado, negocio/panel).

Todo se obtiene con consultas agregadas (RNF-05), sin escribir nada. Las reglas son las mismas
que en el resto de la API:
- Capital por cobrar = suma de la amortización de las obligaciones no pagadas (igual que el
  crédito utilizado de /clientes/credito).
- Una obligación no pagada con vencimiento anterior a la fecha local del negocio está vencida
  (la consulta deriva el estado sin escribir sobre el cronograma, como en pagos.presentar_obligacion).
- Cobros próximos = obligaciones no pagadas que vencen entre hoy y hoy + 30 días.
Los importes se separan por moneda: un negocio puede tener cuentas en PEN y en USD.
"""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.db.modelos import Cliente, CondicionCredito, ObligacionPago, Venta
from app.servicios.reloj import Reloj
from app.tiempo import a_hora_local

DIAS_PROXIMOS = 30
CERO = Decimal("0.00")


def resumen_negocio(sesion: Session, ctx: Contexto, reloj: Reloj) -> dict:
    negocio = ctx.negocio
    id_negocio = negocio.id_negocio
    hoy = a_hora_local(reloj.ahora(), negocio.zona_horaria).date()
    hasta = hoy + timedelta(days=DIAS_PROXIMOS)

    total, activos = sesion.execute(
        select(func.count(), func.count().filter(Cliente.estado_cliente == "ACTIVO"))
        .where(Cliente.id_negocio == id_negocio)).one()

    # Línea total y disponible por moneda, a partir de las condiciones ACTIVAS.
    lineas = dict(sesion.execute(
        select(CondicionCredito.moneda, func.sum(CondicionCredito.limite_credito))
        .join(Cliente, Cliente.id_cliente == CondicionCredito.id_cliente)
        .where(Cliente.id_negocio == id_negocio, CondicionCredito.estado_condicion == "ACTIVA")
        .group_by(CondicionCredito.moneda)).all())

    no_pagada = (ObligacionPago.id_negocio == id_negocio) & (ObligacionPago.estado != "PAGADA")
    moneda = CondicionCredito.moneda
    base = (select(moneda)
            .select_from(ObligacionPago)
            .join(Venta, Venta.id_venta == ObligacionPago.id_venta)
            .join(CondicionCredito, CondicionCredito.id_condicion == Venta.id_condicion)
            .where(no_pagada))
    vencida = ObligacionPago.fecha_vencimiento < hoy
    proxima = ObligacionPago.fecha_vencimiento.between(hoy, hasta)
    filas = sesion.execute(base.add_columns(
        func.sum(ObligacionPago.amortizacion),
        func.count(func.distinct(ObligacionPago.id_cliente)),
        func.count().filter(vencida),
        func.coalesce(func.sum(case((vencida, ObligacionPago.monto_total))), 0),
        func.count().filter(proxima),
        func.coalesce(func.sum(case((proxima, ObligacionPago.monto_total))), 0),
    ).group_by(moneda)).all()

    carteras = {}
    for mon, capital, deudores, n_venc, monto_venc, n_prox, monto_prox in filas:
        carteras[mon] = {"moneda": mon, "capital_por_cobrar": capital or CERO, "clientes_con_deuda": deudores,
                         "obligaciones_vencidas": n_venc, "monto_vencido": Decimal(monto_venc),
                         "cuotas_proximas": n_prox, "monto_proximo": Decimal(monto_prox)}
    for mon in lineas:
        carteras.setdefault(mon, {"moneda": mon, "capital_por_cobrar": CERO, "clientes_con_deuda": 0,
                                  "obligaciones_vencidas": 0, "monto_vencido": CERO,
                                  "cuotas_proximas": 0, "monto_proximo": CERO})
    for mon, c in carteras.items():
        c["linea_total"] = lineas.get(mon)
        c["linea_disponible"] = lineas[mon] - c["capital_por_cobrar"] if mon in lineas else None

    proximos = sesion.execute(
        select(ObligacionPago.id_obligacion, ObligacionPago.id_cliente, Cliente.nombres, ObligacionPago.id_venta,
               ObligacionPago.numero_cuota, Venta.num_cuotas, ObligacionPago.fecha_vencimiento,
               ObligacionPago.monto_total, moneda)
        .join(Venta, Venta.id_venta == ObligacionPago.id_venta)
        .join(CondicionCredito, CondicionCredito.id_condicion == Venta.id_condicion)
        .join(Cliente, Cliente.id_cliente == ObligacionPago.id_cliente)
        .where(no_pagada, proxima)
        .order_by(ObligacionPago.fecha_vencimiento, ObligacionPago.id_obligacion).limit(5)).all()

    # AUD-11 (P02): cuotas pendientes agrupadas por mes de vencimiento y por cliente (datos reales).
    mes = func.to_char(ObligacionPago.fecha_vencimiento, "YYYY-MM")
    por_mes = sesion.execute(base.add_columns(mes, func.sum(ObligacionPago.monto_total), func.count())
                             .group_by(moneda, mes).order_by(mes)).all()
    por_cliente = sesion.execute(
        select(moneda, ObligacionPago.id_cliente, Cliente.nombres, func.sum(ObligacionPago.monto_total), func.count(),
               func.min(ObligacionPago.fecha_vencimiento))
        .select_from(ObligacionPago)
        .join(Venta, Venta.id_venta == ObligacionPago.id_venta)
        .join(CondicionCredito, CondicionCredito.id_condicion == Venta.id_condicion)
        .join(Cliente, Cliente.id_cliente == ObligacionPago.id_cliente)
        .where(no_pagada).group_by(moneda, ObligacionPago.id_cliente, Cliente.nombres)
        .order_by(func.sum(ObligacionPago.monto_total).desc())).all()

    ventas = dict(sesion.execute(select(Venta.estado, func.count()).where(Venta.id_negocio == id_negocio)
                                 .group_by(Venta.estado)).all())
    return {
        "fecha": hoy, "dias_proximos": DIAS_PROXIMOS,
        "clientes_total": total, "clientes_activos": activos,
        "ventas_vigentes": ventas.get("VIGENTE", 0), "ventas_canceladas": ventas.get("CANCELADA", 0),
        "carteras": sorted(carteras.values(), key=lambda c: (c["moneda"] != "PEN", c["moneda"])),
        "cobros_proximos": [dict(id_obligacion=o, id_cliente=c, cliente=n, id_venta=v, numero_cuota=k,
                                 total_cuotas=t, fecha_vencimiento=f, monto_total=m, moneda=mon)
                            for o, c, n, v, k, t, f, m, mon in proximos],
        "vencimientos_por_mes": [{"moneda": mon, "mes": m, "monto": monto, "cuotas": n} for mon, m, monto, n in por_mes],
        "vencimientos_por_cliente": [{"moneda": mon, "id_cliente": c, "cliente": n, "monto": monto, "cuotas": k,
                                      "proximo_vencimiento": f} for mon, c, n, monto, k, f in por_cliente],
    }
