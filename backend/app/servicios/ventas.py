"""Ventas reales: motor aprobado, deuda, cuenta corriente y auditoría atómicos."""

import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.contexto import Contexto
from app.api.errores import ErrorApi, no_encontrado
from app.db.base import MONTO_MAXIMO
from app.db.modelos import CondicionCredito, DetalleVenta, MovimientoCuenta, Negocio, ObligacionPago, Producto, Venta
from app.finanzas import CondicionCredito as CondicionMotor
from app.finanzas import ItemVenta, Tasa, TipoTasa, calcular_monto_venta, simular_venta_credito
from app.tiempo import a_hora_local, a_instante

from . import clientes, condiciones
from .auditoria import denegar_con_auditoria, registrar
from .reloj import Reloj

CERO = Decimal("0.00")
RESTRICCION_CLAVE = "uq_venta_id_negocio_clave_idempotencia"
CAMPOS_SALIDA = (
    "id_venta", "id_cliente", "modalidad_financiamiento", "num_cuotas", "monto_venta", "monto_financiado",
    "tasa_aplicada", "dias_gracia", "fecha_hora_venta", "fecha_corte_ciclo", "fecha_pago_ciclo", "estado",
    "detalles", "obligaciones",
)


def tasa_aplicada_porcentual(tasa: Decimal) -> Decimal:
    """Convierte la tasa decimal del motor al porcentaje persistido, con 9 decimales."""
    return (tasa * 100).quantize(Decimal("1e-9"), rounding=ROUND_HALF_UP)


def condicion_del_motor(cond: CondicionCredito) -> CondicionMotor:
    return CondicionMotor(
        limite_credito=cond.limite_credito, plazo_maximo_meses=cond.plazo_maximo_meses,
        tasa_compensatoria=Tasa(TipoTasa(cond.tipo_tasa_compensatoria), cond.valor_tasa_compensatoria,
                               cond.periodo_tasa_compensatoria, cond.frecuencia_capitalizacion),
        tasa_moratoria=Tasa(TipoTasa(cond.tipo_tasa_moratoria), cond.valor_tasa_moratoria,
                           cond.periodo_tasa_moratoria, cond.frecuencia_capitalizacion_moratoria),
        dia_corte=cond.dia_corte, dia_pago=cond.dia_pago, hora_corte=cond.hora_corte, moneda=cond.moneda,
    )


def credito_utilizado(sesion: Session, id_negocio: int, id_cliente: int) -> Decimal:
    return sesion.scalar(select(func.coalesce(func.sum(ObligacionPago.amortizacion), 0)).where(
        ObligacionPago.id_negocio == id_negocio, ObligacionPago.id_cliente == id_cliente,
        ObligacionPago.estado != "PAGADA"))


CAMPOS_CUOTA = ("numero_cuota", "fecha_vencimiento", "saldo_inicial", "interes_compensatorio", "amortizacion",
                "monto_total", "saldo_pendiente")


def cronograma_a_la_fecha(venta: Venta, hoy) -> list[dict]:
    """Cronograma contractual con el estado de consulta derivado a ``hoy`` (AUD-04).

    Mismo criterio que pagos.presentar_obligacion: una cuota sin pago y con vencimiento anterior a la
    fecha local del negocio está VENCIDA aunque el generador de cortes aún no la haya marcado. No se
    escribe nada ni se alteran importes.
    """
    filas = []
    for o in venta.obligaciones:
        estado = "PAGADA" if o.estado == "PAGADA" else "VENCIDA" if o.fecha_vencimiento < hoy else "PENDIENTE"
        filas.append({**{c: getattr(o, c) for c in CAMPOS_CUOTA}, "estado": estado})
    return filas


