"""Comprobación de salud: la API responde y llega a PostgreSQL."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.esquemas import SalidaSalud

router = APIRouter(tags=["salud"])


@router.get("/salud", response_model=SalidaSalud, summary="Estado de la API y de la base de datos")
def salud(request: Request):
    """Ejecuta una consulta real en PostgreSQL y devuelve la versión del esquema (Alembic)."""
    try:
        with request.app.state.fabrica_sesiones() as sesion:
            sesion.execute(text("SELECT 1"))
            version = sesion.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={"error": {"codigo": "SERVICIO_NO_DISPONIBLE",
                               "mensaje": "La base de datos no está disponible.", "detalles": []}},
        )
    return SalidaSalud(estado="ok", base_datos="ok", version_esquema=version)
