"""Configuración del backend leída de variables de entorno.

Las credenciales nunca se escriben en el código ni se versionan: se toman del
entorno o del archivo ``.env`` de la raíz del repositorio (ignorado por Git;
plantilla en ``.env.example``). Las variables ya definidas en el entorno tienen
prioridad sobre el archivo.
"""

import os
from pathlib import Path
from urllib.parse import quote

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
        return directa
    usuario = quote(_requerida("POSTGRES_USER"), safe="")
    clave = quote(_requerida("POSTGRES_PASSWORD"), safe="")
    host = os.environ.get("POSTGRES_HOST", "127.0.0.1")
    puerto = os.environ.get("POSTGRES_PORT", "5433")
    base = os.environ.get("POSTGRES_TEST_DB", "creditpyme_pruebas") if pruebas else _requerida("POSTGRES_DB")
    return f"postgresql+psycopg://{usuario}:{clave}@{host}:{puerto}/{base}"
