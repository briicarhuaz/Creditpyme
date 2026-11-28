"""Primera cuenta de plataforma en un despliegue sin consola (p. ej. Render Free).

Con ``CREDITPYME_ADMIN_EMAIL`` y ``CREDITPYME_ADMIN_CLAVE_INICIAL`` definidas en el panel
del proveedor, al iniciar se crea la cuenta PLATAFORMA solo si no existe
ninguna ACTIVA (también sirve para recuperar el acceso si todas quedaron
desactivadas, y solo puede usarlo quien controla el panel del proveedor). Queda con cambio de contraseña obligatorio en el primer ingreso: la clave
inicial deja de servir en cuanto se usa. Si ya hay una cuenta de plataforma activa, no hace
nada. La contraseña nunca se registra en logs ni en la auditoría.
"""

import logging

from sqlalchemy import func, select

from app.cli import ErrorComando, crear_admin_plataforma
from app.db.modelos import Usuario

registro = logging.getLogger("creditpyme.arranque")


def crear_admin_inicial(fabrica_sesiones, email: str | None, clave: str | None) -> bool:
    if not (email and clave):
        return False
    with fabrica_sesiones() as sesion, sesion.begin():
        # Cerrojo de transacción: dos procesos que arrancan a la vez no crean dos cuentas.
        sesion.execute(select(func.pg_advisory_xact_lock(642_000_001)))
        if sesion.scalar(select(func.count()).select_from(Usuario).where(Usuario.rol == "PLATAFORMA",
                                                                         Usuario.estado == "ACTIVO")):
            registro.warning("Ya existe una cuenta de plataforma activa: se ignoran las variables de la cuenta inicial "
                             "(conviene retirarlas del panel del proveedor).")
            return False
        try:
            usuario = crear_admin_plataforma(sesion, email, clave)
        except ErrorComando as exc:
            registro.error("No se creó la cuenta inicial de plataforma: %s", exc)
            return False
        usuario.debe_cambiar_clave = True
    registro.warning("Cuenta inicial de plataforma creada para %s; debe cambiar la contraseña al ingresar.",
                     usuario.email)
    return True