def presentar(sesion: Session, venta: Venta, repetida: bool = False, cache: dict | None = None,
              reloj: Reloj | None = None) -> dict:
    # ``cache`` solo se usa dentro de una misma consulta de lectura (listar): crédito y
    # condición vigente del cliente no cambian entre ventas de esa respuesta.
    clave = (venta.id_negocio, venta.id_cliente)
    if cache is not None and clave in cache:
        usado, cond = cache[clave]
    else:
        usado = credito_utilizado(sesion, venta.id_negocio, venta.id_cliente)
        cond = sesion.scalars(select(CondicionCredito).where(
            CondicionCredito.id_cliente == venta.id_cliente, CondicionCredito.estado_condicion == "ACTIVA")).one_or_none()
        if cache is not None:
            cache[clave] = (usado, cond)
    # Si no hay condición activa, la versión de la venta conserva el límite de referencia.
    limite = cond.limite_credito if cond else sesion.get(CondicionCredito, venta.id_condicion).limite_credito
    original = sesion.get(CondicionCredito, venta.id_condicion)
    salida = {"moneda": original.moneda, "condicion_original": original,
              **{campo: getattr(venta, campo) for campo in CAMPOS_SALIDA},
              "credito_utilizado": usado, "credito_disponible": limite - usado, "repetida": repetida}
    if reloj is not None:
        zona = cache.get(("zona", venta.id_negocio)) if cache is not None else None
        if zona is None:
            zona = sesion.get(Negocio, venta.id_negocio).zona_horaria
            if cache is not None:
                cache[("zona", venta.id_negocio)] = zona
        salida["obligaciones"] = cronograma_a_la_fecha(venta, a_hora_local(reloj.ahora(), zona).date())
    return salida


def obtener_propia(sesion: Session, request: Request, ctx: Contexto, id_venta: int) -> Venta:
    venta = sesion.scalars(select(Venta).where(
        Venta.id_venta == id_venta, Venta.id_negocio == ctx.negocio.id_negocio)).one_or_none()
    if venta is not None:
        return venta
    if sesion.get(Venta, id_venta) is not None:
        denegar_con_auditoria(sesion, request, ctx, "RECURSO_DE_OTRO_NEGOCIO",
                              {"entidad": "venta", "id_registro": id_venta}, no_encontrado("venta"))
    raise no_encontrado("venta")


def listar(sesion: Session, ctx: Contexto, id_cliente: int | None, estado: str | None,
           reloj: Reloj | None = None) -> list[dict]:
    consulta = select(Venta).where(Venta.id_negocio == ctx.negocio.id_negocio).order_by(Venta.id_venta)
    if id_cliente is not None:
        consulta = consulta.where(Venta.id_cliente == id_cliente)
    if estado is not None:
        consulta = consulta.where(Venta.estado == estado)
    # RNF-05: carga anticipada de cronograma y detalle, y crédito calculado una vez por cliente.
    consulta = consulta.options(selectinload(Venta.obligaciones), selectinload(Venta.detalles))
    cache: dict = {}
    return [presentar(sesion, venta, cache=cache, reloj=reloj) for venta in sesion.scalars(consulta)]


def _existente(sesion: Session, id_negocio: int, clave: str, huella: str) -> Venta | None:
    venta = sesion.scalars(select(Venta).where(
        Venta.id_negocio == id_negocio, Venta.clave_idempotencia == clave)).one_or_none()
    if venta is not None and venta.huella_solicitud != huella:
        raise ErrorApi(409, "CLAVE_IDEMPOTENCIA_REUTILIZADA", "La clave de idempotencia ya se usó con otro cuerpo.")
    return venta


def _rechazar(sesion: Session, request: Request, ctx: Contexto, datos: dict, motivo: str,
              disponible: Decimal | None, monto: Decimal | None = None, exceso: Decimal | None = None):
    # Capturar el contexto antes del rollback (los objetos ORM quedan expirados).
    actor, negocio = ctx.usuario.id_usuario, ctx.negocio.id_negocio
    detalle = {"motivo": motivo, "id_cliente": datos["id_cliente"],
               "credito_disponible": disponible, "exceso": exceso, "items": datos["items"]}
    if monto is not None:
        detalle["P"] = monto
    sesion.rollback()
    registrar(sesion, request, actor, "VENTA_RECHAZADA", "venta", id_negocio=negocio, detalle=detalle)
    sesion.commit()
    raise ErrorApi(409, "VENTA_RECHAZADA", motivo)


