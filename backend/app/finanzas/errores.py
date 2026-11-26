"""Excepciones del motor financiero.

El pseudocódigo del Hito 1 devuelve -1 como señal de error (por ejemplo en
DiasPeriodo o CalcularTasaDias). En Python se sustituye esa señal por
excepciones explícitas: el comportamiento es equivalente (la operación no
continúa), pero un valor inválido no puede confundirse con un resultado.
"""


class ErrorFinanciero(ValueError):
    """Error base del motor financiero."""


class DatoFinancieroInvalido(ErrorFinanciero):
    """Un dato de entrada no cumple las reglas financieras del Hito 1."""


class OperacionRechazada(ErrorFinanciero):
    """La operación es válida en forma, pero las reglas del crédito la rechazan."""


class CronogramaInviable(OperacionRechazada):
    """El capital no permite un cronograma del plazo pedido con cuotas de al menos un céntimo."""


class PagoRechazado(OperacionRechazada):
    """El monto entregado no cubre el total exigible (no se admiten pagos parciales)."""
