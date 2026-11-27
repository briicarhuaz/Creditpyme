"""Pruebas del reloj inyectable sin conexiones a la base de datos."""

import secrets
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import Request

from app.api.dependencias import obtener_reloj
from app.config import Configuracion
from app.main import crear_app
from app.servicios.reloj import RelojFijo, RelojSistema, fecha_local, hora_local


def test_reloj_fijo_rechaza_instante_sin_zona():
    with pytest.raises(ValueError, match="zona horaria"):
        RelojFijo(datetime(2026, 10, 31, 15, 0))


def test_reloj_fijo_normaliza_a_utc():
    instante = datetime(2026, 10, 31, 10, 0, tzinfo=timezone(timedelta(hours=-5)))
    reloj = RelojFijo(instante)

    assert reloj.ahora() == datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc)
    assert reloj.ahora().tzinfo is timezone.utc


def test_reloj_fijo_avanza():
    instante = datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc)
    reloj = RelojFijo(instante)

    reloj.avanzar(timedelta(days=1, minutes=30))

    assert reloj.ahora() == datetime(2026, 11, 1, 15, 30, tzinfo=timezone.utc)
    assert reloj.ahora().tzinfo is timezone.utc


def test_reloj_fijo_fija_y_normaliza_otro_instante():
    reloj = RelojFijo(datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc))

    reloj.fijar(datetime(2026, 11, 1, 10, 0, tzinfo=timezone(timedelta(hours=2))))

    assert reloj.ahora() == datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)
    assert reloj.ahora().tzinfo is timezone.utc


def test_reloj_fijo_rechaza_fijar_sin_zona_y_conserva_instante():
    instante = datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc)
    reloj = RelojFijo(instante)

    with pytest.raises(ValueError, match="zona horaria"):
        reloj.fijar(datetime(2026, 11, 1, 10, 0))

    assert reloj.ahora() == instante


def test_hora_y_fecha_local_de_lima():
    reloj = RelojFijo(datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc))

    assert hora_local(reloj) == datetime(2026, 10, 31, 10, 0)
    assert hora_local(reloj).tzinfo is None
    assert fecha_local(reloj) == date(2026, 10, 31)


def test_hora_y_fecha_local_respetan_zona_y_cambio_de_dia():
    reloj = RelojFijo(datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc))

    assert hora_local(reloj, "Asia/Tokyo") == datetime(2026, 11, 1, 0, 0)
    assert fecha_local(reloj, "Asia/Tokyo") == date(2026, 11, 1)


def test_reloj_sistema_devuelve_instante_actual_en_utc():
    antes = datetime.now(timezone.utc)
    instante = RelojSistema().ahora()
    despues = datetime.now(timezone.utc)

    assert instante.tzinfo is timezone.utc
    assert antes <= instante <= despues


@pytest.fixture
def config():
    return Configuracion(
        url_base_datos="postgresql+psycopg://u:p@127.0.0.1:1/x_pruebas",
        jwt_secreto=secrets.token_urlsafe(48),
    )


def test_crear_app_sin_reloj_usa_reloj_sistema(config):
    app = crear_app(config)

    assert isinstance(app.state.reloj, RelojSistema)


def test_crear_app_conserva_reloj_inyectado(config):
    reloj = RelojFijo(datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc))
    app = crear_app(config, reloj=reloj)

    assert app.state.reloj is reloj


def test_obtener_reloj_devuelve_reloj_de_la_aplicacion(config):
    reloj = RelojFijo(datetime(2026, 10, 31, 15, 0, tzinfo=timezone.utc))
    app = crear_app(config, reloj=reloj)
    request = Request({"type": "http", "app": app})

    assert obtener_reloj(request) is reloj