def _preparar(sesion, request, ctx, datos, reloj, ficha, *, auditar):
    """Mismas reglas para vista previa y registro; solo el registro audita rechazos."""
    id_negocio = ctx.negocio.id_negocio
    cond = condiciones.vigente(sesion, ficha)
    usado = credito_utilizado(sesion, id_negocio, ficha.id_cliente)
    disponible = cond.limite_credito - usado if cond else None

    def rechazar(motivo, monto=None, exceso=None):
        if auditar:
            _rechazar(sesion, request, ctx, datos, motivo, disponible, monto, exceso)
        raise ErrorApi(409, "VENTA_RECHAZADA", motivo)

    if ficha.estado_cliente == "INACTIVO":
        rechazar("CLIENTE_INACTIVO")
    if cond is None:
        rechazar("SIN_CONDICION_VIGENTE")
    productos = []
    for item in datos["items"]:
        producto = sesion.scalars(select(Producto).where(
            Producto.id_producto == item["id_producto"], Producto.id_negocio == id_negocio)).one_or_none()
        if producto is None:
            rechazar("PRODUCTO_NO_DISPONIBLE")
        if producto.estado == "INACTIVO":
            rechazar("PRODUCTO_INACTIVO")
        productos.append(producto)
    otra_moneda = sesion.scalar(select(ObligacionPago.id_obligacion).join(
        Venta, ObligacionPago.id_venta == Venta.id_venta).join(
        CondicionCredito, Venta.id_condicion == CondicionCredito.id_condicion).where(
            ObligacionPago.id_negocio == id_negocio, ObligacionPago.id_cliente == ficha.id_cliente,
            ObligacionPago.estado != "PAGADA", CondicionCredito.moneda != cond.moneda).limit(1))
    if otra_moneda is not None:
        rechazar("MONEDA_DISTINTA")
    items = [ItemVenta(item["cantidad"], producto.precio_credito)
             for item, producto in zip(datos["items"], productos)]
    monto = calcular_monto_venta(items)
    instante = reloj.ahora()
    zona = ctx.negocio.zona_horaria
    r = simular_venta_credito(condicion_del_motor(cond), usado, monto, datos["modalidad"],
                             a_hora_local(instante, zona), datos["numero_cuotas"],
                             modalidades_productos=[p.modalidad_venta for p in productos])
    if not r.aprobada:
        rechazar(r.motivo, monto, r.exceso)
    if r.cronograma is not None and any(f.cuota <= 0 for f in r.cronograma.filas):
        rechazar("CRONOGRAMA_INVIABLE", monto)
    # AUD-05: simulación y registro comparten este control, de modo que una simulación aprobada siempre
    # puede guardarse. Se comprueban todos los importes que se persistirán, incluido el saldo de la cuenta.
    if max(_importes_a_persistir(sesion, id_negocio, ficha.id_cliente, items, monto, r)) > MONTO_MAXIMO:
        rechazar("MONTO_FUERA_DE_RANGO", monto)
    return cond, productos, items, monto, instante, zona, r


def _importes_a_persistir(sesion, id_negocio, id_cliente, items, monto, r) -> list[Decimal]:
    valores = [monto, r.capital_credito, *(i.subtotal for i in items)]
    if r.cronograma is not None:
        filas = r.cronograma.filas
        valores += [v for f in filas for v in (f.saldo_inicial, f.interes, f.amortizacion, f.cuota, f.saldo_final)]
        total = sum((f.cuota for f in filas), CERO)
    else:
        valores += [r.pago_unico.interes_compensatorio, r.pago_unico.monto_vencimiento]
        total = r.pago_unico.monto_vencimiento
    saldo = sesion.scalar(select(MovimientoCuenta.saldo_resultante).where(
        MovimientoCuenta.id_negocio == id_negocio, MovimientoCuenta.id_cliente == id_cliente)
        .order_by(MovimientoCuenta.id_movimiento.desc()).limit(1)) or CERO
    return valores + [saldo + total]


