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

from sqlalchemy import select

from app.db.modelos import Negocio
from app.servicios import cortes
from app.servicios.reloj import Reloj

registro = logging.getLogger("creditpyme.cortes")


def ejecutar_cortes(fabrica_sesiones, reloj: Reloj) -> dict:
    """Una ejecución completa: una transacción por negocio activo.

    Así los cerrojos de clientes de un negocio se liberan al terminar ese negocio
    (no al final de toda la ejecución) y el fallo de uno no revierte a los demás.
    Todos usan el mismo instante de referencia.
    """
    referencia = reloj.ahora()
    with fabrica_sesiones() as sesion:
        negocios = sesion.scalars(select(Negocio.id_negocio).where(Negocio.estado == "ACTIVO")
                                  .order_by(Negocio.id_negocio)).all()
    resumen = {"generados": [], "existentes": 0, "sin_deuda": 0, "fallidos": []}
    for id_negocio in negocios:
        try:
            with fabrica_sesiones() as sesion, sesion.begin():
                parcial = cortes.generar(sesion, referencia, id_negocio=id_negocio)
        except Exception:
            registro.exception("Falló la generación de cortes del negocio %s", id_negocio)
            resumen["fallidos"].append(id_negocio)
            continue
        resumen["generados"].extend(parcial["generados"])
        resumen["existentes"] += parcial["existentes"]
        resumen["sin_deuda"] += parcial["sin_deuda"]
    return resumen


def configurar_registro() -> None:
    """Hace visible el resumen INFO en la salida de uvicorn (sin duplicar manejadores)."""
    if not registro.handlers:
        manejador = logging.StreamHandler()
        manejador.setFormatter(logging.Formatter("%(levelname)s:     %(asctime)s %(name)s %(message)s"))
        registro.addHandler(manejador)
    registro.setLevel(logging.INFO)


async def programar_cortes(app, intervalo_segundos: int) -> None:
    """Bucle de la tarea: ejecuta al iniciar y luego cada intervalo."""
    configurar_registro()
    while True:
        try:
            resumen = await asyncio.to_thread(ejecutar_cortes, app.state.fabrica_sesiones, app.state.reloj)
            app.state.ultimo_corte_programado = resumen
            registro.info("Cortes programados: %d nuevos, %d existentes, %d sin deuda, %d negocios con fallo",
                          len(resumen["generados"]), resumen["existentes"], resumen["sin_deuda"],
                          len(resumen["fallidos"]))
        except asyncio.CancelledError:
            raise
        except Exception:  # se reintenta en el siguiente ciclo
            registro.exception("Falló la generación programada de cortes")
        await asyncio.sleep(intervalo_segundos)
