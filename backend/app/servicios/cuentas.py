"""Cuentas de usuario y credenciales (Fase 2B-2, apartado B).

- Contraseñas con Argon2id (``app.seguridad.contrasenas``); nunca se devuelven ni se registran.
- Una contraseña asignada por un administrador es TEMPORAL (``debe_cambiar_clave``):
  hasta cambiarla, la cuenta solo puede consultar /auth/yo y cambiar su contraseña.
- ``revocar_tokens`` incrementa ``version_credenciales``: todos los tokens emitidos
  antes dejan de valer (cambio de contraseña, desactivación, reactivación y cambio
  de negocio administrado).
- Concurrencia (auditoría A2, A3 y A8 de 2B-2): toda lectura-verificación-escritura
  de credenciales bloquea la fila del usuario (``SELECT ... FOR UPDATE``) y el
  incremento de versión se hace en SQL; las operaciones que pueden dejar la
  plataforma sin administradores se serializan con un bloqueo consultivo.
- Los rechazos de seguridad sobre cuentas se auditan (ACCESO_DENEGADO).
- No hay autorregistro: las cuentas las crea un administrador (o la consola, para
  el primer administrador de plataforma).
"""

import re

from fastapi import Request
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.errores import ErrorApi, no_encontrado
from app.db.modelos import Negocio, Usuario
from app.seguridad import contrasenas

from .auditoria import rechazo_auditado, registrar

PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CERROJO_PLATAFORMA = "creditpyme:administradores-de-plataforma"


def normalizar_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not PATRON_EMAIL.match(email) or len(email) > 120:
        raise ErrorApi(422, "EMAIL_INVALIDO", "El correo electrónico no tiene un formato válido.")
    return email


def validar_clave(clave: str) -> str:
    try:
        contrasenas.validar_politica(clave)
    except contrasenas.ContrasenaInvalida as exc:
        raise ErrorApi(422, "CLAVE_INVALIDA", str(exc)) from exc
    return clave


def buscar_por_email(sesion: Session, email: str) -> Usuario | None:
    return sesion.scalars(select(Usuario).where(func.lower(Usuario.email) == email)).one_or_none()


def bloquear(sesion: Session, usuario: Usuario) -> Usuario:
    """Relee la fila con ``FOR UPDATE``: serializa los cambios concurrentes de credenciales.

    Antes se vuelcan los cambios pendientes: ``refresh`` los descartaría (por ejemplo, el hash
    nuevo asignado antes de incrementar la versión).
    """
    sesion.flush()
    sesion.refresh(usuario, with_for_update=True)
    return usuario


def revocar_tokens(sesion: Session, usuario: Usuario) -> None:
    """Incrementa la versión en SQL sobre la fila bloqueada (nunca se pierde un incremento)."""
    bloquear(sesion, usuario)
    usuario.version_credenciales = Usuario.version_credenciales + 1
    sesion.flush()
    sesion.refresh(usuario)


def crear_usuario(sesion: Session, request: Request, id_actor: int, email: str, clave: str, rol: str,
                  id_negocio_auditoria: int | None = None) -> Usuario:
    email = normalizar_email(email)
    validar_clave(clave)
    if buscar_por_email(sesion, email) is not None:
        raise ErrorApi(409, "EMAIL_DUPLICADO", "Ya existe una cuenta con ese correo electrónico.")
    usuario = Usuario(email=email, password_hash=contrasenas.hashear(clave), rol=rol, debe_cambiar_clave=True)
    sesion.add(usuario)
    sesion.flush()
    registrar(sesion, request, id_actor, "ALTA", "usuario", usuario.id_usuario, id_negocio_auditoria,
              {"email": email, "rol": rol, "clave_temporal": True})
    return usuario


def obtener_usuario(sesion: Session, id_usuario: int) -> Usuario:
    usuario = sesion.get(Usuario, id_usuario)
    if usuario is None:
        raise no_encontrado("usuario")
    return usuario


def _plataformas_activas(sesion: Session) -> int:
    return sesion.scalar(select(func.count()).select_from(Usuario)
                         .where(Usuario.rol == "PLATAFORMA", Usuario.estado == "ACTIVO"))


def _no_permitido(sesion: Session, request: Request, id_actor: int, usuario: Usuario, operacion: str, mensaje: str):
    rechazo_auditado(sesion, request, id_actor, None, "OPERACION_NO_PERMITIDA",
                     {"operacion": operacion, "id_usuario": usuario.id_usuario},
                     ErrorApi(409, "OPERACION_NO_PERMITIDA", mensaje))


