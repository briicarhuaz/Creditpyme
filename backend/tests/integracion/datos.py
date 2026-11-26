"""Datos de prueba para la base de datos, construidos con el motor financiero.

Estas funciones solo existen para las pruebas: no son el servicio de ventas
(Fase 2B). Persisten exactamente lo que calcula el motor, sin recalcular nada.
"""

from datetime import datetime, time
from decimal import Decimal as D

from app.db.modelos import (
    Cliente,
    CondicionCredito,
    DetalleVenta,
    Negocio,
    ObligacionPago,
    Producto,
    Usuario,
    Venta,
)
from app.finanzas import CondicionCredito as CondicionMotor
from app.finanzas import ItemVenta, Tasa, TipoTasa, calcular_monto_venta, simular_venta_credito
from app.tiempo import a_instante

HASH_FICTICIO = "$2b$12$hashficticioparapruebasnoesunaclavereal000000000000000"


def crear_negocio(s, sufijo: str = "1", ruc: str = "20123456781") -> Negocio:
    admin = Usuario(email=f"admin{sufijo}@negocio.pe", password_hash=HASH_FICTICIO, rol="NEGOCIO")
    s.add(admin)
    s.flush()
    negocio = Negocio(
        id_usuario_admin=admin.id_usuario, nombre_comercial=f"Bodega {sufijo}", ruc=ruc,
        rubro="Bodega", representante="Representante ficticio",
    )
    s.add(negocio)
    s.flush()
    return negocio


def crear_cliente(s, negocio: Negocio, documento: str = "40000001") -> Cliente:
    cliente = Cliente(id_negocio=negocio.id_negocio, nombres="Cliente ficticio", documento_identidad=documento)
    s.add(cliente)
    s.flush()
    return cliente


def crear_condicion(
    s, cliente: Cliente, limite: str = "6500.00", tasa: Tasa | None = None, mora: Tasa | None = None,
    plazo: int = 12, dia_corte: int = 30, dia_pago: int = 5, hora_corte: time = time(23, 59),
) -> CondicionCredito:
    tasa = tasa or Tasa.efectiva("28.5", "ANUAL")
    mora = mora or Tasa.efectiva("1.5", "MENSUAL")
    cond = CondicionCredito(
        id_cliente=cliente.id_cliente, moneda="PEN", limite_credito=D(limite), plazo_maximo_meses=plazo,
        tipo_tasa_compensatoria=tasa.tipo.value, valor_tasa_compensatoria=tasa.valor_porcentual,
        periodo_tasa_compensatoria=tasa.periodo.value,
        frecuencia_capitalizacion=tasa.capitalizacion.value if tasa.capitalizacion else None,
        tipo_tasa_moratoria=mora.tipo.value, valor_tasa_moratoria=mora.valor_porcentual,
        periodo_tasa_moratoria=mora.periodo.value,
        frecuencia_capitalizacion_moratoria=mora.capitalizacion.value if mora.capitalizacion else None,
        dia_corte=dia_corte, hora_corte=hora_corte, dia_pago=dia_pago,
    )
    s.add(cond)
    s.flush()
    return cond


def _tasa(tipo: str, valor: D, periodo: str, cap: str | None) -> Tasa:
    return Tasa(TipoTasa(tipo), valor, periodo, cap)


def condicion_del_motor(cond: CondicionCredito) -> CondicionMotor:
    """Reconstruye la condición del motor a partir de la fila guardada."""
    return CondicionMotor(
        limite_credito=cond.limite_credito,
        plazo_maximo_meses=cond.plazo_maximo_meses,
        tasa_compensatoria=_tasa(cond.tipo_tasa_compensatoria, cond.valor_tasa_compensatoria,
                                 cond.periodo_tasa_compensatoria, cond.frecuencia_capitalizacion),
        tasa_moratoria=_tasa(cond.tipo_tasa_moratoria, cond.valor_tasa_moratoria,
                             cond.periodo_tasa_moratoria, cond.frecuencia_capitalizacion_moratoria),
        dia_corte=cond.dia_corte, dia_pago=cond.dia_pago, hora_corte=cond.hora_corte, moneda=cond.moneda,
    )


