"""Entorno de Alembic para CreditPyme.

La URL se obtiene de app.config (variables de entorno o .env); también puede
pasarse con ``-x url=...`` o fijarse en ``config.attributes["connection"]``
(lo usan las pruebas de integración).
"""

from logging.config import fileConfig

import sqlalchemy as sa
from alembic import context
from sqlalchemy import pool
from sqlalchemy.types import TypeDecorator

from app.db import modelos  # noqa: F401  (registra las tablas en Base.metadata)
from app.db.base import Base
from app.db.sesion import crear_motor

config = context.config
if config.config_file_name is not None and not config.attributes.get("sin_logging"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def render_item(tipo, objeto, autogen_context):
    """Escribe los tipos estrictos de la aplicación como tipos SQL estándar.

    Las migraciones no deben depender del código de la aplicación: la validación
    de ``DecimalEstricto`` e ``InstanteUTC`` ocurre en Python y no cambia el tipo
    de la columna en PostgreSQL.
    """
    if tipo == "type" and isinstance(objeto, TypeDecorator):
        impl = objeto.impl
        if isinstance(impl, sa.Numeric):
            return f"sa.Numeric(precision={impl.precision}, scale={impl.scale})"
        if isinstance(impl, sa.DateTime):
            return f"sa.DateTime(timezone={impl.timezone})"
    return False


def _url() -> str | None:
    return context.get_x_argument(as_dictionary=True).get("url")


def run_migrations_offline() -> None:
    from app.config import url_base_datos

    context.configure(
        url=_url() or url_base_datos(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_item=render_item,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    conexion_externa = config.attributes.get("connection")
    if conexion_externa is not None:
        _ejecutar(conexion_externa)
        return
    motor = crear_motor(url=_url(), poolclass=pool.NullPool)
    with motor.connect() as conexion:
        _ejecutar(conexion)


def _ejecutar(conexion) -> None:
    context.configure(
        connection=conexion,
        target_metadata=target_metadata,
        render_item=render_item,
        compare_type=True,
        compare_server_default=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
