"""Condiciones de crédito con historial inmutable (Fase 2B-2, apartado D).

Reglas:
- Los valores se validan con el motor financiero aprobado (``CondicionCredito``
  y ``Tasa`` de ``app.finanzas``): moneda PEN/USD, límite > 0 con 2 decimales,
  plazo de 1 a 36 meses, días de corte y pago de 1 a 31, tasas >= 0 en
  porcentaje, períodos de 7.1 y capitalización obligatoria si la tasa es nominal.
  No se introduce ninguna regla financiera nueva.
- Una condición no se modifica: «cambiar las condiciones» registra una versión
  nueva (ACTIVA) y cierra la vigente (HISTORICA con ``fecha_fin_vigencia``) en la
  misma transacción. Las ventas futuras guardan el id de la versión que usaron,
  de modo que una operación anterior nunca cambia retroactivamente. El trigger
  ``trg_condicion_inmutable`` (migración 0002) lo garantiza en la base.
- El cierre de la versión anterior se audita como MODIFICACION y la nueva como ALTA,
  en la misma transacción.
- Cambio de moneda: se bloquea mientras existan obligaciones sin pagar
  (decisión del responsable del proyecto para 2B-3).
"""

from datetime import time

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.errores import ErrorApi
from app.db.modelos import Cliente, CondicionCredito, ObligacionPago
from app.finanzas import CondicionCredito as CondicionMotor
from app.finanzas import Tasa, TipoTasa

from .auditoria import registrar


def _tasa(datos: dict, nombre: str) -> Tasa:
    tipo = TipoTasa(datos["tipo"])
    if tipo is TipoTasa.EFECTIVA and datos.get("capitalizacion"):
        raise ErrorApi(422, "CAPITALIZACION_NO_APLICA",
                       f"La {nombre} es efectiva: no lleva frecuencia de capitalización.")
    return Tasa(tipo, datos["valor"], datos["periodo"], datos.get("capitalizacion"))


def validar(datos: dict) -> CondicionMotor:
    """Valida con el motor financiero y devuelve su representación (lanza DatoFinancieroInvalido)."""
    hora = datos.get("hora_corte") or time(23, 59)
    if hora.second or hora.microsecond or hora.tzinfo is not None:
        raise ErrorApi(422, "HORA_CORTE_INVALIDA", "La hora de corte se expresa en horas y minutos (HH:MM), hora local.")
    return CondicionMotor(
        limite_credito=datos["limite_credito"], plazo_maximo_meses=datos["plazo_maximo_meses"],
        tasa_compensatoria=_tasa(datos["tasa_compensatoria"], "tasa compensatoria"),
        tasa_moratoria=_tasa(datos["tasa_moratoria"], "tasa moratoria"),
        dia_corte=datos["dia_corte"], dia_pago=datos["dia_pago"], hora_corte=hora, moneda=datos.get("moneda", "PEN"),
    )


def vigente(sesion: Session, ficha: Cliente) -> CondicionCredito | None:
    return sesion.scalars(select(CondicionCredito).where(CondicionCredito.id_cliente == ficha.id_cliente,
                                                         CondicionCredito.estado_condicion == "ACTIVA")).one_or_none()


def historial(sesion: Session, ficha: Cliente) -> list[CondicionCredito]:
    return list(sesion.scalars(select(CondicionCredito).where(CondicionCredito.id_cliente == ficha.id_cliente)
                               .order_by(CondicionCredito.fecha_registro.desc(), CondicionCredito.id_condicion.desc())))


def registrar_condicion(sesion: Session, request: Request, ctx: Contexto, ficha: Cliente, datos: dict) -> CondicionCredito:
    motor = validar(datos)
    # Mismo bloqueo que las ventas: la moneda no cambia mientras se crea deuda.
    sesion.refresh(ficha, with_for_update=True)
    anterior = vigente(sesion, ficha)
    if anterior is not None and anterior.moneda != motor.moneda and sesion.scalar(
            select(ObligacionPago.id_obligacion).where(
                ObligacionPago.id_negocio == ctx.negocio.id_negocio,
                ObligacionPago.id_cliente == ficha.id_cliente,
                ObligacionPago.estado != "PAGADA").limit(1)) is not None:
        raise ErrorApi(409, "CAMBIO_DE_MONEDA_CON_DEUDA",
                       "No se puede cambiar la moneda mientras existan obligaciones pendientes.")
    if anterior is not None:
        sesion.refresh(anterior, with_for_update=True)  # dos altas simultáneas no cierran la misma versión
        if anterior.estado_condicion != "ACTIVA":
            raise ErrorApi(409, "CONDICION_MODIFICADA",
                           "La condición vigente cambió mientras se registraba; consulte la vigente y reintente.")
    if anterior is not None:
        # Cierre de la versión vigente (único cambio que admite el trigger de inmutabilidad).
        anterior.estado_condicion = "HISTORICA"
        anterior.fecha_fin_vigencia = func.now()
        sesion.flush()  # antes de insertar la nueva: índice único parcial de la condición ACTIVA
    tc, tm = motor.tasa_compensatoria, motor.tasa_moratoria
    nueva = CondicionCredito(
        id_cliente=ficha.id_cliente, moneda=motor.moneda, limite_credito=motor.limite_credito,
        plazo_maximo_meses=motor.plazo_maximo_meses,
        tipo_tasa_compensatoria=tc.tipo.value, valor_tasa_compensatoria=tc.valor_porcentual,
        periodo_tasa_compensatoria=tc.periodo.value,
        frecuencia_capitalizacion=tc.capitalizacion.value if tc.capitalizacion else None,
        tipo_tasa_moratoria=tm.tipo.value, valor_tasa_moratoria=tm.valor_porcentual,
        periodo_tasa_moratoria=tm.periodo.value,
        frecuencia_capitalizacion_moratoria=tm.capitalizacion.value if tm.capitalizacion else None,
        dia_corte=motor.dia_corte, hora_corte=motor.hora_corte, dia_pago=motor.dia_pago,
    )
    sesion.add(nueva)
    sesion.flush()
    sesion.refresh(nueva)
    if anterior is not None:
        sesion.refresh(anterior)
        registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "condicion_credito", anterior.id_condicion,
                  ctx.negocio.id_negocio, {"estado_condicion": {"antes": "ACTIVA", "despues": "HISTORICA"},
                                           "fecha_fin_vigencia": anterior.fecha_fin_vigencia,
                                           "reemplazada_por": nueva.id_condicion})
    registrar(sesion, request, ctx.usuario.id_usuario, "ALTA", "condicion_credito", nueva.id_condicion,
              ctx.negocio.id_negocio, {
                  "id_cliente": ficha.id_cliente,
                  "reemplaza_a": anterior.id_condicion if anterior else None,
                  "moneda": nueva.moneda, "limite_credito": nueva.limite_credito,
                  "plazo_maximo_meses": nueva.plazo_maximo_meses,
                  "tasa_compensatoria": [nueva.tipo_tasa_compensatoria, nueva.valor_tasa_compensatoria,
                                         nueva.periodo_tasa_compensatoria, nueva.frecuencia_capitalizacion],
                  "tasa_moratoria": [nueva.tipo_tasa_moratoria, nueva.valor_tasa_moratoria,
                                     nueva.periodo_tasa_moratoria, nueva.frecuencia_capitalizacion_moratoria],
                  "dia_corte": nueva.dia_corte, "hora_corte": nueva.hora_corte, "dia_pago": nueva.dia_pago,
              })
    return nueva
