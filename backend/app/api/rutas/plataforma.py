"""Administrador de plataforma: negocios y cuentas de usuario (Fase 2B-2, apartados A y B).

Todas las rutas exigen el perfil PLATAFORMA y una contraseña no temporal.
Las altas, bajas y modificaciones se auditan en la misma transacción.
No existe autorregistro público: estas rutas solo las usa un administrador ya autenticado.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.dependencias import SESION, solo_plataforma
from app.api.esquemas import (
    SalidaResumenPlataforma,
    EntradaCambioAdministrador,
    EntradaClave,
    EntradaNegocio,
    EntradaNegocioCambios,
    EntradaUsuario,
    NegocioDetalle,
    SalidaUsuario,
)
from app.db.modelos import Cliente, Negocio, Usuario
from app.servicios import cuentas, negocios

router = APIRouter(prefix="/plataforma", tags=["administrador de plataforma"])
IdRegistro = Annotated[int, Path(gt=0, le=2**63 - 1)]
Estado = Literal["ACTIVO", "INACTIVO"]


# ---------------- Negocios ----------------

@router.get("/negocios", response_model=list[NegocioDetalle], summary="Negocios afiliados")
def listar_negocios(estado: Estado | None = None, _: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    return negocios.listar(sesion, estado)


@router.post("/negocios", response_model=NegocioDetalle, status_code=status.HTTP_201_CREATED,
             summary="Afiliar un negocio con su administrador")
def crear_negocio(datos: EntradaNegocio, request: Request, ctx: Contexto = Depends(solo_plataforma),
                  sesion: Session = SESION):
    """Crea el negocio y su administrador en una sola transacción.

    Envíe ``administrador`` (correo y contraseña temporal) para una cuenta nueva, o
    ``id_usuario_admin`` para una cuenta NEGOCIO existente que no administre otro negocio activo.
    """
    return negocios.crear(sesion, request, ctx.usuario.id_usuario, datos.model_dump(exclude={"administrador"}),
                          datos.administrador.model_dump() if datos.administrador else None, datos.id_usuario_admin)


@router.get("/negocios/{id_negocio}", response_model=NegocioDetalle, summary="Un negocio")
def obtener_negocio(id_negocio: IdRegistro, _: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    return negocios.obtener(sesion, id_negocio)


@router.patch("/negocios/{id_negocio}", response_model=NegocioDetalle, summary="Modificar datos del negocio")
def modificar_negocio(id_negocio: IdRegistro, datos: EntradaNegocioCambios, request: Request,
                      ctx: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    """Modificables: nombre comercial, rubro, representante y zona horaria. El RUC no se modifica."""
    return negocios.modificar(sesion, request, ctx.usuario.id_usuario, negocios.obtener(sesion, id_negocio),
                              datos.model_dump(exclude_unset=True))


@router.post("/negocios/{id_negocio}/baja", response_model=NegocioDetalle, summary="Dar de baja un negocio")
def dar_de_baja_negocio(id_negocio: IdRegistro, request: Request, ctx: Contexto = Depends(solo_plataforma),
                        sesion: Session = SESION):
    """Baja lógica: se conservan todos sus registros y se corta el acceso de su administrador y sus clientes."""
    return negocios.dar_de_baja(sesion, request, ctx.usuario.id_usuario, negocios.obtener(sesion, id_negocio))


@router.post("/negocios/{id_negocio}/reactivar", response_model=NegocioDetalle, summary="Reactivar un negocio")
def reactivar_negocio(id_negocio: IdRegistro, request: Request, ctx: Contexto = Depends(solo_plataforma),
                      sesion: Session = SESION):
    return negocios.reactivar(sesion, request, ctx.usuario.id_usuario, negocios.obtener(sesion, id_negocio))


@router.put("/negocios/{id_negocio}/administrador", response_model=NegocioDetalle,
            summary="Asociar otro administrador al negocio")
def cambiar_administrador(id_negocio: IdRegistro, datos: EntradaCambioAdministrador, request: Request,
                          ctx: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    return negocios.cambiar_administrador(sesion, request, ctx.usuario.id_usuario,
                                          negocios.obtener(sesion, id_negocio), datos.id_usuario_admin)


# ---------------- Usuarios ----------------

@router.get("/resumen", response_model=SalidaResumenPlataforma, summary="Clientes registrados por negocio")
def resumen(_: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    filas = sesion.execute(
        select(Negocio.id_negocio, Negocio.nombre_comercial, Negocio.rubro, Negocio.estado,
               func.count(Cliente.id_cliente), func.count(Cliente.id_cliente).filter(Cliente.estado_cliente == "ACTIVO"))
        .outerjoin(Cliente, Cliente.id_negocio == Negocio.id_negocio)
        .group_by(Negocio.id_negocio).order_by(func.count(Cliente.id_cliente).desc(), Negocio.id_negocio)).all()
    detalle = [{"id_negocio": i, "nombre_comercial": n, "rubro": r, "estado": e, "clientes": c, "clientes_activos": a}
               for i, n, r, e, c, a in filas]
    return {"clientes_total": sum(d["clientes"] for d in detalle), "clientes_por_negocio": detalle}


@router.get("/usuarios", response_model=list[SalidaUsuario], summary="Cuentas de usuario")
def listar_usuarios(rol: Literal["PLATAFORMA", "NEGOCIO", "CLIENTE"] | None = None, estado: Estado | None = None,
                    _: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    consulta = select(Usuario).order_by(Usuario.id_usuario)
    if rol:
        consulta = consulta.where(Usuario.rol == rol)
    if estado:
        consulta = consulta.where(Usuario.estado == estado)
    usuarios = list(sesion.scalars(consulta))
    # AUD-12: contexto de negocio de cada cuenta, en dos consultas (administración y fichas de cliente).
    asociados: dict[int, list[dict]] = {}
    administra = sesion.execute(select(Negocio.id_usuario_admin, Negocio.id_negocio, Negocio.nombre_comercial,
                                       Negocio.estado).order_by(Negocio.id_negocio)).all()
    compra_en = sesion.execute(select(Cliente.id_usuario, Negocio.id_negocio, Negocio.nombre_comercial, Negocio.estado)
                               .join(Negocio, Negocio.id_negocio == Cliente.id_negocio)
                               .where(Cliente.id_usuario.is_not(None)).order_by(Negocio.id_negocio)).all()
    for relacion, filas in (("ADMINISTRADOR", administra), ("CLIENTE", compra_en)):
        for id_usuario, id_negocio, nombre, est in filas:
            asociados.setdefault(id_usuario, []).append(
                {"id_negocio": id_negocio, "nombre_comercial": nombre, "estado": est, "relacion": relacion})
    return [{**{c: getattr(u, c) for c in ("id_usuario", "email", "rol", "estado", "fecha_registro",
                                            "debe_cambiar_clave")}, "negocios": asociados.get(u.id_usuario, [])}
            for u in usuarios]


@router.post("/usuarios", response_model=SalidaUsuario, status_code=status.HTTP_201_CREATED,
             summary="Crear una cuenta de plataforma o de administrador de negocio")
def crear_usuario(datos: EntradaUsuario, request: Request, ctx: Contexto = Depends(solo_plataforma),
                  sesion: Session = SESION):
    """La contraseña es temporal: el titular debe cambiarla al iniciar sesión.

    Una cuenta NEGOCIO se asocia después a un negocio (al afiliarlo o con PUT .../administrador).
    """
    return cuentas.crear_usuario(sesion, request, ctx.usuario.id_usuario, datos.email, datos.password, datos.rol)


@router.get("/usuarios/{id_usuario}", response_model=SalidaUsuario, summary="Una cuenta de usuario")
def obtener_usuario(id_usuario: IdRegistro, _: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    return cuentas.obtener_usuario(sesion, id_usuario)


@router.post("/usuarios/{id_usuario}/desactivar", response_model=SalidaUsuario, summary="Desactivar una cuenta")
def desactivar_usuario(id_usuario: IdRegistro, request: Request, ctx: Contexto = Depends(solo_plataforma),
                       sesion: Session = SESION):
    return cuentas.cambiar_estado(sesion, request, ctx.usuario.id_usuario,
                                  cuentas.obtener_usuario(sesion, id_usuario), activo=False)


@router.post("/usuarios/{id_usuario}/reactivar", response_model=SalidaUsuario, summary="Reactivar una cuenta")
def reactivar_usuario(id_usuario: IdRegistro, request: Request, ctx: Contexto = Depends(solo_plataforma),
                      sesion: Session = SESION):
    """Reactivar invalida los tokens emitidos antes de la desactivación."""
    return cuentas.cambiar_estado(sesion, request, ctx.usuario.id_usuario,
                                  cuentas.obtener_usuario(sesion, id_usuario), activo=True)


@router.post("/usuarios/{id_usuario}/restablecer-clave", response_model=SalidaUsuario,
             summary="Asignar una contraseña temporal")
def restablecer_clave(id_usuario: IdRegistro, datos: EntradaClave, request: Request,
                      ctx: Contexto = Depends(solo_plataforma), sesion: Session = SESION):
    return cuentas.restablecer_clave(sesion, request, ctx.usuario.id_usuario,
                                     cuentas.obtener_usuario(sesion, id_usuario), datos.password)
