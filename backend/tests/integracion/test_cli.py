"""Creación del administrador de plataforma por consola (sin autorregistro)."""

import pytest
from sqlalchemy import select

from app.cli import ErrorComando, crear_admin_plataforma
from app.db.modelos import Auditoria
from app.seguridad import contrasenas

pytestmark = pytest.mark.integracion


def test_crea_cuenta_de_plataforma_con_argon2id_y_auditoria(sesion):
    u = crear_admin_plataforma(sesion, "  Soporte@CreditPyme.pe ", "Clave-segura-de-prueba")
    assert (u.email, u.rol, u.estado) == ("soporte@creditpyme.pe", "PLATAFORMA", "ACTIVO")
    assert u.password_hash.startswith("$argon2id$") and contrasenas.verificar(u.password_hash, "Clave-segura-de-prueba")
    alta = sesion.scalars(select(Auditoria).where(Auditoria.id_registro == u.id_usuario)).one()
    assert (alta.accion, alta.detalle) == ("ALTA", {"rol": "PLATAFORMA", "origen": "consola"})


def test_rechaza_contrasena_debil_y_correo_repetido(sesion):
    with pytest.raises(ErrorComando, match="entre 10 y 128"):
        crear_admin_plataforma(sesion, "a@creditpyme.pe", "corta")
    crear_admin_plataforma(sesion, "b@creditpyme.pe", "Clave-segura-de-prueba")
    with pytest.raises(ErrorComando, match="ya existe"):
        crear_admin_plataforma(sesion, "B@creditpyme.pe", "Otra-clave-segura-1")
