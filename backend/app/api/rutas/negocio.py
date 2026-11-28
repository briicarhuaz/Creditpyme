"""Administrador de negocio: clientes, portal, condiciones de crédito y catálogo (Fase 2B-2, C, D y E).

Aislamiento: ninguna ruta recibe el negocio; sale del contexto autenticado. Un
recurso de otro negocio responde 404 y se audita como ACCESO_DENEGADO.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.dependencias import SESION, obtener_config, obtener_reloj, solo_negocio
from app.api.errores import ErrorApi, no_encontrado
from app.api.esquemas import (
    ClienteResumen,
    EntradaClave,
    EntradaCliente,
    EntradaClienteCambios,
    EntradaCondicion,
    EntradaPago,
    EntradaPortal,
    EntradaProducto,
    EntradaProductoCambios,
    EntradaVenta,
    EstadoObligacion,
    NegocioResumen,
    SalidaCondicion,
    SalidaCortes,
    SalidaCreditoCliente,
    SalidaEstadoCuenta,
    SalidaEstadoCuentaResumen,
    SalidaHistorialPago,
    SalidaMovimiento,
    SalidaObligacion,
    SalidaObligaciones,
    SalidaPortal,
    SalidaProducto,
    SalidaResumenNegocio,
    SalidaRegistroPago,
    SalidaVenta,
    SalidaSimulacionVenta,
)
from app.config import Configuracion
from app.servicios import catalogo, clientes, condiciones, cortes, pagos, resumen, ventas
from app.servicios.reloj import Reloj
from app.tiempo import a_hora_local

router = APIRouter(prefix="/negocio", tags=["administrador de negocio"])
IdRegistro = Annotated[int, Path(gt=0, le=2**63 - 1)]
Estado = Literal["ACTIVO", "INACTIVO"]


# ---------------- Cortes y cuenta corriente ----------------

async def _sin_entrada_corte(request: Request) -> None:
    if request.query_params or await request.body():
        raise ErrorApi(422, "DATOS_INVALIDOS", "El corte no admite cuerpo ni parámetros; usa el reloj del servidor.")


@router.post("/cortes", response_model=SalidaCortes, summary="Generar los cortes del propio negocio")
def generar_cortes(request: Request, ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION,
                    reloj: Reloj = Depends(obtener_reloj), sin_entrada: None = Depends(_sin_entrada_corte)):
    return cortes.generar(sesion, reloj.ahora(), ctx.negocio.id_negocio, ctx.usuario.id_usuario, request)


@router.get("/clientes/{id_cliente}/estados-cuenta", response_model=list[SalidaEstadoCuentaResumen],
            summary="Historial de estados de cuenta del cliente propio")
def historial_estados_cuenta(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                             sesion: Session = SESION):
    return cortes.historial(sesion, clientes.obtener_propio(sesion, request, ctx, id_cliente))


@router.get("/estados-cuenta/{id_estado_cuenta}", response_model=SalidaEstadoCuenta,
            summary="Estado de cuenta del propio negocio con su detalle al corte")
def obtener_estado_cuenta(id_estado_cuenta: IdRegistro, request: Request,
                          ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    return cortes.obtener_propio(sesion, request, ctx, id_estado_cuenta)


@router.get("/clientes/{id_cliente}/movimientos", response_model=list[SalidaMovimiento],
            summary="Cuenta corriente del cliente propio en orden cronológico")
def movimientos_cliente(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                        sesion: Session = SESION):
    return cortes.movimientos(sesion, clientes.obtener_propio(sesion, request, ctx, id_cliente))


# ---------------- Obligaciones y pagos ----------------

@router.get("/clientes/{id_cliente}/obligaciones", response_model=SalidaObligaciones,
            summary="Obligaciones del cliente liquidadas a la fecha local del negocio")
def listar_obligaciones(id_cliente: IdRegistro, request: Request, estado: EstadoObligacion | None = None,
                        ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION,
                        reloj: Reloj = Depends(obtener_reloj)):
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    return pagos.listar_obligaciones(sesion, ficha, ctx.negocio, reloj, estado)


@router.get("/obligaciones/{id_obligacion}", response_model=SalidaObligacion,
            summary="Una obligación del propio negocio con su liquidación")
def obtener_obligacion(id_obligacion: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                       sesion: Session = SESION, reloj: Reloj = Depends(obtener_reloj)):
    obligacion = pagos.obtener_propia(sesion, request, ctx, id_obligacion)
    hoy = a_hora_local(reloj.ahora(), ctx.negocio.zona_horaria).date()
    return pagos.presentar_obligacion(sesion, obligacion, hoy)


@router.post("/obligaciones/{id_obligacion}/pagos", response_model=SalidaRegistroPago,
             status_code=status.HTTP_201_CREATED, summary="Registrar el pago total de una obligación")
def registrar_pago(id_obligacion: IdRegistro, datos: EntradaPago, request: Request,
                   ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION,
                   reloj: Reloj = Depends(obtener_reloj)):
    return pagos.crear(sesion, request, ctx, id_obligacion, datos.model_dump(), reloj)


@router.get("/clientes/{id_cliente}/pagos", response_model=list[SalidaHistorialPago],
            summary="Historial de pagos del cliente propio")
def historial_pagos(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                    sesion: Session = SESION):
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    return pagos.historial(sesion, ficha, ctx.negocio)


# ---------------- Ventas ----------------


@router.post("/ventas/simulacion", response_model=SalidaSimulacionVenta,
             summary="Previsualizar una venta sin registrarla")
def simular_venta(datos: EntradaVenta, request: Request, ctx: Contexto = Depends(solo_negocio),
                  sesion: Session = SESION, reloj: Reloj = Depends(obtener_reloj)):
    return ventas.simular(sesion, request, ctx, datos.model_dump(), reloj)

@router.post("/ventas", response_model=SalidaVenta, status_code=status.HTTP_201_CREATED,
             responses={200: {"model": SalidaVenta}}, summary="Registrar una venta al crédito")
def crear_venta(datos: EntradaVenta, request: Request, response: Response,
                clave: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=64,
                                             pattern=r"^[A-Za-z0-9_-]+$")],
                ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION,
                reloj: Reloj = Depends(obtener_reloj)):
    venta, repetida = ventas.crear(sesion, request, ctx, datos.model_dump(), clave, reloj)
    if repetida:
        response.status_code = status.HTTP_200_OK
    return ventas.presentar(sesion, venta, repetida, reloj=reloj)


@router.get("/ventas", response_model=list[SalidaVenta], summary="Ventas del propio negocio")
def listar_ventas(id_cliente: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
                  estado: Literal["VIGENTE", "CANCELADA", "RECHAZADA"] | None = None,
                  ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION,
                  reloj: Reloj = Depends(obtener_reloj)):
    return ventas.listar(sesion, ctx, id_cliente, estado, reloj)


@router.get("/ventas/{id_venta}", response_model=SalidaVenta, summary="Una venta del propio negocio")
def obtener_venta(id_venta: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                  sesion: Session = SESION, reloj: Reloj = Depends(obtener_reloj)):
    return ventas.presentar(sesion, ventas.obtener_propia(sesion, request, ctx, id_venta), reloj=reloj)


@router.get("/resumen", response_model=SalidaResumenNegocio,
            summary="Cartera del negocio a la fecha local: capital por cobrar, vencidas y cobros próximos")
def resumen_negocio(ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION,
                    reloj: Reloj = Depends(obtener_reloj)):
    return resumen.resumen_negocio(sesion, ctx, reloj)


@router.get("/actual", response_model=NegocioResumen, summary="Negocio que administra la sesión")
def negocio_actual(ctx: Contexto = Depends(solo_negocio)):
    return ctx.negocio


# ---------------- Clientes ----------------

@router.get("/clientes", response_model=list[ClienteResumen], summary="Clientes del propio negocio")
def listar_clientes(estado: Estado | None = None, ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    return clientes.listar(sesion, ctx, estado)


@router.get("/clientes/credito", response_model=list[SalidaCreditoCliente],
            summary="Crédito utilizado y disponible de todos los clientes del negocio")
def credito_clientes(ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    return clientes.credito_por_cliente(sesion, ctx)


@router.post("/clientes", response_model=ClienteResumen, status_code=status.HTTP_201_CREATED,
             summary="Registrar un cliente")
def crear_cliente(datos: EntradaCliente, request: Request, ctx: Contexto = Depends(solo_negocio),
                  sesion: Session = SESION):
    return clientes.crear(sesion, request, ctx, datos.model_dump())


@router.get("/clientes/{id_cliente}", response_model=ClienteResumen, summary="Un cliente del propio negocio")
def obtener_cliente(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                    sesion: Session = SESION):
    return clientes.obtener_propio(sesion, request, ctx, id_cliente)


@router.patch("/clientes/{id_cliente}", response_model=ClienteResumen, summary="Actualizar datos del cliente")
def modificar_cliente(id_cliente: IdRegistro, datos: EntradaClienteCambios, request: Request,
                      ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    return clientes.modificar(sesion, request, ctx, ficha, datos.model_dump(exclude_unset=True))


@router.post("/clientes/{id_cliente}/desactivar", response_model=ClienteResumen,
             summary="Desactivar un cliente (no podrá comprar al crédito)")
def desactivar_cliente(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                       sesion: Session = SESION):
    """No borra obligaciones ni historial; el cliente sigue pudiendo consultar su deuda en el portal."""
    return clientes.cambiar_estado(sesion, request, ctx, clientes.obtener_propio(sesion, request, ctx, id_cliente), False)


@router.post("/clientes/{id_cliente}/reactivar", response_model=ClienteResumen, summary="Reactivar un cliente")
def reactivar_cliente(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                      sesion: Session = SESION):
    return clientes.cambiar_estado(sesion, request, ctx, clientes.obtener_propio(sesion, request, ctx, id_cliente), True)


# ---------------- Portal del cliente ----------------

@router.post("/clientes/{id_cliente}/portal", response_model=SalidaPortal, status_code=status.HTTP_201_CREATED,
             summary="Habilitar la cuenta de portal del cliente")
def habilitar_portal(id_cliente: IdRegistro, datos: EntradaPortal, request: Request,
                     ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    """Correo nuevo: crea la cuenta con contraseña temporal. Correo de una cuenta de cliente existente
    (cliente de otro negocio): le envía una INVITACIÓN que su titular acepta desde su portal; hasta entonces
    no se vincula (no envíe contraseña). ``/portal/desactivar`` cancela una invitación pendiente."""
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    ficha, creada = clientes.habilitar_portal(sesion, request, ctx, ficha, datos.email, datos.password)
    return SalidaPortal(cliente=ClienteResumen.model_validate(ficha), cuenta_creada=creada,
                        invitacion_pendiente=not creada)


@router.post("/clientes/{id_cliente}/portal/desactivar", response_model=ClienteResumen,
             summary="Retirar el acceso al portal (solo en este negocio)")
def desactivar_portal(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                      sesion: Session = SESION):
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    return clientes.cambiar_acceso_portal(sesion, request, ctx, ficha, False)


@router.post("/clientes/{id_cliente}/portal/reactivar", response_model=ClienteResumen,
             summary="Restituir el acceso al portal")
def reactivar_portal(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                     sesion: Session = SESION):
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    return clientes.cambiar_acceso_portal(sesion, request, ctx, ficha, True)


@router.post("/clientes/{id_cliente}/portal/restablecer-clave", response_model=ClienteResumen,
             summary="Asignar una contraseña temporal al portal del cliente")
def restablecer_clave_portal(id_cliente: IdRegistro, datos: EntradaClave, request: Request,
                             ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    """Solo si la cuenta no es también cliente de otro negocio."""
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    return clientes.restablecer_clave_portal(sesion, request, ctx, ficha, datos.password)


# ---------------- Condiciones de crédito ----------------

@router.get("/clientes/{id_cliente}/condiciones", response_model=list[SalidaCondicion],
            summary="Historial de condiciones de crédito (la más reciente primero)")
def historial_condiciones(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                          sesion: Session = SESION):
    return condiciones.historial(sesion, clientes.obtener_propio(sesion, request, ctx, id_cliente))


@router.get("/clientes/{id_cliente}/condiciones/vigente", response_model=SalidaCondicion,
            summary="Condición de crédito vigente")
def condicion_vigente(id_cliente: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                      sesion: Session = SESION):
    vigente = condiciones.vigente(sesion, clientes.obtener_propio(sesion, request, ctx, id_cliente))
    if vigente is None:
        raise no_encontrado("condición de crédito vigente")
    return vigente


@router.post("/clientes/{id_cliente}/condiciones", response_model=SalidaCondicion,
             status_code=status.HTTP_201_CREATED, summary="Registrar una nueva versión de la condición de crédito")
def registrar_condicion(id_cliente: IdRegistro, datos: EntradaCondicion, request: Request,
                        ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    """No modifica la condición anterior: la cierra (HISTORICA) y registra la nueva como vigente."""
    ficha = clientes.obtener_propio(sesion, request, ctx, id_cliente)
    entrada = datos.model_dump()
    return condiciones.registrar_condicion(sesion, request, ctx, ficha, entrada)


# ---------------- Catálogo ----------------

@router.get("/productos", response_model=list[SalidaProducto], summary="Catálogo del negocio")
def listar_productos(estado: Estado | None = None, tipo: Literal["PRODUCTO", "SERVICIO"] | None = None,
                     modalidad: Literal["UNICO", "CUOTAS", "AMBAS"] | None = None,
                     ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    return catalogo.listar(sesion, ctx, estado, tipo, modalidad)


@router.post("/productos", response_model=SalidaProducto, status_code=status.HTTP_201_CREATED,
             summary="Registrar un producto o servicio")
def crear_producto(datos: EntradaProducto, request: Request, ctx: Contexto = Depends(solo_negocio),
                   sesion: Session = SESION):
    return catalogo.crear(sesion, request, ctx, datos.model_dump())


@router.get("/productos/{id_producto}", response_model=SalidaProducto, summary="Un producto del catálogo")
def obtener_producto(id_producto: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                     sesion: Session = SESION):
    return catalogo.obtener_propio(sesion, request, ctx, id_producto)


@router.patch("/productos/{id_producto}", response_model=SalidaProducto, summary="Modificar un producto")
def modificar_producto(id_producto: IdRegistro, datos: EntradaProductoCambios, request: Request,
                       ctx: Contexto = Depends(solo_negocio), sesion: Session = SESION):
    producto = catalogo.obtener_propio(sesion, request, ctx, id_producto)
    return catalogo.modificar(sesion, request, ctx, producto, datos.model_dump(exclude_unset=True))


@router.post("/productos/{id_producto}/baja", response_model=SalidaProducto, summary="Dar de baja un producto")
def dar_de_baja_producto(id_producto: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                         sesion: Session = SESION):
    return catalogo.cambiar_estado(sesion, request, ctx, catalogo.obtener_propio(sesion, request, ctx, id_producto), False)


@router.post("/productos/{id_producto}/reactivar", response_model=SalidaProducto, summary="Reactivar un producto")
def reactivar_producto(id_producto: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                       sesion: Session = SESION):
    return catalogo.cambiar_estado(sesion, request, ctx, catalogo.obtener_propio(sesion, request, ctx, id_producto), True)


async def cuerpo_imagen(request: Request) -> bytes:
    """Lee el cuerpo con un límite: no carga en memoria más de 2 MiB + 1 byte."""
    declarado = request.headers.get("content-length")
    if declarado and declarado.isdigit() and int(declarado) > catalogo.TAMANO_MAXIMO_IMAGEN:
        raise ErrorApi(413, "IMAGEN_DEMASIADO_GRANDE", "La imagen supera el máximo de 2 MiB.")
    partes, total = [], 0
    async for trozo in request.stream():
        total += len(trozo)
        if total > catalogo.TAMANO_MAXIMO_IMAGEN:
            raise ErrorApi(413, "IMAGEN_DEMASIADO_GRANDE", "La imagen supera el máximo de 2 MiB.")
        partes.append(trozo)
    return b"".join(partes)


@router.put("/productos/{id_producto}/imagen", response_model=SalidaProducto,
            summary="Subir o reemplazar la imagen (cuerpo binario PNG, JPEG o WebP; máx. 2 MiB)",
            openapi_extra={"requestBody": {"required": True, "content": {
                t: {"schema": {"type": "string", "format": "binary"}} for t in catalogo.TIPOS_IMAGEN}}})
def subir_imagen(id_producto: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                 sesion: Session = SESION, config: Configuracion = Depends(obtener_config),
                 contenido: bytes = Depends(cuerpo_imagen)):
    # El cuerpo se lee DESPUÉS de autenticar y autorizar (orden de las dependencias).
    producto = catalogo.obtener_propio(sesion, request, ctx, id_producto)
    return catalogo.guardar_imagen(sesion, request, ctx, producto, contenido, request.headers.get("content-type"),
                                   request.app.state.almacen)


@router.delete("/productos/{id_producto}/imagen", response_model=SalidaProducto, summary="Quitar la imagen")
def quitar_imagen(id_producto: IdRegistro, request: Request, ctx: Contexto = Depends(solo_negocio),
                  sesion: Session = SESION, config: Configuracion = Depends(obtener_config)):
    producto = catalogo.obtener_propio(sesion, request, ctx, id_producto)
    return catalogo.quitar_imagen(sesion, request, ctx, producto, request.app.state.almacen)
