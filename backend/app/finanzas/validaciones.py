"""Validaciones financieras del crédito (Hito 1, 6.3.2, 7.3, 7.10, 7.11 y DDL).

- Crédito disponible: CD = L - CU; la compra se aprueba si P <= CD (7.3).
- CU es el capital pendiente de las operaciones activas (6.3.2): sube con el
  capital de la venta y baja con el capital (amortización) de cada pago.
- Restricciones de la condición de crédito tomadas del DDL del Anexo 13:
  moneda PEN o USD, límite > 0, plazo máximo de 1 a 36 meses, tasas >= 0,
  días de corte y de pago entre 1 y 31.
"""

from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from enum import Enum

from .errores import DatoFinancieroInvalido, OperacionRechazada
from .redondeo import CERO, a_decimal, en_contexto_calculo, redondear_monto
from .tasas import Tasa

MONEDAS = ("PEN", "USD")
PLAZO_MAXIMO_PERMITIDO = 36


class Modalidad(str, Enum):
    """Modalidad de financiamiento de la venta (valores del DDL)."""

    UNICO = "UNICO"
    CUOTAS = "CUOTAS"


class ModalidadProducto(str, Enum):
    """Modalidades admitidas por un producto del catálogo (valores del DDL)."""

    UNICO = "UNICO"
    CUOTAS = "CUOTAS"
    AMBAS = "AMBAS"


def _monto(valor: object, nombre: str) -> Decimal:
    m = a_decimal(valor, nombre)
    if m != redondear_monto(m):
        raise DatoFinancieroInvalido(f"{nombre} debe tener como máximo dos decimales")
    return redondear_monto(m)


def _entero(valor: object, nombre: str, minimo: int, maximo: int) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
        raise DatoFinancieroInvalido(f"{nombre} debe ser un entero entre {minimo} y {maximo}")
    return valor


@dataclass(frozen=True)
class CondicionCredito:
    """Condición de crédito activa de un cliente (tabla condicion_credito)."""

    limite_credito: Decimal
    plazo_maximo_meses: int
    tasa_compensatoria: Tasa
    tasa_moratoria: Tasa
    dia_corte: int
    dia_pago: int
    hora_corte: time = time(23, 59)
    moneda: str = "PEN"

    def __post_init__(self) -> None:
        limite = _monto(self.limite_credito, "el límite de crédito")
        if limite <= CERO:
            raise DatoFinancieroInvalido("el límite de crédito debe ser mayor que cero")
        object.__setattr__(self, "limite_credito", limite)
        _entero(self.plazo_maximo_meses, "el plazo máximo", 1, PLAZO_MAXIMO_PERMITIDO)
        _entero(self.dia_corte, "el día de corte", 1, 31)
        _entero(self.dia_pago, "el día de pago", 1, 31)
        if not isinstance(self.tasa_compensatoria, Tasa) or not isinstance(self.tasa_moratoria, Tasa):
            raise DatoFinancieroInvalido("las tasas deben ser objetos Tasa")
        if not isinstance(self.hora_corte, time):
            raise DatoFinancieroInvalido("la hora de corte debe ser una hora válida")
        if self.moneda not in MONEDAS:
            raise DatoFinancieroInvalido(f"moneda no admitida: {self.moneda!r}")


@dataclass(frozen=True)
class ResultadoValidacionCredito:
    aprobada: bool
    credito_disponible: Decimal
    exceso: Decimal
    """Importe en que la compra supera el disponible (0 si se aprueba)."""


@en_contexto_calculo
def credito_disponible(limite_credito: Decimal, credito_utilizado: Decimal) -> Decimal:
    """6.3.2: CD = L - CU."""
    return redondear_monto(
        _monto(limite_credito, "el límite de crédito") - _monto(credito_utilizado, "el crédito utilizado")
    )


@en_contexto_calculo
def validar_credito(
    limite_credito: Decimal, credito_utilizado: Decimal, monto: Decimal
) -> ResultadoValidacionCredito:
    """ValidarCredito (7.3): aprueba si monto <= crédito disponible."""
    utilizado = _monto(credito_utilizado, "el crédito utilizado")
    if utilizado < CERO:
        raise DatoFinancieroInvalido("el crédito utilizado no puede ser negativo")
    p = _monto(monto, "el monto")
    if p <= CERO:
        raise DatoFinancieroInvalido("el monto debe ser mayor que cero")
    disponible = credito_disponible(limite_credito, utilizado)
    if p <= disponible:
        return ResultadoValidacionCredito(True, disponible, redondear_monto(CERO))
    return ResultadoValidacionCredito(False, disponible, redondear_monto(p - disponible))


def validar_numero_cuotas(numero_cuotas: object, plazo_maximo_meses: int) -> int:
    """7.11: 1 <= n <= plazo máximo autorizado."""
    if isinstance(numero_cuotas, bool) or not isinstance(numero_cuotas, int):
        raise DatoFinancieroInvalido("el número de cuotas debe ser un entero")
    if not 1 <= numero_cuotas <= plazo_maximo_meses:
        raise OperacionRechazada("El número de cuotas no está permitido")
    return numero_cuotas


def validar_modalidad_productos(modalidad: Modalidad, modalidades_productos: "list[ModalidadProducto | str]") -> bool:
    """TodosProductosPermiten (7.11): la modalidad debe estar permitida en todos los productos."""
    modalidad = Modalidad(modalidad)
    for valor in modalidades_productos:
        permitida = ModalidadProducto(valor)
        if permitida is not ModalidadProducto.AMBAS and permitida.value != modalidad.value:
            return False
    return True


@en_contexto_calculo
def credito_tras_venta(
    limite_credito: Decimal, credito_utilizado: Decimal, capital_credito: Decimal
) -> tuple[Decimal, Decimal]:
    """7.11: CU += capital de la venta; devuelve (CU, CD)."""
    utilizado = redondear_monto(_monto(credito_utilizado, "el crédito utilizado") + _monto(capital_credito, "el capital"))
    return utilizado, credito_disponible(limite_credito, utilizado)


@en_contexto_calculo
def credito_tras_pago(
    limite_credito: Decimal, credito_utilizado: Decimal, capital_pagado: Decimal
) -> tuple[Decimal, Decimal]:
    """7.10: CU -= capital pagado (mínimo 0); devuelve (CU, CD)."""
    utilizado = redondear_monto(_monto(credito_utilizado, "el crédito utilizado") - _monto(capital_pagado, "el capital"))
    if utilizado < CERO:
        utilizado = redondear_monto(CERO)
    return utilizado, credito_disponible(limite_credito, utilizado)
