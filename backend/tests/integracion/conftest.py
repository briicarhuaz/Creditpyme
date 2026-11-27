"""Infraestructura de las pruebas de integración con PostgreSQL.

Requisitos: ``docker compose up -d`` y el archivo .env (ver backend/README.md).

- Por defecto, si la base de pruebas no responde, estas pruebas se OMITEN para
  que el motor financiero pueda probarse sin Docker.
- Con ``CREDITPYME_INTEGRACION_OBLIGATORIA=1`` la falta de base de datos hace
  FALLAR la ejecución (modo para validar la persistencia, auditoría B2).

Seguridad: el esquema de la base de pruebas se vacía al empezar. Antes de
hacerlo, ``vaciar_esquema`` comprueba sobre la propia conexión que la base se
llama ``*_pruebas`` y que no es la base de desarrollo (auditoría B1).
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import url_base_datos
from app.db.sesion import crear_motor

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
SUFIJO_PRUEBAS = "_pruebas"


def _obligatoria() -> bool:
    return os.environ.get("CREDITPYME_INTEGRACION_OBLIGATORIA") == "1"


def _omitir_o_fallar(motivo: str):
    if _obligatoria():
        pytest.fail(f"integración obligatoria: {motivo}", pytrace=False)
    pytest.skip(motivo)


def _base_de_desarrollo() -> str | None:
    try:
        return make_url(url_base_datos(pruebas=False)).database
    except RuntimeError:
        return None


def comprobar_base_de_pruebas(nombre: str | None) -> None:
    """Detiene todo si ``nombre`` no es inequívocamente una base de pruebas."""
    desarrollo = _base_de_desarrollo()
    if not nombre or not nombre.endswith(SUFIJO_PRUEBAS) or nombre == desarrollo:
        pytest.exit(
            f"Por seguridad no se vacía la base {nombre!r}: debe terminar en {SUFIJO_PRUEBAS!r} "
            f"y ser distinta de la base de desarrollo ({desarrollo!r}).",
            returncode=3,
        )


def configuracion_alembic(conexion) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["connection"] = conexion
    cfg.attributes["sin_logging"] = True
    return cfg


def cabeza_migraciones() -> str:
    """Revisión «head» del repositorio de migraciones (evita fijar la versión en las pruebas)."""
    from alembic.script import ScriptDirectory
    return ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()


def vaciar_esquema(motor) -> None:
    with motor.begin() as conexion:
        comprobar_base_de_pruebas(conexion.execute(text("SELECT current_database()")).scalar())
        conexion.execute(text("DROP SCHEMA public CASCADE"))
        conexion.execute(text("CREATE SCHEMA public"))


def migrar(motor, destino: str = "head") -> None:
    with motor.begin() as conexion:
        command.upgrade(configuracion_alembic(conexion), destino)


def revertir(motor, destino: str = "base") -> None:
    with motor.begin() as conexion:
        comprobar_base_de_pruebas(conexion.execute(text("SELECT current_database()")).scalar())
        command.downgrade(configuracion_alembic(conexion), destino)


@pytest.fixture(scope="session")
def motor():
    try:
        url = url_base_datos(pruebas=True)
    except RuntimeError as exc:
        _omitir_o_fallar(f"sin configuración de base de datos: {exc}")
    comprobar_base_de_pruebas(make_url(url).database)
    motor = crear_motor(url=url)
    try:
        with motor.connect() as conexion:
            conexion.execute(text("SELECT 1"))
    except OperationalError as exc:
        _omitir_o_fallar(f"PostgreSQL no disponible ({exc.__class__.__name__}); ejecute: docker compose up -d")
    vaciar_esquema(motor)
    migrar(motor)
    yield motor
    motor.dispose()


@pytest.fixture
def entorno_api(motor, tmp_path):
    """API sobre la base de pruebas, dentro de una transacción que se revierte al terminar.

    La API y la prueba comparten una conexión: los COMMIT de cada petición se
    convierten en puntos de guardado, de modo que la prueba ve lo que la API
    confirmó y nada sobrevive a la prueba.
    """
    import secrets
    from types import SimpleNamespace

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app.config import Configuracion
    from app.main import crear_app

    conexion = motor.connect()
    transaccion = conexion.begin()
    config = Configuracion(url_base_datos=motor.url.render_as_string(hide_password=False),
                           jwt_secreto=secrets.token_urlsafe(48), entorno="pruebas",
                           dir_medios=tmp_path / "medios")  # nunca en el repositorio
    app = crear_app(config)
    app.state.fabrica_sesiones = sessionmaker(bind=conexion, join_transaction_mode="create_savepoint",
                                              expire_on_commit=False)
    s = Session(bind=conexion, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        with TestClient(app, raise_server_exceptions=False) as http:
            yield SimpleNamespace(http=http, sesion=s, config=config, app=app)
    finally:
        s.close()
        transaccion.rollback()
        conexion.close()


@pytest.fixture
def sesion(motor):
    """Sesión dentro de una transacción que se revierte al terminar cada prueba."""
    conexion = motor.connect()
    transaccion = conexion.begin()
    s = Session(bind=conexion, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield s
    finally:
        s.close()
        transaccion.rollback()
        conexion.close()
