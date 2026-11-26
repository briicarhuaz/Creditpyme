"""Almacenamiento seguro de contraseñas con Argon2id.

- Parámetros: perfil RFC 9106 de memoria reducida de argon2-cffi (Argon2id,
  t=3, m=64 MiB, p=4, sal aleatoria de 16 bytes). El hash incluye algoritmo,
  versión, parámetros y sal (formato PHC), por lo que puede verificarse aunque
  los parámetros cambien en el futuro (``necesita_rehash``).
- Nunca se guarda ni se registra la contraseña en claro.
- ``verificar`` no distingue entre «usuario inexistente» y «contraseña errónea»:
  ante un correo desconocido (o un hash ilegible) se verifica contra un hash
  señuelo para que el tiempo de respuesta no revele qué correos existen. Es una
  mitigación: los hashes antiguos con otros parámetros tardan distinto hasta que
  el rehash automático los actualiza; la limitación de intentos la complementa.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.profiles import RFC_9106_LOW_MEMORY

LONGITUD_MINIMA = 10
LONGITUD_MAXIMA = 128

_hasher = PasswordHasher.from_parameters(RFC_9106_LOW_MEMORY)
_HASH_SENUELO = _hasher.hash("contraseña-señuelo-que-nunca-coincide")


class ContrasenaInvalida(ValueError):
    """La contraseña nueva no cumple la política mínima."""


def validar_politica(clave: str) -> None:
    if not isinstance(clave, str) or not LONGITUD_MINIMA <= len(clave) <= LONGITUD_MAXIMA:
        raise ContrasenaInvalida(
            f"la contraseña debe tener entre {LONGITUD_MINIMA} y {LONGITUD_MAXIMA} caracteres"
        )


def hashear(clave: str) -> str:
    """Devuelve el hash Argon2id (formato PHC) de una contraseña nueva."""
    validar_politica(clave)
    return _hasher.hash(clave)


def rehashear(clave: str) -> str:
    """Nuevo hash con los parámetros actuales para una contraseña ya verificada (sin aplicar la política)."""
    return _hasher.hash(clave)


def verificar(hash_guardado: str | None, clave: str) -> bool:
    """True si ``clave`` corresponde a ``hash_guardado``. Con ``None`` usa el señuelo y devuelve False."""
    if not isinstance(clave, str) or len(clave) > LONGITUD_MAXIMA:
        clave = ""
    try:
        return _hasher.verify(hash_guardado or _HASH_SENUELO, clave) and hash_guardado is not None
    except (VerifyMismatchError, VerificationError):
        return False
    except InvalidHashError:
        # Hash ilegible: se ejecuta igualmente Argon2 con el señuelo para no responder más rápido.
        _verificar_senuelo(clave)
        return False


def _verificar_senuelo(clave: str) -> None:
    try:
        _hasher.verify(_HASH_SENUELO, clave)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        pass


def necesita_rehash(hash_guardado: str) -> bool:
    """True si el hash se generó con parámetros distintos de los actuales."""
    try:
        return _hasher.check_needs_rehash(hash_guardado)
    except InvalidHashError:
        return True
