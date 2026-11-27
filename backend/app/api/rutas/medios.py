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

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencias import SESION, obtener_config
from app.api.errores import no_encontrado
from app.config import Configuracion
from app.servicios.catalogo import imagen_publicable, ruta_archivo

router = APIRouter(tags=["medios"])
TIPOS = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


@router.get("/medios/productos/{archivo}", summary="Imagen de un producto", response_class=FileResponse)
def imagen_producto(archivo: str, config: Configuracion = Depends(obtener_config), sesion: Session = SESION):
    ruta = ruta_archivo(config.dir_medios, archivo)
    if ruta is None or not ruta.is_file() or not imagen_publicable(sesion, archivo):
        raise no_encontrado("archivo")
    return FileResponse(ruta, media_type=TIPOS[ruta.suffix[1:]],
                        headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"})