def crear_producto(s, negocio: Negocio, codigo: str, precio: str, modalidad: str = "AMBAS") -> Producto:
    p = Producto(id_negocio=negocio.id_negocio, codigo=codigo, descripcion=f"Producto {codigo}",
                 unidad_medida="unidad", precio_credito=D(precio), modalidad_venta=modalidad)
    s.add(p)
    s.flush()
    return p


def tasa_en_porcentaje_9(tasa_decimal: D) -> D:
    """Tasa decimal del motor -> porcentaje con los 9 decimales de NUMERIC(12,9) (medio hacia arriba)."""
    from decimal import ROUND_HALF_UP
    return (tasa_decimal * 100).quantize(D("1e-9"), rounding=ROUND_HALF_UP)


def registrar_venta(
    s, negocio: Negocio, cliente: Cliente, cond: CondicionCredito,
    lineas: list[tuple[Producto, D]], modalidad: str, compra_local: datetime,
    numero_cuotas: int | None = None, credito_utilizado: D = D("0.00"),
):
    """Calcula la venta con el motor y guarda venta, detalle y obligaciones."""
    items = [ItemVenta(cantidad, producto.precio_credito) for producto, cantidad in lineas]
    monto = calcular_monto_venta(items)
    r = simular_venta_credito(
        condicion_del_motor(cond), credito_utilizado, monto, modalidad, compra_local, numero_cuotas,
        modalidades_productos=[producto.modalidad_venta for producto, _ in lineas],
    )
    assert r.aprobada, r.motivo
    zona = negocio.zona_horaria
    if r.cronograma is not None:
        tasa_aplicada = tasa_en_porcentaje_9(r.cronograma.tasa_mensual)
        dias = r.gracia.dias_gracia
    else:
        tasa_aplicada = tasa_en_porcentaje_9(r.pago_unico.tasa_periodo)
        dias = r.pago_unico.dias_financiamiento
    venta = Venta(
        id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, id_condicion=cond.id_condicion,
        fecha_hora_venta=a_instante(compra_local, zona), modalidad_financiamiento=r.modalidad.value,
        num_cuotas=numero_cuotas or 1, dias_gracia=dias, monto_venta=r.monto_compra,
        monto_financiado=r.capital_credito, tasa_aplicada=tasa_aplicada,
        fecha_corte_ciclo=a_instante(r.ciclo.fecha_hora_corte, zona), fecha_pago_ciclo=r.ciclo.fecha_pago,
    )
    s.add(venta)
    s.flush()
    for (producto, cantidad), item in zip(lineas, items):
        s.add(DetalleVenta(id_negocio=negocio.id_negocio, id_venta=venta.id_venta, id_producto=producto.id_producto,
                           cantidad=cantidad, precio_unitario=producto.precio_credito, subtotal=item.subtotal))
    if r.cronograma is not None:
        for f in r.cronograma.filas:
            s.add(ObligacionPago(
                id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, id_venta=venta.id_venta,
                tipo_obligacion="CUOTA", numero_cuota=f.numero,
                fecha_vencimiento=f.fecha_vencimiento, saldo_inicial=f.saldo_inicial,
                interes_compensatorio=f.interes, amortizacion=f.amortizacion, monto_total=f.cuota,
                saldo_pendiente=f.saldo_final,
            ))
    else:
        pu = r.pago_unico
        s.add(ObligacionPago(
            id_negocio=negocio.id_negocio, id_cliente=cliente.id_cliente, id_venta=venta.id_venta,
            tipo_obligacion="UNICO", numero_cuota=1,
            fecha_vencimiento=r.ciclo.fecha_pago, saldo_inicial=pu.capital, interes_compensatorio=pu.interes_compensatorio,
            amortizacion=pu.capital, monto_total=pu.monto_vencimiento, saldo_pendiente=D("0.00"),
        ))
    s.flush()
    return venta, r
