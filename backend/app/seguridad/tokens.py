"""Tokens de acceso firmados (JWT, HS256).

Contenido: ``sub`` (id del usuario), ``rol``, ``ver`` (versión de credenciales
del usuario al emitirse), ``iat``, ``emi`` (instante de emisión en microsegundos,
la misma precisión de PostgreSQL: el ``iat`` estándar está en segundos y no basta
para distinguir un token emitido justo antes de una reactivación), ``exp``,
``iss``, ``aud`` y ``jti``. Si la
versión guardada en la base cambia (cambio de contraseña, desactivación,
reactivación, cambio de negocio), todos los tokens anteriores dejan de valer. El token NO contiene el negocio ni el cliente: ese contexto
se obtiene en cada petición desde la base de datos (ver ``app/api/contexto.py``).

Validación: solo se acepta HS256 (se rechaza ``alg: none`` y cualquier otro),
con firma, emisor, audiencia y expiración obligatorios y sin tolerancia de
reloj. El token es portador: viaja en ``Authorization: Bearer``.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from app.config import Configuracion

ALGORITMO = "HS256"
RECLAMOS_OBLIGATORIOS = ["sub", "rol", "ver", "iat", "emi", "exp", "iss", "aud", "jti"]
MAXIMO_BIGINT = 2**63 - 1


class TokenInvalido(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo  # "expirado" | "invalido"


@dataclass(frozen=True)
class Reclamos:
    id_usuario: int
    rol: str
    version: int
    jti: str
    emitido: datetime
    expira: datetime


def emitir(id_usuario: int, rol: str, version: int, config: Configuracion,
           ahora: datetime | None = None) -> tuple[str, datetime]:
    """Firma un token para ``id_usuario``. Devuelve el token y su instante de expiración (UTC)."""
    preciso = ahora or datetime.now(timezone.utc)
    ahora = preciso.replace(microsecond=0)
    expira = ahora + timedelta(minutes=config.jwt_minutos)
    carga = {
        "sub": str(id_usuario),
        "rol": rol,
        "ver": version,
        "iat": ahora,
        "emi": int(ahora.timestamp()) * 1_000_000 + preciso.microsecond,  # entero exacto, sin float
        "exp": expira,
        "iss": config.emisor,
        "aud": config.audiencia,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(carga, config.jwt_secreto, algorithm=ALGORITMO), expira


def decodificar(token: str, config: Configuracion) -> Reclamos:
    try:
        carga = jwt.decode(
            token,
            config.jwt_secreto,
            algorithms=[ALGORITMO],
            audience=config.audiencia,
            issuer=config.emisor,
            options={"require": RECLAMOS_OBLIGATORIOS},
            leeway=0,
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenInvalido("expirado") from exc
    except jwt.PyJWTError as exc:
        raise TokenInvalido("invalido") from exc
    # Tipos y rangos estrictos (auditoría A4 de 2B-1): un token firmado pero anómalo es inválido, no un error 500.
    sub, rol, ver, jti, iat, exp, emi = (carga.get(k) for k in ("sub", "rol", "ver", "jti", "iat", "exp", "emi"))
    if not (isinstance(sub, str) and sub.isascii() and sub.isdigit() and 0 < int(sub) <= MAXIMO_BIGINT):
        raise TokenInvalido("invalido")
    if not isinstance(ver, int) or isinstance(ver, bool) or not 0 <= ver <= 2**31 - 1:
        raise TokenInvalido("invalido")
    if not isinstance(rol, str) or not isinstance(jti, str) or not jti:
        raise TokenInvalido("invalido")
    if not all(isinstance(t, int) and not isinstance(t, bool) for t in (iat, exp, emi)) or not 0 <= iat < exp:
        raise TokenInvalido("invalido")
    if not iat * 1_000_000 <= emi < (iat + 1) * 1_000_000:  # «emi» debe caer dentro del segundo de «iat»
        raise TokenInvalido("invalido")
    try:
        emitido = datetime.fromtimestamp(emi // 1_000_000, timezone.utc).replace(microsecond=emi % 1_000_000)
        expira = datetime.fromtimestamp(exp, timezone.utc)
    except (OverflowError, OSError, ValueError) as exc:
        raise TokenInvalido("invalido") from exc
    return Reclamos(id_usuario=int(sub), rol=rol, version=ver, jti=jti, emitido=emitido, expira=expira)
