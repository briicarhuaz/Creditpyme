"""Formato uniforme de errores de la API.

Toda respuesta de error tiene la forma::

    {"error": {"codigo": "CREDENCIALES_INVALIDAS", "mensaje": "...", "detalles": [...]}}

``codigo`` es estable (para el frontend); ``mensaje`` es legible por personas.
Los errores internos nunca exponen trazas, SQL ni datos de la base.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.finanzas.errores import DatoFinancieroInvalido, ErrorFinanciero, OperacionRechazada

registro = logging.getLogger("creditpyme.api")


class ErrorApi(Exception):
    """Error de la API con código estable y estado HTTP."""

    def __init__(self, estado: int, codigo: str, mensaje: str, detalles: list | None = None,
                 cabeceras: dict[str, str] | None = None):
        super().__init__(mensaje)
        self.estado = estado
        self.codigo = codigo
        self.mensaje = mensaje
        self.detalles = detalles or []
        self.cabeceras = cabeceras


def no_autenticado(codigo: str = "NO_AUTENTICADO", mensaje: str = "Se requiere iniciar sesión.") -> ErrorApi:
    return ErrorApi(401, codigo, mensaje, cabeceras={"WWW-Authenticate": "Bearer"})


def permiso_denegado() -> ErrorApi:
    return ErrorApi(403, "PERMISO_DENEGADO", "Su perfil no tiene acceso a esta función.")


def no_encontrado(recurso: str = "recurso") -> ErrorApi:
    # Se usa también cuando el recurso existe pero pertenece a otro negocio o cliente,
    # para no revelar su existencia.
    return ErrorApi(404, "NO_ENCONTRADO", f"No se encontró el {recurso}.")


def _respuesta(estado: int, codigo: str, mensaje: str, detalles: list | None = None,
               cabeceras: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=estado,
        content={"error": {"codigo": codigo, "mensaje": mensaje, "detalles": detalles or []}},
        headers=cabeceras,
    )


_CODIGOS_HTTP = {404: ("NO_ENCONTRADO", "La ruta solicitada no existe."),
                 405: ("METODO_NO_PERMITIDO", "Método HTTP no permitido en esta ruta.")}


def registrar_manejadores(app: FastAPI) -> None:
    @app.exception_handler(ErrorApi)
    async def _error_api(_: Request, exc: ErrorApi):
        return _respuesta(exc.estado, exc.codigo, exc.mensaje, exc.detalles, exc.cabeceras)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        codigo, mensaje = _CODIGOS_HTTP.get(exc.status_code, ("ERROR_HTTP", str(exc.detail)))
        return _respuesta(exc.status_code, codigo, mensaje, cabeceras=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, exc: RequestValidationError):
        detalles = [
            {"campo": ".".join(str(p) for p in e.get("loc", ()) if p != "body"), "mensaje": e.get("msg", "")}
            for e in exc.errors()
        ]
        return _respuesta(422, "DATOS_INVALIDOS", "Los datos enviados no son válidos.", detalles)

    @app.exception_handler(DatoFinancieroInvalido)
    async def _dato_financiero(_: Request, exc: DatoFinancieroInvalido):
        return _respuesta(422, "DATO_FINANCIERO_INVALIDO", str(exc))

    @app.exception_handler(OperacionRechazada)
    async def _operacion_rechazada(_: Request, exc: OperacionRechazada):
        return _respuesta(409, "OPERACION_RECHAZADA", str(exc))

    @app.exception_handler(ErrorFinanciero)
    async def _financiero(_: Request, exc: ErrorFinanciero):
        return _respuesta(422, "ERROR_FINANCIERO", str(exc))

    @app.exception_handler(IntegrityError)
    async def _integridad(_: Request, exc: IntegrityError):
        registro.warning("Violación de integridad: %s", exc.orig.__class__.__name__)
        return _respuesta(409, "CONFLICTO_DE_DATOS", "La operación entra en conflicto con datos existentes.")

    @app.exception_handler(OperationalError)
    async def _base_no_disponible(_: Request, exc: OperationalError):
        registro.error("Base de datos no disponible: %s", exc.orig.__class__.__name__ if exc.orig else exc)
        return _respuesta(503, "SERVICIO_NO_DISPONIBLE", "La base de datos no está disponible.")

    @app.exception_handler(Exception)
    async def _interno(_: Request, exc: Exception):
        registro.exception("Error no controlado")
        # Este manejador corre fuera del middleware de cabeceras: se añaden aquí (auditoría A5).
        return _respuesta(500, "ERROR_INTERNO", "Ocurrió un error interno.",
                          cabeceras={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
