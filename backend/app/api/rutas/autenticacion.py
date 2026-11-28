"""Inicio de sesión y datos de la sesión actual.

No existe autorregistro: las cuentas las crean los administradores (plataforma
y negocio) con una contraseña temporal; el primer administrador de plataforma
se crea por consola (``python -m app.cli crear-admin-plataforma``).

Auditoría (Tabla 29 y extensión de la Fase 2A):
- LOGIN: acceso concedido, con el usuario y su negocio.
- LOGIN_FALLIDO: acceso rechazado. Con usuario si el correo existe; sin usuario
  si no existe. ``detalle`` guarda el correo intentado (normalizado) y el
  motivo, nunca la contraseña.
"""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.contexto import AccesoDenegado, Contexto, resolver_contexto
from app.api.dependencias import SESION, contexto_actual, obtener_config
from app.api.errores import ErrorApi
from app.api.esquemas import (
    CuentaCliente,
    EntradaCambioClave,
    EntradaLogin,
    NegocioResumen,
    SalidaToken,
    SalidaYo,
)
from app.servicios import cuentas
from app.config import Configuracion
from app.db.modelos import Auditoria, Negocio, Usuario
from app.seguridad import contrasenas
from app.seguridad.tokens import emitir

router = APIRouter(prefix="/auth", tags=["autenticación"])

MENSAJE_CREDENCIALES = "Correo o contraseña incorrectos."


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _auditar(sesion: Session, accion: str, request: Request, id_usuario: int | None,
             id_negocio: int | None, detalle: dict) -> None:
    sesion.add(Auditoria(
        id_usuario=id_usuario, id_negocio=id_negocio, entidad="usuario", id_registro=id_usuario,
        accion=accion, detalle=detalle, ip=_ip(request),
    ))


def rechazar_acceso(sesion: Session, request: Request, id_usuario: int | None, email: str, motivo: str,
                    error: ErrorApi):
    """Registra el intento fallido en su propia transacción y responde con ``error``.

    Se descarta cualquier otro cambio pendiente de la sesión antes de registrar,
    de modo que un acceso rechazado solo añade su fila de auditoría. Se recibe el
    id (no el objeto) para no recargar el usuario después del rollback.
    """
    sesion.rollback()
    _auditar(sesion, "LOGIN_FALLIDO", request, id_usuario, None, {"email": email, "motivo": motivo})
    sesion.commit()
    raise error


@router.post("/login", response_model=SalidaToken, summary="Iniciar sesión con correo y contraseña",
             responses={401: {"description": "Credenciales inválidas"}, 403: {"description": "Cuenta deshabilitada"},
                        429: {"description": "Demasiados intentos fallidos"}})
def iniciar_sesion(datos: EntradaLogin, request: Request, sesion: Session = SESION,
                   config: Configuracion = Depends(obtener_config)):
    email = datos.email.strip().lower()
    ip = _ip(request)
    limitador = request.app.state.limitador
    usuario = sesion.scalars(select(Usuario).where(func.lower(Usuario.email) == email)).one_or_none()
    id_usuario = usuario.id_usuario if usuario else None
    hash_guardado = usuario.password_hash if usuario else None

    espera = limitador.segundos_de_espera(email, ip)
    if espera:
        # Sin verificar la contraseña: no se consume Argon2 mientras dura el bloqueo.
        rechazar_acceso(sesion, request, id_usuario, email, "DEMASIADOS_INTENTOS", ErrorApi(
            429, "DEMASIADOS_INTENTOS", "Demasiados intentos fallidos; espere antes de reintentar.",
            cabeceras={"Retry-After": str(espera)}))

    # Se verifica siempre un hash (señuelo si el correo no existe) para no revelar qué correos existen.
    # Además, la contraseña verificada debe seguir vigente (no reemplazada durante la verificación).
    if (not contrasenas.verificar(hash_guardado, datos.password) or usuario is None
            or not cuentas.confirmar_credencial_vigente(sesion, usuario, hash_guardado)):
        limitador.registrar_fallo(email, ip)
        rechazar_acceso(sesion, request, id_usuario, email, "CREDENCIALES_INVALIDAS",
                        ErrorApi(401, "CREDENCIALES_INVALIDAS", MENSAJE_CREDENCIALES,
                                 cabeceras={"WWW-Authenticate": "Bearer"}))
    try:
        contexto = resolver_contexto(sesion, usuario)
    except AccesoDenegado as exc:
        # La contraseña era correcta: se informa que la cuenta no está habilitada.
        rechazar_acceso(sesion, request, id_usuario, email, exc.motivo,
                        ErrorApi(403, "CUENTA_DESHABILITADA", exc.mensaje))
    if datos.perfil and datos.perfil != usuario.rol:
        # Solo se informa tras una contraseña correcta: no revela qué correos existen ni su perfil a terceros.
        rechazar_acceso(sesion, request, id_usuario, email, "PERFIL_INCORRECTO", ErrorApi(
            403, "PERFIL_INCORRECTO", "Esta cuenta no corresponde al perfil seleccionado. Elige el perfil correcto."))
    limitador.registrar_exito(email)
    cuentas.rehash_si_vigente(sesion, usuario, hash_guardado, datos.password)
    _auditar(sesion, "LOGIN", request, id_usuario, contexto.id_negocio, {"rol": usuario.rol})
    # El COMMIT (auditoría y rehash) ocurre al cerrar SESION, antes de enviar la respuesta.
    token, expira = emitir(id_usuario, usuario.rol, usuario.version_credenciales, config)
    return SalidaToken(access_token=token, expira_en=expira, rol=usuario.rol,
                       debe_cambiar_clave=usuario.debe_cambiar_clave)


