"""Relojes inyectables y fechas locales para producción y pruebas."""

from datetime import date, datetime, timedelta, timezone
from typing import Protocol

from app.tiempo import a_hora_local


class Reloj(Protocol):
    """Fuente de instantes con zona horaria UTC."""

    def ahora(self) -> datetime:
        """Devuelve el instante actual con zona horaria UTC."""
        ...


class RelojSistema:
    """Reloj que consulta la hora del sistema en UTC."""

    def ahora(self) -> datetime:
        """Devuelve el instante actual del sistema en UTC."""
        return datetime.now(timezone.utc)


class RelojFijo:
    """Reloj controlable que conserva un instante en UTC."""

    def __init__(self, instante: datetime):
        """Inicializa el reloj con un instante que debe tener zona horaria."""
        self.fijar(instante)

    def ahora(self) -> datetime:
        """Devuelve el instante fijado en UTC."""
        return self._instante

    def fijar(self, instante: datetime) -> None:
        """Fija un instante con zona horaria y lo convierte a UTC."""
        if instante.tzinfo is None or instante.utcoffset() is None:
            raise ValueError("se esperaba un instante con zona horaria")
        self._instante = instante.astimezone(timezone.utc)

    def avanzar(self, delta: timedelta) -> None:
        """Desplaza el instante fijado por el intervalo indicado."""
        self._instante += delta


def hora_local(reloj: Reloj, zona: str = "America/Lima") -> datetime:
    """Devuelve la hora del reloj en la zona indicada, sin zona horaria."""
    return a_hora_local(reloj.ahora(), zona)


def fecha_local(reloj: Reloj, zona: str = "America/Lima") -> date:
    """Devuelve la fecha del reloj en la zona indicada."""
    return hora_local(reloj, zona).date()