def crear(sesion: Session, request: Request, ctx: Contexto, datos: dict, clave: str,
          reloj: Reloj) -> tuple[Venta, bool]:
    canonico = {**datos, "items": [{**item, "cantidad": format(item["cantidad"], ".2f")}
                                    for item in datos["items"]]}
    huella = hashlib.sha256(json.dumps(canonico, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    id_negocio = ctx.negocio.id_negocio
    anterior = _existente(sesion, id_negocio, clave, huella)
    if anterior is not None:
        return anterior, True
    ficha = clientes.obtener_propio(sesion, request, ctx, datos["id_cliente"])
    sesion.refresh(ficha, with_for_update=True)
    # Otra petición con esta clave pudo confirmar mientras esperábamos el bloqueo.
    anterior = _existente(sesion, id_negocio, clave, huella)
    if anterior is not None:
        return anterior, True
    cond, productos, items, monto, instante, zona, r = _preparar(
        sesion, request, ctx, datos, reloj, ficha, auditar=True)
    tasa = r.cronograma.tasa_mensual if r.cronograma is not None else r.pago_unico.tasa_periodo
    tasa_aplicada = tasa_aplicada_porcentual(tasa)
    dias = r.gracia.dias_gracia if r.cronograma is not None else r.pago_unico.dias_financiamiento
    venta = Venta(
        id_negocio=id_negocio, id_cliente=ficha.id_cliente, id_condicion=cond.id_condicion,
        clave_idempotencia=clave, huella_solicitud=huella, fecha_hora_venta=instante,
        modalidad_financiamiento=r.modalidad.value, num_cuotas=datos["numero_cuotas"] or 1,
        dias_gracia=dias, monto_venta=monto, monto_financiado=r.capital_credito, tasa_aplicada=tasa_aplicada,
        fecha_corte_ciclo=a_instante(r.ciclo.fecha_hora_corte, zona), fecha_pago_ciclo=r.ciclo.fecha_pago,
    )
    sesion.add(venta)
    try:
        sesion.flush()
    except IntegrityError as exc:
        # La misma clave también puede competir entre clientes diferentes del negocio.
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) != RESTRICCION_CLAVE:
            raise
        sesion.rollback()
        anterior = _existente(sesion, id_negocio, clave, huella)
        if anterior is None:
            raise
        return anterior, True
    for producto, entrada, item in zip(productos, datos["items"], items):
        sesion.add(DetalleVenta(id_negocio=id_negocio, id_venta=venta.id_venta, id_producto=producto.id_producto,
                               cantidad=entrada["cantidad"], precio_unitario=producto.precio_credito,
                               subtotal=item.subtotal))
    if r.cronograma is not None:
        obligaciones = [ObligacionPago(
            id_negocio=id_negocio, id_cliente=ficha.id_cliente, id_venta=venta.id_venta,
            tipo_obligacion="CUOTA", numero_cuota=f.numero, fecha_vencimiento=f.fecha_vencimiento,
            saldo_inicial=f.saldo_inicial, interes_compensatorio=f.interes, amortizacion=f.amortizacion,
            monto_total=f.cuota, saldo_pendiente=f.saldo_final) for f in r.cronograma.filas]
    else:
        pu = r.pago_unico
        obligaciones = [ObligacionPago(
            id_negocio=id_negocio, id_cliente=ficha.id_cliente, id_venta=venta.id_venta,
            tipo_obligacion="UNICO", numero_cuota=1, fecha_vencimiento=r.ciclo.fecha_pago,
            saldo_inicial=monto, interes_compensatorio=pu.interes_compensatorio, amortizacion=monto,
            monto_total=pu.monto_vencimiento, saldo_pendiente=CERO)]
    sesion.add_all(obligaciones)
    saldo = sesion.scalar(select(MovimientoCuenta.saldo_resultante).where(
        MovimientoCuenta.id_negocio == id_negocio, MovimientoCuenta.id_cliente == ficha.id_cliente)
        .order_by(MovimientoCuenta.id_movimiento.desc()).limit(1)) or CERO
    interes = sum((o.monto_total for o in obligaciones), CERO) - monto
    for tipo, cargo in (("VENTA", monto), ("INTERES_COMP", interes)):
        if cargo > 0:
            saldo += cargo
            sesion.add(MovimientoCuenta(id_negocio=id_negocio, id_cliente=ficha.id_cliente, id_venta=venta.id_venta,
                                        tipo_movimiento=tipo, fecha=instante, monto=cargo, saldo_resultante=saldo))
            sesion.flush()  # fija el orden de los cargos en la cuenta
    registrar(sesion, request, ctx.usuario.id_usuario, "VENTA", "venta", venta.id_venta, id_negocio,
              {"id_cliente": ficha.id_cliente, "P": monto, "P′": r.capital_credito,
               "modalidad": r.modalidad.value, "cuotas": venta.num_cuotas,
               "cuota_base": r.cronograma.cuota_base if r.cronograma is not None else r.pago_unico.monto_vencimiento,
               "tasa_aplicada": tasa_aplicada, "fecha_pago_ciclo": r.ciclo.fecha_pago})
    sesion.flush()
    return venta, False


def simular(sesion: Session, request: Request, ctx: Contexto, datos: dict, reloj: Reloj) -> dict:
    """Vista previa sin ventas, obligaciones, movimientos ni auditoría de operación.

    No reserva precios ni crédito: el registro vuelve a validar bajo el mismo
    bloqueo del cliente. Se usa exclusivamente el precio vigente del catálogo.
    """
    ficha = clientes.obtener_propio(sesion, request, ctx, datos["id_cliente"])
    sesion.refresh(ficha, with_for_update=True)
    cond, productos, items, monto, instante, zona, r = _preparar(
        sesion, request, ctx, datos, reloj, ficha, auditar=False)
    if r.cronograma is not None:
        filas = [dict(numero_cuota=f.numero, fecha_vencimiento=f.fecha_vencimiento,
                      saldo_inicial=f.saldo_inicial, interes_compensatorio=f.interes,
                      amortizacion=f.amortizacion, monto_total=f.cuota,
                      saldo_pendiente=f.saldo_final, estado="PENDIENTE") for f in r.cronograma.filas]
    else:
        filas = [dict(numero_cuota=1, fecha_vencimiento=r.ciclo.fecha_pago, saldo_inicial=monto,
                      interes_compensatorio=r.pago_unico.interes_compensatorio, amortizacion=monto,
                      monto_total=r.pago_unico.monto_vencimiento, saldo_pendiente=CERO, estado="PENDIENTE")]
    tasa = r.cronograma.tasa_mensual if r.cronograma else r.pago_unico.tasa_periodo
    return dict(id_cliente=ficha.id_cliente, modalidad_financiamiento=r.modalidad.value,
                num_cuotas=len(filas), monto_venta=monto, monto_financiado=r.capital_credito,
                tasa_aplicada=tasa_aplicada_porcentual(tasa),
                dias_gracia=r.gracia.dias_gracia if r.gracia else r.pago_unico.dias_financiamiento,
                fecha_hora_venta=instante, fecha_corte_ciclo=a_instante(r.ciclo.fecha_hora_corte, zona),
                fecha_pago_ciclo=r.ciclo.fecha_pago, credito_utilizado=credito_utilizado(sesion, ctx.negocio.id_negocio, ficha.id_cliente),
                credito_disponible=r.credito_disponible, moneda=cond.moneda, condicion_original=cond,
                detalles=[dict(id_producto=p.id_producto, cantidad=i.cantidad,
                               precio_unitario=p.precio_credito, subtotal=i.subtotal) for p,i in zip(productos,items)],
                obligaciones=filas)
