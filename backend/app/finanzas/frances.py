"""Método francés vencido ordinario (Hito 1, 6.3.8 a 6.3.11, 7.5 y 7.6).

R   = P' · i / (1 - (1 + i) ** -n)     (i = 0  ->  R = P' / n)
I_k = Redondear2(S_{k-1} · i)
A_k = Redondear2(R - I_k)
S_k = Redondear2(S_{k-1} - A_k)

Ajuste único de la última cuota: A_n = S_{n-1} y R_n = Redondear2(A_n + I_n),
de modo que el saldo final es exactamente 0 y la suma de amortizaciones es P'.
i es la tasa efectiva mensual de 30 días (meses comerciales). Los vencimientos
son mensuales a partir de la fecha de pago del ciclo asignado, construidos con
el día de pago configurado.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from .errores import CronogramaInviable, DatoFinancieroInvalido
from .fechas import sumar_meses
from .redondeo import CERO, UNO, a_decimal, contexto_calculo, dividir, en_contexto_calculo, redondear_monto
from .tasas import Tasa, tasa_efectiva_mensual


def _validar_numero_cuotas(numero_cuotas: int) -> None:
    if isinstance(numero_cuotas, bool) or not isinstance(numero_cuotas, int) or numero_cuotas < 1:
        raise DatoFinancieroInvalido("el número de cuotas debe ser un entero mayor o igual a 1")


@en_contexto_calculo
def calcular_cuota_francesa(capital: Decimal, tasa_mensual: Decimal, numero_cuotas: int) -> Decimal:
    """CalcularCuotaFrancesa (7.5): cuota constante redondeada a 2 decimales."""
    _validar_numero_cuotas(numero_cuotas)
    p = a_decimal(capital, "capital")
    i = a_decimal(tasa_mensual, "tasa mensual")
    if p <= CERO:
        raise DatoFinancieroInvalido("el capital debe ser mayor que cero")
    if i < CERO:
        raise DatoFinancieroInvalido("la tasa mensual no puede ser negativa")
    if i == CERO:
        return redondear_monto(dividir(p, Decimal(numero_cuotas)))
    with localcontext(contexto_calculo()):
        factor = UNO - (UNO + i) ** (-numero_cuotas)
        return redondear_monto(p * i / factor)


@dataclass(frozen=True)
class FilaCronograma:
    numero: int
    fecha_vencimiento: date | None
    saldo_inicial: Decimal
    interes: Decimal
    amortizacion: Decimal
    cuota: Decimal
    saldo_final: Decimal


@dataclass(frozen=True)
class Cronograma:
    capital_financiado: Decimal
    tasa_mensual: Decimal
    cuota_base: Decimal
    filas: tuple[FilaCronograma, ...]

    @property
    @en_contexto_calculo
    def total_cuotas(self) -> Decimal:
        return sum((f.cuota for f in self.filas), CERO)

    @property
    @en_contexto_calculo
    def total_intereses(self) -> Decimal:
        return sum((f.interes for f in self.filas), CERO)

    @property
    @en_contexto_calculo
    def total_amortizacion(self) -> Decimal:
        return sum((f.amortizacion for f in self.filas), CERO)


@en_contexto_calculo
def construir_cronograma(
    capital_financiado: Decimal,
    tasa_mensual: Decimal,
    numero_cuotas: int,
    fecha_pago_ciclo: date | None = None,
    dia_pago: int | None = None,
) -> Cronograma:
    """Filas del cronograma a partir de la tasa mensual ya calculada.

    ``capital_financiado`` es el capital tras la gracia (P'); esta función no
    capitaliza la gracia. Si se dan ``fecha_pago_ciclo`` y ``dia_pago``, la
    cuota k vence k meses después de la fecha de pago del ciclo.
    """
    p = redondear_monto(a_decimal(capital_financiado, "capital financiado"))
    i = a_decimal(tasa_mensual, "tasa mensual")
    cuota_base = calcular_cuota_francesa(p, i, numero_cuotas)
    if cuota_base <= CERO:
        raise CronogramaInviable(
            f"el capital {p} no alcanza para {numero_cuotas} cuotas de al menos S/ 0.01"
        )
    con_fechas = fecha_pago_ciclo is not None and dia_pago is not None

    filas: list[FilaCronograma] = []
    saldo = p
    for k in range(1, numero_cuotas + 1):
        with localcontext(contexto_calculo()):
            interes = redondear_monto(saldo * i)
        if k == numero_cuotas:
            amortizacion = saldo
            cuota = redondear_monto(amortizacion + interes)
        else:
            cuota = cuota_base
            amortizacion = redondear_monto(cuota - interes)
        saldo_final = redondear_monto(saldo - amortizacion)
        if amortizacion < CERO or saldo_final < CERO:
            # Con importes muy pequeños y plazos largos, el redondeo de la cuota
            # base puede amortizar todo el capital antes de la última cuota. El
            # Hito 1 no define un reparto alternativo de céntimos: se rechaza.
            raise CronogramaInviable(
                f"el capital {p} se agota antes de la cuota {numero_cuotas} "
                f"(saldo negativo en la cuota {k}); reduzca el número de cuotas"
            )
        filas.append(
            FilaCronograma(
                numero=k,
                fecha_vencimiento=sumar_meses(fecha_pago_ciclo, k, dia_pago) if con_fechas else None,
                saldo_inicial=saldo,
                interes=interes,
                amortizacion=amortizacion,
                cuota=cuota,
                saldo_final=saldo_final,
            )
        )
        saldo = saldo_final
    return Cronograma(p, i, cuota_base, tuple(filas))


def generar_cronograma_frances(
    capital_financiado: Decimal,
    numero_cuotas: int,
    tasa: Tasa,
    fecha_pago_ciclo: date | None = None,
    dia_pago: int | None = None,
) -> Cronograma:
    """GenerarCronogramaFrances (7.6): obtiene la tasa mensual de 30 días y arma el cronograma."""
    return construir_cronograma(
        capital_financiado, tasa_efectiva_mensual(tasa), numero_cuotas, fecha_pago_ciclo, dia_pago
    )
