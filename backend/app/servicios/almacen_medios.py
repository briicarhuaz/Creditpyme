"""Almacenamiento de las imágenes del catálogo: disco local, PostgreSQL o Cloudinary.

El contrato público no cambia: la URL sigue siendo ``/medios/productos/<32 hex>.<ext>``
y el servidor comprueba en cada petición que la imagen pertenece a un producto de un
negocio ACTIVO (auditoría A4). Solo cambia dónde se guardan los bytes:

- ``AlmacenLocal``: carpeta ``<dir_medios>/productos`` (desarrollo y pruebas).
- ``AlmacenBaseDatos``: tabla ``medio_imagen`` (migración 0006). Es el almacén de producción
  cuando no se define ``CLOUDINARY_URL``: en un alojamiento con disco efímero (Render Free)
  las imágenes persisten en el mismo PostgreSQL gestionado, sin una tercera cuenta. Las
  imágenes ya se normalizan y se limitan a 2 MiB, adecuado para el catálogo de un negocio pequeño.
- ``AlmacenCloudinary``: activado con ``CLOUDINARY_URL`` (``cloudinary://clave:secreto@nube``).
  Subida y borrado firmados con la API REST (SHA-1 de los parámetros + secreto); el servidor
  descarga la imagen para servirla, de modo que el navegador nunca recibe credenciales ni la
  URL de Cloudinary. Sin dependencias nuevas.
"""

import hashlib
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Protocol

from sqlalchemy import delete, insert, select
from sqlalchemy.exc import SQLAlchemyError

from app.db.modelos import MedioImagen

registro = logging.getLogger("creditpyme.medios")


class ErrorAlmacen(Exception):
    """El almacenamiento externo no respondió o rechazó la operación."""


class Almacen(Protocol):
    def escribir(self, nombre: str, contenido: bytes) -> None: ...
    def leer(self, nombre: str) -> bytes | None: ...
    def borrar(self, nombre: str) -> None: ...


class AlmacenLocal:
    def __init__(self, directorio: Path):
        self.carpeta = Path(directorio) / "productos"

    def escribir(self, nombre: str, contenido: bytes) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        (self.carpeta / nombre).write_bytes(contenido)

    def leer(self, nombre: str) -> bytes | None:
        ruta = self.carpeta / nombre
        return ruta.read_bytes() if ruta.is_file() else None

    def borrar(self, nombre: str) -> None:
        (self.carpeta / nombre).unlink(missing_ok=True)


class AlmacenBaseDatos:
    """Bytes en la tabla ``medio_imagen``, con una conexión propia por operación.

    Igual que el disco local, la escritura ocurre fuera de la transacción de la petición:
    ``catalogo.guardar_imagen`` registra el borrado ante un ROLLBACK y el de la imagen
    anterior tras el COMMIT, de modo que nunca queda un producto apuntando a bytes ausentes.
    """

    def __init__(self, motor):
        self.motor = motor

    def __repr__(self) -> str:
        return "AlmacenBaseDatos()"

    def escribir(self, nombre: str, contenido: bytes) -> None:
        try:
            with self.motor.begin() as conexion:
                conexion.execute(insert(MedioImagen).values(nombre=nombre, contenido=contenido,
                                                            bytes=len(contenido)))
        except SQLAlchemyError as exc:
            raise ErrorAlmacen("PostgreSQL no guardó la imagen") from exc

    def leer(self, nombre: str) -> bytes | None:
        try:
            with self.motor.connect() as conexion:
                return conexion.scalar(select(MedioImagen.contenido).where(MedioImagen.nombre == nombre))
        except SQLAlchemyError as exc:
            raise ErrorAlmacen("PostgreSQL no disponible al leer la imagen") from exc

    def borrar(self, nombre: str) -> None:
        try:
            with self.motor.begin() as conexion:
                conexion.execute(delete(MedioImagen).where(MedioImagen.nombre == nombre))
        except SQLAlchemyError:
            registro.warning("No se pudo borrar en PostgreSQL la imagen %s", nombre)


