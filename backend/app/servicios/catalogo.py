"""Catálogo de productos y servicios del negocio (Fase 2B-2, apartado E).

- Todo producto pertenece al negocio del contexto; el código es único por negocio.
- Baja lógica (estado INACTIVO): el producto se conserva para las ventas
  históricas y deja de estar disponible para ventas nuevas.
- Imágenes (auditoría A5 y A6 de 2B-2): se valida el CONTENIDO, no el nombre ni la
  cabecera: la imagen se decodifica por completo con Pillow (PNG, JPEG o WebP), con
  límites de tamaño (2 MiB), dimensiones (4096 px por lado) y píxeles, y se
  RECODIFICA: se guarda una imagen nueva sin metadatos ni bytes añadidos. SVG no se
  admite (puede contener scripts).
- Se guardan con nombre aleatorio fuera del repositorio (``CREDITPYME_DIR_MEDIOS``)
  y se sirven en ``/medios/productos/<archivo>`` solo mientras el negocio esté activo.
- El producto se bloquea durante el reemplazo (dos reemplazos simultáneos no dejan
  huérfanos); la limpieza del archivo nuevo se registra ANTES de escribirlo (si la
  transacción falla, se borra) y el anterior solo se borra si la transacción se
  confirma. ``reconciliar_medios`` elimina los archivos que ningún producto usa
  (por ejemplo, tras una caída del proceso): ``python -m app.cli limpiar-medios``.
"""

import io
import re
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.errores import ErrorApi, no_encontrado
from app.db.modelos import Negocio, Producto

from .almacen_medios import AlmacenLocal, ErrorAlmacen
from .auditoria import al_confirmar, al_revertir, aplicar_cambios, denegar_con_auditoria, registrar

CAMPOS = ("codigo", "tipo", "descripcion", "detalle", "proveedor", "marca", "unidad_medida",
          "precio_contado", "precio_credito", "modalidad_venta")
TAMANO_MAXIMO_IMAGEN = 2 * 1024 * 1024
PREFIJO_URL = "/medios/productos/"
PATRON_ARCHIVO = re.compile(r"^[0-9a-f]{32}\.(png|jpg|webp)$")
TIPOS_IMAGEN = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
FORMATOS_PIL = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
LADO_MAXIMO = 4096
PIXELES_MAXIMOS = 4096 * 4096
Image.MAX_IMAGE_PIXELS = PIXELES_MAXIMOS  # «bombas de descompresión»: Pillow las rechaza antes de decodificar


def normalizar_imagen(contenido: bytes) -> tuple[bytes, str]:
    """Decodifica la imagen completa, valida formato y dimensiones y la recodifica.

    Devuelve (bytes nuevos, tipo MIME). Lanza ErrorApi si no es una imagen válida.
    """
    try:
        with Image.open(io.BytesIO(contenido)) as previa:
            formato = previa.format
            ancho, alto = previa.size
            if formato not in FORMATOS_PIL:
                raise ErrorApi(415, "FORMATO_NO_ADMITIDO", "Formato no admitido: use PNG, JPEG o WebP.")
            if ancho > LADO_MAXIMO or alto > LADO_MAXIMO or ancho * alto > PIXELES_MAXIMOS:
                raise ErrorApi(422, "IMAGEN_DEMASIADO_GRANDE_EN_PIXELES",
                               f"La imagen no puede superar {LADO_MAXIMO} píxeles por lado.")
            previa.verify()  # estructura y sumas de control
        with Image.open(io.BytesIO(contenido)) as imagen:
            imagen.load()  # decodificación completa (detecta archivos truncados)
            if formato == "JPEG":
                imagen = imagen.convert("RGB")
            elif imagen.mode not in ("RGB", "RGBA", "L", "LA", "P"):
                imagen = imagen.convert("RGBA")
            salida = io.BytesIO()
            imagen.save(salida, format=formato, **({"quality": 90} if formato in ("JPEG", "WEBP") else {}))
    except ErrorApi:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ErrorApi(415, "IMAGEN_INVALIDA", "El archivo no es una imagen PNG, JPEG o WebP válida.") from exc
    return salida.getvalue(), FORMATOS_PIL[formato]


