"""Generación periódica de cortes (enunciado, punto 6: el listado se genera en la fecha de corte).

Se activa con ``CREDITPYME_CORTES_INTERVALO_SEGUNDOS`` (0 = desactivada). Cada
ejecución llama a ``cortes.generar`` con el reloj del servidor para todos los
negocios activos. La generación es idempotente: los estados existentes no se
reescriben ni se duplican, de modo que una ejecución repetida, simultánea con la
API o con otro proceso solo cuenta los ya existentes. Un fallo se registra y se
reintenta en el siguiente intervalo; nunca detiene la API.
"""

import asyncio
import logging

from app.servicios import cortes
from app.servicios.reloj import Reloj

registro = logging.getLogger("creditpyme.cortes")


def ejecutar_cortes(fabrica_sesiones, reloj: Reloj) -> dict:
    """Una ejecución completa en su propia transacción."""
    with fabrica_sesiones() as sesion, sesion.begin():
        return cortes.generar(sesion, reloj.ahora())


async def programar_cortes(app, intervalo_segundos: int) -> None:
    """Bucle de la tarea: ejecuta al iniciar y luego cada intervalo."""
    while True:
        try:
            resumen = await asyncio.to_thread(ejecutar_cortes, app.state.fabrica_sesiones, app.state.reloj)
            app.state.ultimo_corte_programado = resumen
            registro.info("Cortes programados: %d nuevos, %d existentes, %d sin deuda",
                          len(resumen["generados"]), resumen["existentes"], resumen["sin_deuda"])
        except asyncio.CancelledError:
            raise
        except Exception:  # se reintenta en el siguiente ciclo
            registro.exception("Falló la generación programada de cortes")
        await asyncio.sleep(intervalo_segundos)
