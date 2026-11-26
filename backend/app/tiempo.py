"""Conversión entre la hora local del negocio y los instantes UTC guardados.

- La base de datos guarda instantes (TIMESTAMPTZ) en UTC.
- Las reglas del Hito 1 (hora de corte, 7.8) se aplican en la hora local del
  negocio: el motor financiero recibe ``datetime`` locales sin zona horaria.
- Cada negocio declara su zona IANA (``negocio.zona_horaria``, por defecto
  America/Lima).
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ZONA_POR_DEFECTO = "America/Lima"


def a_instante(local: datetime, zona: str = ZONA_POR_DEFECTO) -> datetime:
    """Hora local del negocio (sin zona) -> instante UTC con zona horaria."""
    if local.tzinfo is not None:
        raise ValueError("se esperaba una hora local sin zona horaria")
    return local.replace(tzinfo=ZoneInfo(zona)).astimezone(timezone.utc)


def a_hora_local(instante: datetime, zona: str = ZONA_POR_DEFECTO) -> datetime:
    """Instante con zona horaria -> hora local del negocio sin zona (entrada del motor)."""
    if instante.tzinfo is None:
        raise ValueError("se esperaba un instante con zona horaria")
    return instante.astimezone(ZoneInfo(zona)).replace(tzinfo=None)