def cambiar_estado(sesion: Session, request: Request, id_actor: int, usuario: Usuario, activo: bool) -> Usuario:
    nuevo = "ACTIVO" if activo else "INACTIVO"
    if not activo and usuario.id_usuario == id_actor:
        _no_permitido(sesion, request, id_actor, usuario, "DESACTIVAR", "No puede desactivar su propia cuenta.")
    if usuario.rol == "PLATAFORMA":
        # Serializa altas y bajas de administradores de plataforma: dos desactivaciones cruzadas
        # simultáneas no pueden dejar la plataforma sin administradores.
        sesion.execute(text("SELECT pg_advisory_xact_lock(hashtext(:clave))"), {"clave": CERROJO_PLATAFORMA})
        actor = sesion.get(Usuario, id_actor)
        if actor is not None:
            bloquear(sesion, actor)
            if actor.estado != "ACTIVO":  # fue desactivado mientras esperaba el bloqueo
                _no_permitido(sesion, request, id_actor, usuario, "DESACTIVAR", "Su cuenta ya no está activa.")
    bloquear(sesion, usuario)
    if usuario.estado == nuevo:
        raise ErrorApi(409, "ESTADO_SIN_CAMBIO", f"La cuenta ya está {nuevo.lower()}.")
    if not activo and usuario.rol == "PLATAFORMA" and _plataformas_activas(sesion) <= 1:
        _no_permitido(sesion, request, id_actor, usuario, "DESACTIVAR",
                      "Debe quedar al menos un administrador de plataforma activo.")
    anterior = usuario.estado
    usuario.estado = nuevo
    revocar_tokens(sesion, usuario)  # también al reactivar: los tokens anteriores no reviven (decisión 4)
    registrar(sesion, request, id_actor, "MODIFICACION" if activo else "BAJA", "usuario", usuario.id_usuario,
              detalle={"estado": {"antes": anterior, "despues": nuevo}})
    return usuario


def restablecer_clave(sesion: Session, request: Request, id_actor: int, usuario: Usuario, clave: str,
                      id_negocio_auditoria: int | None = None) -> Usuario:
    """Un administrador asigna una contraseña temporal; se cierran todas las sesiones del titular."""
    if usuario.id_usuario == id_actor:
        _no_permitido(sesion, request, id_actor, usuario, "RESTABLECER_CLAVE",
                      "Para su propia cuenta use POST /auth/cambiar-clave.")
    validar_clave(clave)
    bloquear(sesion, usuario)
    usuario.password_hash = contrasenas.hashear(clave)
    usuario.debe_cambiar_clave = True
    revocar_tokens(sesion, usuario)
    registrar(sesion, request, id_actor, "CAMBIO_CLAVE", "usuario", usuario.id_usuario, id_negocio_auditoria,
              {"origen": "administrador", "clave_temporal": True})
    return usuario


def cambiar_clave_propia(sesion: Session, request: Request, usuario: Usuario, actual: str, nueva: str) -> Usuario:
    validar_clave(nueva)
    bloquear(sesion, usuario)  # la verificación usa el hash vigente, no uno leído antes
    if not contrasenas.verificar(usuario.password_hash, actual):
        raise ErrorApi(422, "CLAVE_ACTUAL_INCORRECTA", "La contraseña actual no es correcta.")
    if contrasenas.verificar(usuario.password_hash, nueva):
        raise ErrorApi(422, "CLAVE_REPETIDA", "La contraseña nueva debe ser distinta de la actual.")
    usuario.password_hash = contrasenas.hashear(nueva)
    usuario.debe_cambiar_clave = False
    revocar_tokens(sesion, usuario)
    registrar(sesion, request, usuario.id_usuario, "CAMBIO_CLAVE", "usuario", usuario.id_usuario,
              detalle={"origen": "titular"})
    return usuario


def confirmar_credencial_vigente(sesion: Session, usuario: Usuario, hash_leido: str) -> bool:
    """Tras verificar la contraseña de un login, bloquea la fila y confirma que su hash sigue vigente.

    Si otra petición cambió o restableció la contraseña mientras se verificaba, el login debe fallar:
    de lo contrario se emitiría un token con la versión NUEVA de credenciales usando la contraseña vieja
    (verificación independiente de 2B-2). Tras esta llamada, la versión leída es la vigente.
    """
    bloquear(sesion, usuario)
    return usuario.password_hash == hash_leido


def rehash_si_vigente(sesion: Session, usuario: Usuario, hash_leido: str, clave: str) -> bool:
    """Rehash tras un login correcto solo si la contraseña no cambió mientras tanto (auditoría A3).

    Sin esta comprobación, un login lento podía reescribir el hash de una contraseña ya reemplazada.
    """
    if not contrasenas.necesita_rehash(hash_leido):
        return False
    bloquear(sesion, usuario)
    if usuario.password_hash != hash_leido:
        return False
    usuario.password_hash = contrasenas.rehashear(clave)
    return True


def negocio_activo_de(sesion: Session, id_usuario: int) -> Negocio | None:
    return sesion.scalars(select(Negocio).where(Negocio.id_usuario_admin == id_usuario,
                                                Negocio.estado == "ACTIVO")).one_or_none()
