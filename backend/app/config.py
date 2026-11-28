"""Configuración del backend leída de variables de entorno.

Las credenciales nunca se escriben en el código ni se versionan: se toman del
entorno o del archivo ``.env`` de la raíz del repositorio (ignorado por Git;
plantilla en ``.env.example``). Las variables ya definidas en el entorno tienen
prioridad sobre el archivo.
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlsplit

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[2]
ARCHIVO_ENV = RAIZ_REPOSITORIO / ".env"


def _cargar_env(ruta: Path = ARCHIVO_ENV) -> None:
    """Carga pares CLAVE=valor de ``ruta`` sin sobrescribir el entorno existente."""
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        valor = valor.strip().strip('"').strip("'")
        os.environ.setdefault(clave.strip(), valor)


def _requerida(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(
            f"Falta la variable de entorno {nombre}. Copie .env.example a .env y complételo."
        )
    return valor


def url_base_datos(pruebas: bool = False) -> str:
    """URL de conexión de SQLAlchemy (controlador psycopg 3).

    ``DATABASE_URL`` (o ``TEST_DATABASE_URL`` para pruebas) tiene prioridad; si
    no existe, la URL se arma con las variables POSTGRES_*.
    """
    _cargar_env()
    directa = os.environ.get("TEST_DATABASE_URL" if pruebas else "DATABASE_URL")
    if directa:
        return normalizar_url(directa)
    usuario = quote(_requerida("POSTGRES_USER"), safe="")
    clave = quote(_requerida("POSTGRES_PASSWORD"), safe="")
    host = os.environ.get("POSTGRES_HOST", "127.0.0.1")
    puerto = os.environ.get("POSTGRES_PORT", "5433")
    base = os.environ.get("POSTGRES_TEST_DB", "creditpyme_pruebas") if pruebas else _requerida("POSTGRES_DB")
    return f"postgresql+psycopg://{usuario}:{clave}@{host}:{puerto}/{base}"


def normalizar_url(url: str) -> str:
    """Los proveedores (Neon, Render) entregan ``postgres://`` o ``postgresql://``: se usa psycopg 3."""
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url[len(prefijo):]
    return url


ENTORNOS = ("desarrollo", "pruebas", "produccion")
PERFILES_REVISION = ("negocio", "cliente", "plataforma")   # orden del prototipo aprobado
MEDIOS = ("disco", "bd")
LONGITUD_MINIMA_SECRETO = 32


# Textos de ejemplo conocidos que nunca deben aceptarse como secreto (auditoría A2 de 2B-1).
MARCADORES_PROHIBIDOS = ("reemplace", "cambie", "secreto", "secret", "changeme", "ejemplo", "example")
VARIEDAD_MINIMA_SECRETO = 16


def validar_secreto(secreto: str) -> None:
    """Exige un secreto largo, variado y que no sea un texto de ejemplo.

    No mide la aleatoriedad real (imposible a partir del texto); impide los errores
    habituales: dejar el valor de la plantilla, usar una palabra o repetir caracteres.
    Genérelo con ``secrets.token_urlsafe(48)``.
    """
    if not isinstance(secreto, str) or len(secreto) < LONGITUD_MINIMA_SECRETO:
        raise RuntimeError(f"CREDITPYME_JWT_SECRETO debe tener al menos {LONGITUD_MINIMA_SECRETO} caracteres")
    if any(m in secreto.lower() for m in MARCADORES_PROHIBIDOS):
        raise RuntimeError("CREDITPYME_JWT_SECRETO parece un texto de ejemplo; genere un secreto aleatorio")
    if len(set(secreto)) < VARIEDAD_MINIMA_SECRETO:
        raise RuntimeError("CREDITPYME_JWT_SECRETO tiene muy poca variedad de caracteres; genere uno aleatorio")


def validar_origen_cors(origen: str) -> None:
    """Solo orígenes HTTP(S) concretos, sin rutas, comodines ni credenciales."""
    try:
        partes = urlsplit(origen)
        valido = (partes.scheme in {"http", "https"} and partes.hostname
                  and "*" not in origen and partes.username is None and partes.password is None
                  and not partes.path and not partes.query and not partes.fragment
                  and (partes.port is None or 1 <= partes.port <= 65535)
                  and not any(c.isspace() for c in origen))
    except ValueError:
        valido = False
    if not valido:
        raise RuntimeError("CREDITPYME_CORS_ORIGENES solo admite orígenes http(s) explícitos, sin rutas ni comodines")


def leer_cuentas_revision(texto: str) -> tuple[tuple[str, str], ...]:
    """``negocio=correo,cliente=correo,plataforma=correo`` → pares (perfil, correo) en el orden del prototipo.

    Solo se publican correos (nunca contraseñas): el acceso sigue exigiendo la clave real.
    """
    pares: dict[str, str] = {}
    for parte in (p.strip() for p in texto.split(",") if p.strip()):
        perfil, _, correo = parte.partition("=")
        perfil, correo = perfil.strip().lower(), correo.strip().lower()
        if perfil not in PERFILES_REVISION or perfil in pares:
            raise RuntimeError("CREDITPYME_CUENTAS_REVISION admite una cuenta por perfil: negocio, cliente, plataforma")
        if len(correo) > 120 or not re.fullmatch(r"[^@\s,=]+@[^@\s,=]+\.[^@\s,=]+", correo):
            raise RuntimeError("CREDITPYME_CUENTAS_REVISION contiene un correo no válido")
        pares[perfil] = correo
    return tuple((p, pares[p]) for p in PERFILES_REVISION if p in pares)


