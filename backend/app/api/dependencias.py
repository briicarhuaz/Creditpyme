"""Dependencias comunes: configuración, sesión transaccional, autenticación y perfiles.

Transacciones: cada petición usa una sesión propia. Si el endpoint termina sin
error se hace COMMIT; ante cualquier excepción, ROLLBACK. Así una petición
fallida nunca deja cambios a medias. (El inicio de sesión fallido confirma
explícitamente su registro de auditoría antes de responder con error.)

La sesión se declara con ``scope="function"`` (``SESION``): FastAPI cierra la
dependencia —y por tanto hace el COMMIT— ANTES de enviar la respuesta. Con el
alcance por defecto («request») el COMMIT ocurriría después de enviar un 200, y
un fallo al confirmar no podría convertirse en un error (auditoría A1 de 2B-1).
Todas las rutas deben usar ``SESION``, nunca ``Depends(obtener_sesion)``.
"""

import logging
from collections.abc import Callable, Iterator

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Configuracion
from app.db.modelos import Usuario
from app.servicios.auditoria import denegar_con_auditoria, rechazo_auditado
from app.servicios.reloj import Reloj
from app.seguridad.tokens import TokenInvalido, decodificar

from .contexto import AccesoDenegado, Contexto, resolver_contexto
from .errores import ErrorApi, no_autenticado, permiso_denegado

_portador = HTTPBearer(auto_error=False, description="Token obtenido en POST /auth/login")


def obtener_config(request: Request) -> Configuracion:
    return request.app.state.config


def obtener_reloj(request: Request) -> Reloj:
    """Devuelve el reloj configurado en la aplicación."""
    return request.app.state.reloj


def obtener_sesion(request: Request) -> Iterator[Session]:
    sesion: Session = request.app.state.fabrica_sesiones()
    try:
        yield sesion
        sesion.commit()
    except Exception:
        sesion.rollback()
        _ejecutar_tareas(sesion, "tras_rollback")
        raise
    else:
        _ejecutar_tareas(sesion, "tras_commit")
    finally:
        sesion.close()


def _ejecutar_tareas(sesion: Session, clave: str) -> None:
    """Efectos fuera de la base (archivos) ligados al resultado de la transacción."""
    for tarea in sesion.info.pop(clave, []):
        try:
            tarea()
        except Exception:  # un efecto secundario fallido no debe alterar la respuesta ya decidida
            logging.getLogger("creditpyme.api").exception("Falló una tarea %s", clave)
    sesion.info.pop("tras_commit" if clave == "tras_rollback" else "tras_rollback", None)


# Objeto único y compartido: COMMIT antes de la respuesta y la misma sesión en toda la petición.
SESION = Depends(obtener_sesion, scope="function")


def contexto_actual(
    request: Request,
    credenciales: HTTPAuthorizationCredentials | None = Depends(_portador),
    sesion: Session = SESION,
    config: Configuracion = Depends(obtener_config),
) -> Contexto:
    """Valida el token y reconstruye el contexto desde la base de datos."""
    if credenciales is None or credenciales.scheme.lower() != "bearer" or not credenciales.credentials:
        raise no_autenticado()
    try:
        reclamos = decodificar(credenciales.credentials, config)
    except TokenInvalido as exc:
        if exc.motivo == "expirado":
            raise no_autenticado("TOKEN_EXPIRADO", "La sesión expiró; inicie sesión nuevamente.") from exc
        raise no_autenticado("TOKEN_INVALIDO", "El token de acceso no es válido.") from exc
    usuario = sesion.get(Usuario, reclamos.id_usuario)
    # Un token de un usuario inexistente o cuyo perfil cambió deja de ser válido.
    if usuario is None or usuario.rol != reclamos.rol:
        raise no_autenticado("TOKEN_INVALIDO", "El token de acceso no es válido.")
    # Cambio de contraseña, desactivación, reactivación o cambio de negocio: tokens anteriores revocados.
    # Usar un token revocado es un evento de seguridad (auditoría A7 de 2B-2).
    if usuario.version_credenciales != reclamos.version:
        rechazo_auditado(sesion, request, usuario.id_usuario, None, "TOKEN_REVOCADO", {"jti": reclamos.jti},
                         no_autenticado("SESION_REVOCADA", "La sesión fue cerrada; inicie sesión nuevamente."))
    try:
        return resolver_contexto(sesion, usuario, emitido=reclamos.emitido)
    except AccesoDenegado as exc:
        raise no_autenticado("ACCESO_REVOCADO", exc.mensaje) from exc


def contexto_operativo(contexto: Contexto = Depends(contexto_actual)) -> Contexto:
    """Contexto para operar: una contraseña temporal solo permite /auth/yo y /auth/cambiar-clave."""
    if contexto.usuario.debe_cambiar_clave:
        raise ErrorApi(403, "CAMBIO_DE_CLAVE_REQUERIDO",
                       "Debe cambiar la contraseña temporal antes de continuar (POST /auth/cambiar-clave).")
    return contexto


def requiere_rol(*roles: str) -> Callable[..., Contexto]:
    """Dependencia que exige uno de ``roles``; responde 403 y audita el intento en caso contrario."""

    def _verificar(request: Request, contexto: Contexto = Depends(contexto_operativo),
                   sesion: Session = SESION) -> Contexto:
        if contexto.rol not in roles:
            denegar_con_auditoria(sesion, request, contexto, "PERMISO_INSUFICIENTE",
                                  {"ruta": request.url.path, "metodo": request.method}, permiso_denegado())
        return contexto

    return _verificar


solo_plataforma = requiere_rol("PLATAFORMA")
solo_negocio = requiere_rol("NEGOCIO")
solo_cliente = requiere_rol("CLIENTE")
