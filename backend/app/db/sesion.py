"""Motor y sesiones de SQLAlchemy.

Cada conexión fija ``timezone = 'UTC'``: los instantes TIMESTAMPTZ se leen
siempre en UTC, sea cual sea la configuración del servidor o del equipo.
"""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import url_base_datos


def crear_motor(url: str | None = None, pruebas: bool = False, **opciones) -> Engine:
    return create_engine(
        url or url_base_datos(pruebas=pruebas),
        connect_args={"options": "-c timezone=UTC", "connect_timeout": 10},  # Neon puede tardar al reanudar
        pool_pre_ping=True,
        **opciones,
    )


def crear_fabrica_sesiones(motor: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=motor, expire_on_commit=False)