@dataclass(frozen=True)
class Configuracion:
    """Ajustes de la API. Ningún secreto tiene valor por defecto."""

    url_base_datos: str
    jwt_secreto: str = field(repr=False)
    jwt_minutos: int = 30
    entorno: str = "desarrollo"
    cors_origenes: tuple[str, ...] = ()
    emisor: str = "creditpyme"
    audiencia: str = "creditpyme-api"
    login_max_fallos: int = 5           # por correo, dentro de la ventana
    login_max_fallos_ip: int = 20       # por IP de origen
    login_ventana_segundos: int = 900   # 15 minutos
    # Imágenes del catálogo: fuera del control de versiones (backend/medios/ está en .gitignore).
    dir_medios: Path = field(default_factory=lambda: RAIZ_REPOSITORIO / "backend" / "medios")
    # Generación periódica de cortes: 0 la desactiva; si no, entre 60 s y 1 día.
    cortes_intervalo_segundos: int = 0
    # Imágenes persistentes fuera del disco del servidor: Cloudinary (si hay URL) o PostgreSQL.
    cloudinary_url: str | None = field(default=None, repr=False)
    # "disco" (desarrollo y pruebas) o "bd" (tabla medio_imagen). Por omisión, "bd" en producción.
    medios: str | None = None
    # Primera cuenta de plataforma: se crea al iniciar SOLO si no existe ninguna, con
    # cambio de contraseña obligatorio. Después conviene retirar ambas variables.
    admin_email: str | None = None
    admin_clave_inicial: str | None = field(default=None, repr=False)
    # Accesos de revisión del inicio de sesión (prototipo aprobado): solo correos, opcional.
    cuentas_revision: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.entorno not in ENTORNOS:
            raise RuntimeError(f"CREDITPYME_ENTORNO debe ser uno de {ENTORNOS}")
        validar_secreto(self.jwt_secreto)
        for origen in self.cors_origenes:
            validar_origen_cors(origen)
        if self.cortes_intervalo_segundos != 0 and not 60 <= self.cortes_intervalo_segundos <= 86400:
            raise RuntimeError("CREDITPYME_CORTES_INTERVALO_SEGUNDOS debe ser 0 (desactivado) o estar entre 60 y 86400")
        if self.medios is None:
            object.__setattr__(self, "medios", "bd" if self.entorno == "produccion" else "disco")
        if self.medios not in MEDIOS:
            raise RuntimeError(f"CREDITPYME_MEDIOS debe ser uno de {MEDIOS}")
        if self.entorno == "produccion" and not self.cloudinary_url and self.medios == "disco":
            raise RuntimeError("En producción el disco del servidor no es persistente: use CREDITPYME_MEDIOS=bd "
                               "o defina CLOUDINARY_URL")
        if self.cloudinary_url:
            from app.servicios.almacen_medios import AlmacenCloudinary
            try:
                AlmacenCloudinary(self.cloudinary_url)
            except ValueError as exc:
                raise RuntimeError(str(exc)) from None
        if bool(self.admin_email) != bool(self.admin_clave_inicial):
            raise RuntimeError("Defina juntas CREDITPYME_ADMIN_EMAIL y CREDITPYME_ADMIN_CLAVE_INICIAL")
        if not 1 <= self.jwt_minutos <= 24 * 60:
            raise RuntimeError("CREDITPYME_JWT_MINUTOS debe estar entre 1 y 1440")

    @property
    def documentacion_visible(self) -> bool:
        """OpenAPI (/docs, /redoc, /openapi.json) solo fuera de producción."""
        return self.entorno != "produccion"

    @classmethod
    def desde_entorno(cls) -> "Configuracion":
        _cargar_env()
        origenes = tuple(o.strip() for o in os.environ.get("CREDITPYME_CORS_ORIGENES", "").split(",") if o.strip())
        return cls(
            url_base_datos=url_base_datos(),
            jwt_secreto=_requerida("CREDITPYME_JWT_SECRETO"),
            jwt_minutos=int(os.environ.get("CREDITPYME_JWT_MINUTOS", "30")),
            entorno=os.environ.get("CREDITPYME_ENTORNO", "desarrollo"),
            cors_origenes=origenes,
            dir_medios=Path(os.environ.get("CREDITPYME_DIR_MEDIOS") or RAIZ_REPOSITORIO / "backend" / "medios"),
            cortes_intervalo_segundos=int(os.environ.get("CREDITPYME_CORTES_INTERVALO_SEGUNDOS", "0")),
            cloudinary_url=os.environ.get("CLOUDINARY_URL") or None,
            medios=os.environ.get("CREDITPYME_MEDIOS") or None,
            admin_email=os.environ.get("CREDITPYME_ADMIN_EMAIL") or None,
            admin_clave_inicial=os.environ.get("CREDITPYME_ADMIN_CLAVE_INICIAL") or None,
            cuentas_revision=leer_cuentas_revision(os.environ.get("CREDITPYME_CUENTAS_REVISION", "")),
        )
