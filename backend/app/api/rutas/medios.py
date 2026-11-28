"""Entrega de las imágenes del catálogo.

Solo se sirven archivos con el nombre aleatorio que genera el sistema
(``<32 hex>.png|jpg|webp``): no hay recorrido de directorios ni nombres elegidos
por el usuario. El tipo se fija por la extensión validada al subirla, con
``nosniff``.

Decisión (auditoría A4 de 2B-2): son fotos de productos del catálogo, sin datos
personales, y se sirven sin autenticación para que el catálogo pueda mostrarlas
(también en el portal del cliente). Pero solo mientras pertenezcan a un producto
de un negocio ACTIVO: al dar de baja el negocio dejan de servirse. La caché es
corta (5 minutos) para que la retirada surta efecto pronto.
"""

from fastapi import APIRouter, Request, Response
from sqlalchemy.orm import Session

from app.api.dependencias import SESION
from app.api.errores import ErrorApi, no_encontrado
from app.servicios.almacen_medios import ErrorAlmacen
from app.servicios.catalogo import PATRON_ARCHIVO, imagen_publicable

router = APIRouter(tags=["medios"])
TIPOS = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


@router.get("/medios/productos/{archivo}", summary="Imagen de un producto", response_class=Response)
def imagen_producto(archivo: str, request: Request, sesion: Session = SESION):
    # Primero el nombre y la regla A4 (sin tocar el almacenamiento para nombres inválidos o retirados).
    if not PATRON_ARCHIVO.match(archivo) or not imagen_publicable(sesion, archivo):
        raise no_encontrado("archivo")
    try:
        contenido = request.app.state.almacen.leer(archivo)
    except ErrorAlmacen as exc:
        raise ErrorApi(503, "ALMACEN_NO_DISPONIBLE", "La imagen no está disponible en este momento.") from exc
    if contenido is None:
        raise no_encontrado("archivo")
    return Response(contenido, media_type=TIPOS[archivo.rsplit(".", 1)[1]],
                    headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"})