@router.post("/cambiar-clave", response_model=SalidaToken, summary="Cambiar la contraseña propia",
             responses={422: {"description": "Contraseña actual incorrecta o nueva no válida"}})
def cambiar_clave(datos: EntradaCambioClave, request: Request, contexto: Contexto = Depends(contexto_actual),
                  sesion: Session = SESION, config: Configuracion = Depends(obtener_config)):
    """Cambia la contraseña del titular, cierra todas sus sesiones anteriores y devuelve un token nuevo.

    Es la única operación (junto con /auth/yo) permitida con una contraseña temporal.
    """
    usuario = contexto.usuario
    limitador = request.app.state.limitador
    espera = limitador.segundos_de_espera(usuario.email, _ip(request))
    if espera:
        rechazar_acceso(sesion, request, usuario.id_usuario, usuario.email, "DEMASIADOS_INTENTOS", ErrorApi(
            429, "DEMASIADOS_INTENTOS", "Demasiados intentos fallidos; espere antes de reintentar.",
            cabeceras={"Retry-After": str(espera)}))
    try:
        cuentas.cambiar_clave_propia(sesion, request, usuario, datos.clave_actual, datos.clave_nueva)
    except ErrorApi as exc:
        if exc.codigo == "CLAVE_ACTUAL_INCORRECTA":
            limitador.registrar_fallo(usuario.email, _ip(request))
            sesion.rollback()
            _auditar(sesion, "ACCESO_DENEGADO", request, usuario.id_usuario, contexto.id_negocio,
                     {"motivo": "CLAVE_ACTUAL_INCORRECTA", "operacion": "CAMBIO_CLAVE"})
            sesion.commit()
        raise
    token, expira = emitir(usuario.id_usuario, usuario.rol, usuario.version_credenciales, config)
    return SalidaToken(access_token=token, expira_en=expira, rol=usuario.rol, debe_cambiar_clave=False)


@router.get("/yo", response_model=SalidaYo, summary="Datos de la sesión actual")
def yo(contexto: Contexto = Depends(contexto_actual), sesion: Session = SESION):
    u = contexto.usuario
    nombres = {}
    if contexto.cuentas_cliente:
        ids = {c.id_negocio for c in contexto.cuentas_cliente}
        nombres = dict(sesion.execute(select(Negocio.id_negocio, Negocio.nombre_comercial)
                                      .where(Negocio.id_negocio.in_(ids))).all())
    return SalidaYo(
        id_usuario=u.id_usuario, email=u.email, rol=u.rol, debe_cambiar_clave=u.debe_cambiar_clave,
        negocio=NegocioResumen.model_validate(contexto.negocio) if contexto.negocio else None,
        cuentas=[CuentaCliente(id_cliente=c.id_cliente, id_negocio=c.id_negocio, negocio=nombres[c.id_negocio],
                               nombres=c.nombres) for c in contexto.cuentas_cliente],
    )


@router.post("/logout", status_code=204, summary="Cerrar y revocar las sesiones vigentes del usuario")
def logout(request: Request, contexto: Contexto = Depends(contexto_actual), sesion: Session = SESION):
    cuentas.revocar_tokens(sesion, contexto.usuario)
    _auditar(sesion, "MODIFICACION", request, contexto.usuario.id_usuario, contexto.id_negocio,
             {"operacion": "LOGOUT", "sesiones_revocadas": True})
    return Response(status_code=204)
