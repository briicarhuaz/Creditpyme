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
import json
import os
import sys
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import url_base_datos
from app.db.modelos import Auditoria, Negocio, Usuario
from app.db.sesion import crear_fabrica_sesiones, crear_motor
from app.seguridad import contrasenas
from app.servicios import cortes
from app.servicios.reloj import RelojSistema
from app.tiempo import a_instante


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


def _fecha_hora_local(valor: str) -> datetime:
    try:
        local = datetime.fromisoformat(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("indique una fecha y hora local ISO sin zona") from exc
    if local.tzinfo is not None or "T" not in valor:
        raise argparse.ArgumentTypeError("indique una fecha y hora local ISO sin zona")
    return local


def _id_negocio(valor: str) -> int:
    try:
        identificador = int(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("el id de negocio debe ser un entero positivo") from exc
    if not 1 <= identificador <= 2**63 - 1:
        raise argparse.ArgumentTypeError("el id de negocio debe ser un entero positivo de 64 bits")
    return identificador


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Administración de CreditPyme")
    sub = parser.add_subparsers(dest="comando", required=True)
    admin = sub.add_parser("crear-admin-plataforma", help="Crea una cuenta de administrador de plataforma")
    admin.add_argument("--email", required=True)
    medios = sub.add_parser("limpiar-medios", help="Elimina imágenes del catálogo que ningún producto usa")
    medios.add_argument("--simular", action="store_true", help="Solo lista los archivos, sin borrarlos")
    corte = sub.add_parser("corte", help="Recupera los cortes vencidos de los calendarios originales de cada cliente activo")
    corte.add_argument("--fecha-hora", type=_fecha_hora_local, help="Fecha y hora ISO local del negocio, sin zona")
    corte.add_argument("--id-negocio", type=_id_negocio)
    args = parser.parse_args(argv)

    motor = crear_motor(url=url_base_datos())
    try:
        if args.comando == "corte":
            resumen = {"generados": [], "existentes": 0, "sin_deuda": 0}
            ahora = RelojSistema().ahora()
            with crear_fabrica_sesiones(motor)() as sesion, sesion.begin():
                consulta = select(Negocio).where(Negocio.estado == "ACTIVO").order_by(Negocio.id_negocio)
                if args.id_negocio is not None:
                    consulta = consulta.where(Negocio.id_negocio == args.id_negocio)
                for negocio in sesion.scalars(consulta):
                    referencia = a_instante(args.fecha_hora, negocio.zona_horaria) if args.fecha_hora else ahora
                    resultado = cortes.generar(sesion, referencia, id_negocio=negocio.id_negocio)
                    resumen["generados"].extend(resultado["generados"])
                    resumen["existentes"] += resultado["existentes"]
                    resumen["sin_deuda"] += resultado["sin_deuda"]
            print(json.dumps(resumen))
            return 0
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