def detectar_tipo(contenido: bytes) -> str | None:
    """Tipo MIME según la firma del archivo (no confía en el nombre ni en la cabecera)."""
    if contenido.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if contenido[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(contenido) >= 12 and contenido[:4] == b"RIFF" and contenido[8:12] == b"WEBP":
        return "image/webp"
    return None


def obtener_propio(sesion: Session, request: Request, ctx: Contexto, id_producto: int) -> Producto:
    producto = sesion.scalars(select(Producto).where(Producto.id_producto == id_producto,
                                                     Producto.id_negocio == ctx.negocio.id_negocio)).one_or_none()
    if producto is not None:
        return producto
    if sesion.get(Producto, id_producto) is not None:
        denegar_con_auditoria(sesion, request, ctx, "RECURSO_DE_OTRO_NEGOCIO",
                              {"entidad": "producto", "id_registro": id_producto}, no_encontrado("producto"))
    raise no_encontrado("producto")


def listar(sesion: Session, ctx: Contexto, estado: str | None, tipo: str | None, modalidad: str | None) -> list[Producto]:
    consulta = select(Producto).where(Producto.id_negocio == ctx.negocio.id_negocio).order_by(Producto.codigo)
    if estado:
        consulta = consulta.where(Producto.estado == estado)
    if tipo:
        consulta = consulta.where(Producto.tipo == tipo)
    if modalidad:
        consulta = consulta.where(Producto.modalidad_venta == modalidad)
    return list(sesion.scalars(consulta))


def _codigo_libre(sesion: Session, ctx: Contexto, codigo: str, excepto: int | None = None) -> None:
    existente = sesion.scalars(select(Producto.id_producto).where(
        Producto.id_negocio == ctx.negocio.id_negocio, Producto.codigo == codigo)).first()
    if existente is not None and existente != excepto:
        raise ErrorApi(409, "CODIGO_DUPLICADO", "Ya existe un producto con ese código en el negocio.")


def crear(sesion: Session, request: Request, ctx: Contexto, datos: dict) -> Producto:
    _codigo_libre(sesion, ctx, datos["codigo"])
    producto = Producto(id_negocio=ctx.negocio.id_negocio, **{k: datos[k] for k in CAMPOS if datos.get(k) is not None})
    sesion.add(producto)
    sesion.flush()
    registrar(sesion, request, ctx.usuario.id_usuario, "ALTA", "producto", producto.id_producto,
              ctx.negocio.id_negocio, {k: datos.get(k) for k in CAMPOS})
    return producto


def modificar(sesion: Session, request: Request, ctx: Contexto, producto: Producto, datos: dict) -> Producto:
    datos = {k: v for k, v in datos.items() if k in CAMPOS}
    if datos.get("codigo"):
        _codigo_libre(sesion, ctx, datos["codigo"], excepto=producto.id_producto)
    cambios = aplicar_cambios(producto, datos)
    if cambios:
        registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "producto", producto.id_producto,
                  ctx.negocio.id_negocio, cambios)
    return producto


def cambiar_estado(sesion: Session, request: Request, ctx: Contexto, producto: Producto, activo: bool) -> Producto:
    nuevo = "ACTIVO" if activo else "INACTIVO"
    if producto.estado == nuevo:
        raise ErrorApi(409, "ESTADO_SIN_CAMBIO", f"El producto ya está {nuevo.lower()}.")
    anterior, producto.estado = producto.estado, nuevo
    registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION" if activo else "BAJA", "producto",
              producto.id_producto, ctx.negocio.id_negocio, {"estado": {"antes": anterior, "despues": nuevo}})
    return producto


# ---------------- Imágenes ----------------

def ruta_archivo(directorio: Path, archivo: str) -> Path | None:
    """Ruta segura de un archivo servible (solo nombres generados por el sistema)."""
    if not PATRON_ARCHIVO.match(archivo):
        return None
    return directorio / "productos" / archivo


def _archivo_de_url(directorio: Path, url: str | None) -> Path | None:
    if not url or not url.startswith(PREFIJO_URL):
        return None
    return ruta_archivo(directorio, url[len(PREFIJO_URL):])


def _almacen(destino):
    """Acepta el directorio de medios (comportamiento original) o un almacén (Cloudinary)."""
    return AlmacenLocal(destino) if isinstance(destino, (str, Path)) else destino


def _nombre_de_url(url: str | None) -> str | None:
    if not url or not url.startswith(PREFIJO_URL):
        return None
    nombre = url[len(PREFIJO_URL):]
    return nombre if PATRON_ARCHIVO.match(nombre) else None


def _borrar(almacen, nombre: str | None):
    def tarea():
        if nombre is not None:
            almacen.borrar(nombre)
    return tarea


