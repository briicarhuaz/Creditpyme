"""Aplicación FastAPI de CreditPyme.

Ejecución en desarrollo (desde backend/, con PostgreSQL en marcha y el .env):

    .venv/Scripts/python -m uvicorn app.main:crear_app --factory --host 127.0.0.1 --port 8000

Documentación OpenAPI en desarrollo: http://127.0.0.1:8000/docs
"""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from app.api.errores import registrar_manejadores
from app.api.rutas import autenticacion, cliente, medios, negocio, plataforma, salud
from app.config import Configuracion
from app.db.sesion import crear_fabrica_sesiones, crear_motor
from app.seguridad.limitador import LimitadorIntentos
from app.servicios.almacen_medios import crear_almacen
from app.servicios.arranque import crear_admin_inicial
from app.servicios.cortes_programados import programar_cortes
from app.servicios.reloj import Reloj, RelojSistema

VERSION = "0.3.0"


def crear_app(config: Configuracion | None = None, reloj: Reloj | None = None) -> FastAPI:
    config = config or Configuracion.desde_entorno()
    motor = crear_motor(url=config.url_base_datos)

    @asynccontextmanager
    async def ciclo_de_vida(aplicacion: FastAPI):
        if config.admin_email:
            await asyncio.to_thread(crear_admin_inicial, aplicacion.state.fabrica_sesiones,
                                    config.admin_email, config.admin_clave_inicial)
        tarea = None
        if config.cortes_intervalo_segundos:
            tarea = asyncio.create_task(programar_cortes(aplicacion, config.cortes_intervalo_segundos))
        try:
            yield
        finally:
            if tarea is not None:
                tarea.cancel()
                with suppress(asyncio.CancelledError):
                    await tarea
            motor.dispose()

    documentacion = config.documentacion_visible
    app = FastAPI(
        title="CreditPyme API",
        version=VERSION,
        description="API de CreditPyme (Hito 2). Autenticación por token Bearer.",
        docs_url="/docs" if documentacion else None,
        redoc_url="/redoc" if documentacion else None,
        openapi_url="/openapi.json" if documentacion else None,
        lifespan=ciclo_de_vida,
    )
    app.state.config = config
    app.state.reloj = reloj or RelojSistema()
    app.state.motor = motor
    app.state.fabrica_sesiones = crear_fabrica_sesiones(motor)
    app.state.almacen = crear_almacen(config.dir_medios, config.cloudinary_url, config.medios, motor)
    app.state.limitador = LimitadorIntentos(
        max_fallos=config.login_max_fallos, max_fallos_ip=config.login_max_fallos_ip,
        ventana_segundos=config.login_ventana_segundos,
    )

    if config.cors_origenes:
        # Preparado para el frontend: token en la cabecera Authorization, sin cookies.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(config.cors_origenes),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
            expose_headers=["Retry-After"],
        )

    @app.middleware("http")
    async def cabeceras_de_seguridad(request: Request, siguiente):
        respuesta = await siguiente(request)
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("Cache-Control", "no-store")
        return respuesta

    registrar_manejadores(app)
    app.include_router(salud.router)
    app.include_router(autenticacion.router)
    app.include_router(plataforma.router)
    app.include_router(negocio.router)
    app.include_router(cliente.router)
    app.include_router(medios.router)
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    if (frontend / "index.html").is_file():
        app.mount("/app", StaticFiles(directory=frontend, html=True), name="frontend")

        @app.get("/", include_in_schema=False)
        def raiz():
            # La dirección pública del despliegue abre la aplicación, no un 404 de la API.
            return RedirectResponse("/app/", status_code=307)
    return app
