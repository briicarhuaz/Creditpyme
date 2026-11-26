"""Orquestación de una venta al crédito sin persistencia (Hito 1, 6.3.1 y 7.11).

Encadena las reglas en el orden del algoritmo RegistrarVentaCredito:

1. Modalidad permitida por todos los productos.
2. ValidarCredito con el monto de la compra.
3. Ciclo asignado y fecha de pago (DeterminarFechaPago).
4. UNICO: monto al vencimiento en la fecha de pago del ciclo.
   CUOTAS: 1 <= n <= plazo máximo; gracia capitalizada UNA sola vez;
   ValidarCredito con el capital financiado; cuota y cronograma.
5. Crédito utilizado y disponible tras la venta.

Un rechazo de negocio devuelve ``aprobada=False`` con el motivo (para la
auditoría VENTA_RECHAZADA); los datos inválidos lanzan excepción.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .errores import CronogramaInviable, DatoFinancieroInvalido, OperacionRechazada
from .fechas import CicloAsignado, determinar_ciclo
from .frances import Cronograma, generar_cronograma_frances
from .gracia import ResultadoGracia, capitalizar_gracia
from .pago_unico import ResultadoPagoUnico, calcular_pago_fecha_pactada
from .redondeo import CERO, a_decimal, en_contexto_calculo, redondear_monto
from .validaciones import (
    CondicionCredito,
    Modalidad,
    ModalidadProducto,
    credito_tras_venta,
    validar_credito,
    validar_modalidad_productos,
    validar_numero_cuotas,
)


@dataclass(frozen=True)
class ItemVenta:
    cantidad: Decimal
    precio_credito: Decimal

    def __post_init__(self) -> None:
        cantidad = a_decimal(self.cantidad, "cantidad")
        precio = a_decimal(self.precio_credito, "precio de crédito")
        if cantidad <= CERO or precio <= CERO:
            raise DatoFinancieroInvalido("la cantidad y el precio de crédito deben ser mayores que cero")
        object.__setattr__(self, "cantidad", cantidad)
        object.__setattr__(self, "precio_credito", precio)

    @property
    def subtotal(self) -> Decimal:
        return redondear_monto(self.cantidad * self.precio_credito)


@en_contexto_calculo
def calcular_monto_venta(items: "list[ItemVenta]") -> Decimal:
    """6.3.1: P = suma de cantidad · precio de crédito (subtotales a 2 decimales)."""
    if not items:
        raise DatoFinancieroInvalido("la venta debe incluir al menos un producto o servicio")
    return redondear_monto(sum((item.subtotal for item in items), CERO))


@dataclass(frozen=True)
class ResultadoVenta:
    aprobada: bool
    motivo: str | None
    modalidad: Modalidad
    monto_compra: Decimal
    ciclo: CicloAsignado | None = None
    gracia: ResultadoGracia | None = None
    cronograma: Cronograma | None = None
    pago_unico: ResultadoPagoUnico | None = None
    capital_credito: Decimal | None = None
    credito_utilizado: Decimal | None = None
    credito_disponible: Decimal | None = None
    exceso: Decimal | None = None


@en_contexto_calculo
def simular_venta_credito(
    condicion: CondicionCredito,
    credito_utilizado: Decimal,
    monto_compra: Decimal,
    modalidad: "Modalidad | str",
    fecha_hora_compra: datetime,
    numero_cuotas: int | None = None,
    modalidades_productos: "list[ModalidadProducto | str] | None" = None,
) -> ResultadoVenta:
    modalidad = Modalidad(modalidad)
    monto = redondear_monto(a_decimal(monto_compra, "monto de la compra"))

    def rechazo(motivo: str, **extra: object) -> ResultadoVenta:
        return ResultadoVenta(False, motivo, modalidad, monto, **extra)  # type: ignore[arg-type]

    if modalidades_productos is not None and not validar_modalidad_productos(modalidad, modalidades_productos):
        return rechazo("La modalidad seleccionada no está permitida para todos los productos")

    validacion = validar_credito(condicion.limite_credito, credito_utilizado, monto)
    if not validacion.aprobada:
        return rechazo("La operación excede el límite de crédito", exceso=validacion.exceso)

    ciclo = determinar_ciclo(fecha_hora_compra, condicion.dia_corte, condicion.hora_corte, condicion.dia_pago)

    if modalidad is Modalidad.UNICO:
        pago = calcular_pago_fecha_pactada(monto, condicion.tasa_compensatoria, fecha_hora_compra, ciclo.fecha_pago)
        capital = pago.capital
        gracia = cronograma = None
    else:
        if numero_cuotas is None:
            raise DatoFinancieroInvalido("la venta en cuotas requiere el número de cuotas")
        try:
            validar_numero_cuotas(numero_cuotas, condicion.plazo_maximo_meses)
        except OperacionRechazada as exc:
            return rechazo(str(exc), ciclo=ciclo)
        # Capitalización única de la gracia: P' se calcula aquí una sola vez y
        # el cronograma lo recibe ya capitalizado.
        gracia = capitalizar_gracia(monto, condicion.tasa_compensatoria, fecha_hora_compra, ciclo.fecha_pago)
        capital = gracia.capital_capitalizado
        validacion = validar_credito(condicion.limite_credito, credito_utilizado, capital)
        if not validacion.aprobada:
            return rechazo(
                "El capital financiado excede el límite de crédito",
                ciclo=ciclo,
                gracia=gracia,
                exceso=validacion.exceso,
            )
        try:
            cronograma = generar_cronograma_frances(
                capital, numero_cuotas, condicion.tasa_compensatoria, ciclo.fecha_pago, condicion.dia_pago
            )
        except CronogramaInviable as exc:
            return rechazo(f"Cronograma inviable: {exc}", ciclo=ciclo, gracia=gracia)
        pago = None

    utilizado, disponible = credito_tras_venta(condicion.limite_credito, credito_utilizado, capital)
    return ResultadoVenta(
        aprobada=True,
        motivo=None,
        modalidad=modalidad,
        monto_compra=monto,
        ciclo=ciclo,
        gracia=gracia,
        cronograma=cronograma,
        pago_unico=pago,
        capital_credito=capital,
        credito_utilizado=utilizado,
        credito_disponible=disponible,
    )
