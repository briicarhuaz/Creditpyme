"""Tasas nominales, efectivas y equivalentes (Hito 1, 6.3.3 a 6.3.6 y 7.2).

Notación (valores en decimal, no en porcentaje):

- 6.3.3  m = días del período de la tasa nominal / días de capitalización;
         i_cap = j / m
- 6.3.4  TE(d) = (1 + j/m) ** (d / días de capitalización) - 1
- 6.3.5  TE2 = (1 + TE1) ** (días2 / días1) - 1
- 6.3.6  TE(d) = (1 + TEP) ** (d / D) - 1

``Tasa.valor_porcentual`` sigue la forma del pseudocódigo (CalcularTasaDias
recibe la tasa en porcentaje y la divide entre 100).
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import Enum

from .errores import DatoFinancieroInvalido
from .periodos import DIAS_MES_COMERCIAL, Periodo, a_periodo, dias_periodo
from .redondeo import CERO, CIEN, UNO, a_decimal, contexto_calculo, dividir, en_contexto_calculo, potencia


class TipoTasa(str, Enum):
    NOMINAL = "NOMINAL"
    EFECTIVA = "EFECTIVA"


@dataclass(frozen=True)
class Tasa:
    """Tasa pactada tal como se registra en la condición de crédito."""

    tipo: TipoTasa
    valor_porcentual: Decimal
    periodo: Periodo
    capitalizacion: Periodo | None = None

    def __post_init__(self) -> None:
        try:
            tipo = TipoTasa(self.tipo)
        except ValueError as exc:
            raise DatoFinancieroInvalido(f"tipo de tasa no válido: {self.tipo!r}") from exc
        valor = a_decimal(self.valor_porcentual, "valor de la tasa")
        if valor < CERO:
            raise DatoFinancieroInvalido("la tasa no puede ser negativa")
        periodo = a_periodo(self.periodo)
        capitalizacion = None
        if tipo is TipoTasa.NOMINAL:
            if self.capitalizacion is None:
                raise DatoFinancieroInvalido(
                    "una tasa nominal requiere la frecuencia de capitalización"
                )
            capitalizacion = a_periodo(self.capitalizacion)
        # En una tasa efectiva la capitalización no interviene (7.2) y se descarta.
        object.__setattr__(self, "tipo", tipo)
        object.__setattr__(self, "valor_porcentual", valor)
        object.__setattr__(self, "periodo", periodo)
        object.__setattr__(self, "capitalizacion", capitalizacion)

    @property
    def valor_decimal(self) -> Decimal:
        return dividir(self.valor_porcentual, CIEN)

    @classmethod
    def efectiva(cls, valor_porcentual: "Decimal | str | int", periodo: "Periodo | str") -> "Tasa":
        return cls(TipoTasa.EFECTIVA, a_decimal(valor_porcentual), a_periodo(periodo))

    @classmethod
    def nominal(
        cls,
        valor_porcentual: "Decimal | str | int",
        periodo: "Periodo | str",
        capitalizacion: "Periodo | str",
    ) -> "Tasa":
        return cls(
            TipoTasa.NOMINAL, a_decimal(valor_porcentual), a_periodo(periodo), a_periodo(capitalizacion)
        )


def _validar_dias(dias: int, nombre: str = "días") -> None:
    if isinstance(dias, bool) or not isinstance(dias, int):
        raise DatoFinancieroInvalido(f"{nombre} debe ser un número entero de días")
    if dias < 0:
        raise DatoFinancieroInvalido(f"{nombre} no puede ser negativo")


@en_contexto_calculo
def numero_capitalizaciones(periodo_tasa: "Periodo | str", capitalizacion: "Periodo | str") -> Decimal:
    """6.3.3: m = días del período de la tasa / días del período de capitalización."""
    return dividir(Decimal(dias_periodo(periodo_tasa)), Decimal(dias_periodo(capitalizacion)))


@en_contexto_calculo
def tasa_por_capitalizacion(tasa_nominal: Decimal, m: Decimal) -> Decimal:
    """6.3.3: i = j / m (en decimal)."""
    if m <= CERO:
        raise DatoFinancieroInvalido("m debe ser positivo")
    return dividir(a_decimal(tasa_nominal), m)


@en_contexto_calculo
def nominal_a_efectiva(
    tasa_nominal: Decimal, periodo_tasa: "Periodo | str", capitalizacion: "Periodo | str", dias: int
) -> Decimal:
    """6.3.4: TE(d) = (1 + j/m) ** (d / días de capitalización) - 1."""
    _validar_dias(dias)
    j = a_decimal(tasa_nominal, "tasa nominal")
    if j < CERO:
        raise DatoFinancieroInvalido("la tasa no puede ser negativa")
    m = numero_capitalizaciones(periodo_tasa, capitalizacion)
    i_cap = tasa_por_capitalizacion(j, m)
    n = dividir(Decimal(dias), Decimal(dias_periodo(capitalizacion)))
    with localcontext(contexto_calculo()):
        return potencia(UNO + i_cap, n) - UNO


@en_contexto_calculo
def efectiva_a_efectiva(tasa_efectiva: Decimal, dias_origen: int, dias_destino: int) -> Decimal:
    """6.3.5 y 6.3.6: TE2 = (1 + TE1) ** (días destino / días origen) - 1."""
    _validar_dias(dias_destino, "días de destino")
    if isinstance(dias_origen, bool) or not isinstance(dias_origen, int) or dias_origen <= 0:
        raise DatoFinancieroInvalido("los días del período de origen deben ser positivos")
    te = a_decimal(tasa_efectiva, "tasa efectiva")
    if te < CERO:
        raise DatoFinancieroInvalido("la tasa no puede ser negativa")
    with localcontext(contexto_calculo()):
        return potencia(UNO + te, dividir(Decimal(dias_destino), Decimal(dias_origen))) - UNO


@en_contexto_calculo
def tasa_efectiva_dias(tasa: Tasa, dias: int) -> Decimal:
    """CalcularTasaDias (7.2): tasa efectiva equivalente para ``dias`` días."""
    _validar_dias(dias)
    if tasa.tipo is TipoTasa.EFECTIVA:
        return efectiva_a_efectiva(tasa.valor_decimal, dias_periodo(tasa.periodo), dias)
    assert tasa.capitalizacion is not None
    return nominal_a_efectiva(tasa.valor_decimal, tasa.periodo, tasa.capitalizacion, dias)


def tasa_efectiva_mensual(tasa: Tasa) -> Decimal:
    """Tasa efectiva mensual de 30 días usada por el método francés (7.6)."""
    return tasa_efectiva_dias(tasa, DIAS_MES_COMERCIAL)
