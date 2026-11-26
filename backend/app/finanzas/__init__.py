"""Motor financiero de CreditPyme.

Implementa las reglas del Hito 1 (6.3 Marco conceptual y 7 Algoritmo) como
funciones puras sobre Decimal, sin base de datos ni API:

- periodos      7.1  DiasPeriodo
- tasas         6.3.3-6.3.6, 7.2  conversión nominal/efectiva y equivalentes
- fechas        6.3.7, 7.8  convención 30/360, ciclos de corte y pago
- gracia        6.3.7, 7.4  gracia total con capitalización única
- frances       6.3.8-6.3.11, 7.5, 7.6  cuota y cronograma
- pago_unico    6.3.12, 7.7  pago en una sola fecha
- mora          6.3.13, 7.9  interés moratorio
- pagos         6.3.14, 7.10  liquidación e imputación del pago
- validaciones  6.3.2, 7.3  límite de crédito y condición de crédito
- operaciones   6.3.1, 7.11  venta al crédito completa
"""

from .errores import CronogramaInviable, DatoFinancieroInvalido, ErrorFinanciero, OperacionRechazada, PagoRechazado
from .fechas import CicloAsignado, determinar_ciclo, dias_comerciales, fecha_valida, sumar_meses
from .frances import Cronograma, FilaCronograma, calcular_cuota_francesa, construir_cronograma, generar_cronograma_frances
from .gracia import ResultadoGracia, capitalizar_gracia
from .mora import ResultadoMora, calcular_mora
from .operaciones import ItemVenta, ResultadoVenta, calcular_monto_venta, simular_venta_credito
from .pago_unico import ResultadoPagoUnico, calcular_pago_fecha_pactada
from .pagos import ORDEN_IMPUTACION, Imputacion, Liquidacion, Obligacion, imputar_pago, liquidar_obligacion, registrar_pago
from .periodos import Periodo, dias_periodo
from .redondeo import a_decimal, redondear_monto, tasa_porcentual
from .tasas import Tasa, TipoTasa, efectiva_a_efectiva, nominal_a_efectiva, tasa_efectiva_dias, tasa_efectiva_mensual
from .validaciones import CondicionCredito, Modalidad, ModalidadProducto, validar_credito, validar_numero_cuotas

__all__ = [name for name in dir() if not name.startswith("_")]