def firmar(parametros: dict, secreto: str) -> str:
    """Firma de la API de Cloudinary: parámetros ordenados ``k=v&…`` + secreto, SHA-1 hex."""
    texto = "&".join(f"{k}={parametros[k]}" for k in sorted(parametros) if parametros[k] not in (None, ""))
    return hashlib.sha1((texto + secreto).encode("utf-8")).hexdigest()


class AlmacenCloudinary:
    API = "https://api.cloudinary.com/v1_1"
    ENTREGA = "https://res.cloudinary.com"

    def __init__(self, url: str, carpeta: str = "creditpyme/productos", timeout: float = 15.0):
        partes = urllib.parse.urlsplit(url)
        if partes.scheme != "cloudinary" or not (partes.username and partes.password and partes.hostname):
            raise ValueError("CLOUDINARY_URL debe tener el formato cloudinary://<clave>:<secreto>@<nube>")
        self.clave = urllib.parse.unquote(partes.username)
        self._secreto = urllib.parse.unquote(partes.password)
        self.nube = partes.hostname
        self.carpeta = carpeta.strip("/")
        self.timeout = timeout

    def __repr__(self) -> str:  # nunca mostrar el secreto
        return f"AlmacenCloudinary(nube={self.nube!r}, carpeta={self.carpeta!r})"

    def _public_id(self, nombre: str) -> str:
        return f"{self.carpeta}/{nombre.rsplit('.', 1)[0]}"

    def _post(self, accion: str, parametros: dict, archivo: bytes | None = None) -> dict:
        parametros = {**parametros, "timestamp": str(int(time.time()))}
        firmado = {**parametros, "api_key": self.clave, "signature": firmar(parametros, self._secreto)}
        limite = "----creditpyme" + uuid.uuid4().hex
        cuerpo = bytearray()
        for k, v in firmado.items():
            cuerpo += f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        if archivo is not None:
            cuerpo += (f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="imagen"\r\n'
                       f"Content-Type: application/octet-stream\r\n\r\n").encode() + archivo + b"\r\n"
        cuerpo += f"--{limite}--\r\n".encode()
        peticion = urllib.request.Request(f"{self.API}/{self.nube}/image/{accion}", data=bytes(cuerpo), method="POST",
                                          headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
        try:
            with urllib.request.urlopen(peticion, timeout=self.timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as exc:
            # El cuerpo de error de Cloudinary no contiene el secreto; se registra solo el estado.
            raise ErrorAlmacen(f"Cloudinary respondió {exc.code} en {accion}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorAlmacen(f"Cloudinary no disponible en {accion}") from exc

    def escribir(self, nombre: str, contenido: bytes) -> None:
        r = self._post("upload", {"public_id": self._public_id(nombre), "overwrite": "false"}, contenido)
        if r.get("public_id") != self._public_id(nombre):
            raise ErrorAlmacen("Cloudinary no confirmó la imagen subida")

    def leer(self, nombre: str) -> bytes | None:
        url = f"{self.ENTREGA}/{self.nube}/image/upload/{self._public_id(nombre)}.{nombre.rsplit('.', 1)[1]}"
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise ErrorAlmacen(f"Cloudinary respondió {exc.code} al leer") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ErrorAlmacen("Cloudinary no disponible al leer") from exc

    def borrar(self, nombre: str) -> None:
        try:
            self._post("destroy", {"public_id": self._public_id(nombre), "invalidate": "true"})
        except ErrorAlmacen:
            # Borrar es limpieza posterior al commit: un fallo deja un archivo huérfano, no un error al usuario.
            registro.warning("No se pudo borrar en Cloudinary la imagen %s", nombre)


def crear_almacen(directorio: Path, cloudinary_url: str | None, medios: str = "disco", motor=None) -> Almacen:
    """Cloudinary si hay URL; si no, PostgreSQL (``medios="bd"``) o el disco local."""
    if cloudinary_url:
        return AlmacenCloudinary(cloudinary_url)
    if medios == "bd":
        return AlmacenBaseDatos(motor)
    return AlmacenLocal(directorio)
