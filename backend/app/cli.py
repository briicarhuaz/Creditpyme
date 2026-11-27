"""Comandos de administración por consola.

No existe autorregistro de administradores de plataforma. El primero se crea
aquí, con acceso al servidor:

    .venv/Scripts/python -m app.cli crear-admin-plataforma --email soporte@creditpyme.pe

La contraseña se pide de forma interactiva (no queda en el historial). Para
automatizar, puede pasarse en la variable de entorno CREDITPYME_CLAVE_NUEVA;
nunca se escribe en archivos versionados.
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import url_base_datos
from app.db.modelos import Auditoria, Usuario
from app.db.sesion import crear_fabrica_sesiones, crear_motor
from app.seguridad import contrasenas


class ErrorComando(Exception):
    pass


def crear_admin_plataforma(sesion: Session, email: str, clave: str) -> Usuario:
    """Crea una cuenta PLATAFORMA con contraseña Argon2id y registra la ALTA en auditoría."""
    email = email.strip().lower()
    if sesion.scalar(select(func.count()).select_from(Usuario).where(func.lower(Usuario.email) == email)):
        raise ErrorComando(f"ya existe una cuenta con el correo {email}")
    try:
        hash_clave = contrasenas.hashear(clave)
    except contrasenas.ContrasenaInvalida as exc:
        raise ErrorComando(str(exc)) from exc
    usuario = Usuario(email=email, password_hash=hash_clave, rol="PLATAFORMA")
    sesion.add(usuario)
    sesion.flush()
    sesion.add(Auditoria(id_usuario=usuario.id_usuario, entidad="usuario", id_registro=usuario.id_usuario,
                         accion="ALTA", detalle={"rol": "PLATAFORMA", "origen": "consola"}))
    sesion.flush()
    return usuario


def _leer_clave() -> str:
    clave = os.environ.get("CREDITPYME_CLAVE_NUEVA")
    if clave:
        return clave
    clave = getpass.getpass("Contraseña nueva: ")
    if clave != getpass.getpass("Repita la contraseña: "):
        raise ErrorComando("las contraseñas no coinciden")
    return clave


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Administración de CreditPyme")
    sub = parser.add_subparsers(dest="comando", required=True)
    admin = sub.add_parser("crear-admin-plataforma", help="Crea una cuenta de administrador de plataforma")
    admin.add_argument("--email", required=True)
    medios = sub.add_parser("limpiar-medios", help="Elimina imágenes del catálogo que ningún producto usa")
    medios.add_argument("--simular", action="store_true", help="Solo lista los archivos, sin borrarlos")
    args = parser.parse_args(argv)

    motor = crear_motor(url=url_base_datos())
    try:
        if args.comando == "limpiar-medios":
            from app.config import Configuracion
            from app.servicios.catalogo import reconciliar_medios
            directorio = Configuracion.desde_entorno().dir_medios
            with crear_fabrica_sesiones(motor)() as sesion:
                huerfanos = reconciliar_medios(sesion, directorio, eliminar=not args.simular)
            accion = "Se eliminarían" if args.simular else "Eliminados"
            print(f"{accion} {len(huerfanos)} archivo(s) huérfano(s) en {directorio / 'productos'}")
            return 0
        with crear_fabrica_sesiones(motor)() as sesion, sesion.begin():
            usuario = crear_admin_plataforma(sesion, args.email, _leer_clave())
        print(f"Cuenta de plataforma creada: {usuario.email} (id {usuario.id_usuario})")
        return 0
    except ErrorComando as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        motor.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