def guardar_imagen(sesion: Session, request: Request, ctx: Contexto, producto: Producto, contenido: bytes,
                   tipo_declarado: str | None, directorio) -> Producto:
    if not contenido:
        raise ErrorApi(422, "IMAGEN_VACIA", "No se recibió ninguna imagen.")
    if len(contenido) > TAMANO_MAXIMO_IMAGEN:
        raise ErrorApi(413, "IMAGEN_DEMASIADO_GRANDE", "La imagen supera el máximo de 2 MiB.")
    tipo = detectar_tipo(contenido)
    if tipo is None:
        raise ErrorApi(415, "FORMATO_NO_ADMITIDO", "Formato no admitido: use PNG, JPEG o WebP.")
    declarado = (tipo_declarado or "").split(";")[0].strip().lower()
    if declarado and declarado != tipo:
        raise ErrorApi(415, "FORMATO_NO_COINCIDE", f"El contenido es {tipo}, pero se declaró {declarado}.")
    contenido, tipo = normalizar_imagen(contenido)
    sesion.refresh(producto, with_for_update=True)  # serializa reemplazos simultáneos del mismo producto
    almacen = _almacen(directorio)
    nombre = f"{uuid.uuid4().hex}.{TIPOS_IMAGEN[tipo]}"
    al_revertir(sesion, _borrar(almacen, nombre))  # registrado ANTES de escribir: cubre también escrituras fallidas
    try:
        almacen.escribir(nombre, contenido)
    except ErrorAlmacen as exc:
        raise ErrorApi(503, "ALMACEN_NO_DISPONIBLE",
                       "No se pudo guardar la imagen en este momento. Intenta de nuevo.") from exc
    anterior_url = producto.imagen_url
    producto.imagen_url = PREFIJO_URL + nombre
    al_confirmar(sesion, _borrar(almacen, _nombre_de_url(anterior_url)))
    registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "producto", producto.id_producto,
              ctx.negocio.id_negocio, {"imagen_url": {"antes": anterior_url, "despues": producto.imagen_url},
                                       "tipo": tipo, "bytes": len(contenido)})
    return producto


def quitar_imagen(sesion: Session, request: Request, ctx: Contexto, producto: Producto, directorio) -> Producto:
    sesion.refresh(producto, with_for_update=True)
    if not producto.imagen_url:
        raise ErrorApi(409, "SIN_IMAGEN", "El producto no tiene imagen.")
    anterior_url, producto.imagen_url = producto.imagen_url, None
    al_confirmar(sesion, _borrar(_almacen(directorio), _nombre_de_url(anterior_url)))
    registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "producto", producto.id_producto,
              ctx.negocio.id_negocio, {"imagen_url": {"antes": anterior_url, "despues": None}})
    return producto


def imagen_publicable(sesion: Session, archivo: str) -> bool:
    """La imagen se sirve solo si pertenece a un producto de un negocio ACTIVO (auditoría A4)."""
    return sesion.scalar(select(Producto.id_producto).join(Negocio, Negocio.id_negocio == Producto.id_negocio)
                         .where(Producto.imagen_url == PREFIJO_URL + archivo, Negocio.estado == "ACTIVO")
                         .limit(1)) is not None


ANTIGUEDAD_MINIMA_HUERFANO = 3600  # segundos


def reconciliar_medios(sesion: Session, directorio: Path, eliminar: bool = True,
                       antiguedad_minima: float = ANTIGUEDAD_MINIMA_HUERFANO) -> list[str]:
    """Archivos de productos que ningún producto referencia (huérfanos); los elimina si ``eliminar``.

    Solo se consideran los archivos con más de ``antiguedad_minima`` segundos: uno más reciente
    puede pertenecer a una subida cuya transacción aún no se confirmó (todavía no lo referencia ningún
    producto) y borrarlo dejaría al producto sin imagen tras el commit (verificación de 2B-2).
    """
    import time
    carpeta = directorio / "productos"
    if not carpeta.is_dir():
        return []
    usados = {url[len(PREFIJO_URL):] for url in sesion.scalars(
        select(Producto.imagen_url).where(Producto.imagen_url.is_not(None)))}
    limite = time.time() - antiguedad_minima
    huerfanos = sorted(f.name for f in carpeta.iterdir()
                       if f.is_file() and f.name not in usados and f.stat().st_mtime < limite)
    if eliminar:
        for nombre in huerfanos:
            (carpeta / nombre).unlink(missing_ok=True)
    return huerfanos
