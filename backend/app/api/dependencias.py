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

from collections.abc import Callable, Iterator

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Configuracion
from app.db.modelos import Usuario
from app.seguridad.tokens import TokenInvalido, decodificar

from .contexto import AccesoDenegado, Contexto, resolver_contexto
from .errores import no_autenticado, permiso_denegado

_portador = HTTPBearer(auto_error=False, description="Token obtenido en POST /auth/login")


def obtener_config(request: Request) -> Configuracion:
    return request.app.state.config


def obtener_sesion(request: Request) -> Iterator[Session]:
    sesion: Session = request.app.state.fabrica_sesiones()
    try:
        yield sesion
        sesion.commit()
    except Exception:
        sesion.rollback()
        raise
    finally:
        sesion.close()


# Objeto único y compartido: COMMIT antes de la respuesta y la misma sesión en toda la petición.
SESION = Depends(obtener_sesion, scope="function")


def contexto_actual(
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
    try:
        return resolver_contexto(sesion, usuario)
    except AccesoDenegado as exc:
        raise no_autenticado("ACCESO_REVOCADO", exc.mensaje) from exc


def requiere_rol(*roles: str) -> Callable[..., Contexto]:
    """Dependencia que exige uno de ``roles``; responde 403 en caso contrario."""

    def _verificar(contexto: Contexto = Depends(contexto_actual)) -> Contexto:
        if contexto.rol not in roles:
            raise permiso_denegado()
        return contexto

    return _verificar


solo_plataforma = requiere_rol("PLATAFORMA")
solo_negocio = requiere_rol("NEGOCIO")
solo_cliente = requiere_rol("CLIENTE")
