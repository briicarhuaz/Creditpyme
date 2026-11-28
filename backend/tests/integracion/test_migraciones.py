"""Migraciones: base vacía, ciclo completo de subida y bajada, y coincidencia con los modelos."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.db import modelos
from app.db.base import Base

from .conftest import cabeza_migraciones, migrar, revertir, vaciar_esquema

pytestmark = pytest.mark.integracion

ESPERADAS = set(modelos.TABLAS_HITO1) | set(modelos.TABLAS_EXTENSION)


def _tablas(motor) -> set[str]:
    return set(inspect(motor).get_table_names()) - {"alembic_version"}


def test_doce_tablas_del_hito1_y_la_extension(motor):
    assert len(modelos.TABLAS_HITO1) == 12
    assert _tablas(motor) == ESPERADAS


def test_migracion_desde_base_vacia_bajada_y_subida(motor):
    vaciar_esquema(motor)
    assert _tablas(motor) == set()
    migrar(motor)
    assert _tablas(motor) == ESPERADAS
    revertir(motor)
    assert _tablas(motor) == set()
    with motor.connect() as c:
        assert c.execute(text("SELECT count(*) FROM pg_proc WHERE proname = 'auditoria_solo_insercion'")).scalar() == 0
    migrar(motor)
    assert _tablas(motor) == ESPERADAS
    with motor.connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == cabeza_migraciones()


def test_modelos_y_migracion_coinciden(motor):
    with motor.connect() as c:
        contexto = MigrationContext.configure(c, opts={"compare_type": True, "compare_server_default": True})
        diferencias = compare_metadata(contexto, Base.metadata)
    assert diferencias == []


def test_restricciones_e_indices_creados(motor):
    with motor.connect() as c:
        conteo = dict(c.execute(text(
            "SELECT contype, count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace "
            "WHERE n.nspname = 'public' AND conrelid <> 'alembic_version'::regclass GROUP BY contype"
        )).all())
        disparadores = {r[0] for r in c.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal"))}
        parcial = c.execute(text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ux_condicion_activa'")).scalar()
    assert conteo["p"] == 14           # una clave primaria por tabla (0006 añade medio_imagen)
    assert conteo["f"] == 21           # claves foráneas (simples y compuestas; 0002 añade id_usuario_invitado)
    assert conteo["c"] >= 70           # restricciones CHECK
    assert disparadores == {"trg_auditoria_sin_cambios", "trg_auditoria_sin_truncate",
                            "trg_condicion_inmutable", "trg_condicion_sin_truncate",
                            "trg_estado_cuenta_sin_cambios", "trg_estado_cuenta_sin_truncate",
                            "trg_estado_cuenta_detalle_sin_cambios", "trg_estado_cuenta_detalle_sin_truncate"}
    assert "WHERE ((estado_condicion)::text = 'ACTIVA'::text)" in parcial


def test_columnas_monetarias_y_de_tasa(motor):
    insp = inspect(motor)
    tipos = {(t, col["name"]): col["type"] for t in ESPERADAS for col in insp.get_columns(t)}
    for clave in [("venta", "monto_venta"), ("venta", "monto_financiado"), ("obligacion_pago", "amortizacion"),
                  ("pago", "monto_pagado"), ("condicion_credito", "limite_credito")]:
        assert (tipos[clave].precision, tipos[clave].scale) == (12, 2), clave
    for clave in [("condicion_credito", "valor_tasa_compensatoria"), ("condicion_credito", "valor_tasa_moratoria"),
                  ("venta", "tasa_aplicada")]:
        assert (tipos[clave].precision, tipos[clave].scale) == (12, 9), clave
    for clave in [("venta", "fecha_hora_venta"), ("venta", "fecha_corte_ciclo"), ("pago", "fecha_pago"),
                  ("auditoria", "fecha_hora"), ("estado_cuenta", "fecha_corte")]:
        assert tipos[clave].timezone is True, clave
