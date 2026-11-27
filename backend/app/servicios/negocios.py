"""Administración de negocios por el administrador de plataforma (Fase 2B-2, apartado A).

- Alta de un negocio con su administrador (cuenta nueva con contraseña temporal,
  o una cuenta NEGOCIO existente sin negocio activo), en una sola transacción.
- Un administrador gestiona un único negocio ACTIVO (``ux_negocio_admin_activo``).
- Baja y reactivación lógicas: los registros se conservan; la baja corta de
  inmediato el acceso del administrador y de los clientes (el contexto se
  verifica en cada petición). La reactivación fija ``vigente_desde``: ningún
  token emitido antes vuelve a acceder a este negocio, pero los clientes no
  pierden sus sesiones en otros negocios (auditoría A1). La versión de
  credenciales del administrador también se incrementa (su cuenta es de un solo negocio).
- Campos modificables: nombre comercial, rubro, representante y zona horaria.
  El RUC identifica al negocio y no se modifica (se valida su formato y unicidad).
"""

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errores import ErrorApi, no_encontrado
from app.db.modelos import Negocio, Usuario

from . import cuentas
from .auditoria import aplicar_cambios, registrar

CAMPOS_MODIFICABLES = ("nombre_comercial", "rubro", "representante", "zona_horaria")


def validar_zona(zona: str) -> str:
    try:
        ZoneInfo(zona)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ErrorApi(422, "ZONA_HORARIA_INVALIDA", f"Zona horaria IANA no válida: {zona!r}.") from exc
    return zona


def hoy_en(zona: str):
    return datetime.now(ZoneInfo(zona)).date()


def obtener(sesion: Session, id_negocio: int) -> Negocio:
    negocio = sesion.get(Negocio, id_negocio)
    if negocio is None:
        raise no_encontrado("negocio")
    return negocio


def listar(sesion: Session, estado: str | None = None) -> list[Negocio]:
    consulta = select(Negocio).order_by(Negocio.id_negocio)
    if estado:
        consulta = consulta.where(Negocio.estado == estado)
    return list(sesion.scalars(consulta))


def _admin_disponible(sesion: Session, id_usuario: int, excepto_negocio: int | None = None) -> Usuario:
    usuario = sesion.get(Usuario, id_usuario)
    if usuario is None or usuario.rol != "NEGOCIO":
        raise ErrorApi(422, "ADMINISTRADOR_INVALIDO", "El administrador debe ser una cuenta de perfil NEGOCIO.")
    if usuario.estado != "ACTIVO":
        raise ErrorApi(409, "ADMINISTRADOR_INACTIVO", "La cuenta del administrador está deshabilitada.")
    actual = cuentas.negocio_activo_de(sesion, id_usuario)
    if actual is not None and actual.id_negocio != excepto_negocio:
        raise ErrorApi(409, "ADMINISTRADOR_CON_NEGOCIO_ACTIVO", "Esa cuenta ya administra un negocio activo.")
    return usuario


def crear(sesion: Session, request: Request, id_actor: int, datos: dict, admin_nuevo: dict | None,
          id_admin_existente: int | None) -> Negocio:
    zona = validar_zona(datos.get("zona_horaria") or "America/Lima")
    if sesion.scalars(select(Negocio).where(Negocio.ruc == datos["ruc"])).first() is not None:
        raise ErrorApi(409, "RUC_DUPLICADO", "Ya existe un negocio registrado con ese RUC.")
    if (admin_nuevo is None) == (id_admin_existente is None):
        raise ErrorApi(422, "ADMINISTRADOR_REQUERIDO",
                       "Indique un administrador nuevo (correo y contraseña) o el id de una cuenta existente.")
    if admin_nuevo is not None:
        admin = cuentas.crear_usuario(sesion, request, id_actor, admin_nuevo["email"], admin_nuevo["password"],
                                      "NEGOCIO")
    else:
        admin = _admin_disponible(sesion, id_admin_existente)
    negocio = Negocio(id_usuario_admin=admin.id_usuario, nombre_comercial=datos["nombre_comercial"],
                      ruc=datos["ruc"], rubro=datos["rubro"], representante=datos["representante"],
                      zona_horaria=zona, fecha_afiliacion=hoy_en(zona))
    sesion.add(negocio)
    sesion.flush()
    registrar(sesion, request, id_actor, "ALTA", "negocio", negocio.id_negocio, negocio.id_negocio,
              {"ruc": negocio.ruc, "nombre_comercial": negocio.nombre_comercial, "id_usuario_admin": admin.id_usuario})
    return negocio


def modificar(sesion: Session, request: Request, id_actor: int, negocio: Negocio, datos: dict) -> Negocio:
    datos = {k: v for k, v in datos.items() if k in CAMPOS_MODIFICABLES and v is not None}
    if "zona_horaria" in datos:
        validar_zona(datos["zona_horaria"])
    cambios = aplicar_cambios(negocio, datos)
    if cambios:
        registrar(sesion, request, id_actor, "MODIFICACION", "negocio", negocio.id_negocio, negocio.id_negocio, cambios)
    return negocio


def dar_de_baja(sesion: Session, request: Request, id_actor: int, negocio: Negocio) -> Negocio:
    if negocio.estado == "INACTIVO":
        raise ErrorApi(409, "ESTADO_SIN_CAMBIO", "El negocio ya está dado de baja.")
    negocio.estado = "INACTIVO"
    negocio.fecha_baja = max(hoy_en(negocio.zona_horaria), negocio.fecha_afiliacion)
    cuentas.revocar_tokens(sesion, sesion.get(Usuario, negocio.id_usuario_admin))
    registrar(sesion, request, id_actor, "BAJA", "negocio", negocio.id_negocio, negocio.id_negocio,
              {"estado": {"antes": "ACTIVO", "despues": "INACTIVO"}, "fecha_baja": negocio.fecha_baja})
    return negocio


def reactivar(sesion: Session, request: Request, id_actor: int, negocio: Negocio) -> Negocio:
    if negocio.estado == "ACTIVO":
        raise ErrorApi(409, "ESTADO_SIN_CAMBIO", "El negocio ya está activo.")
    _admin_disponible(sesion, negocio.id_usuario_admin)
    fecha_baja = negocio.fecha_baja
    negocio.estado = "ACTIVO"
    negocio.fecha_baja = None
    # clock_timestamp(): instante real de la reactivación (now() sería el inicio de la transacción).
    negocio.vigente_desde = func.clock_timestamp()
    cuentas.revocar_tokens(sesion, sesion.get(Usuario, negocio.id_usuario_admin))
    registrar(sesion, request, id_actor, "MODIFICACION", "negocio", negocio.id_negocio, negocio.id_negocio,
              {"estado": {"antes": "INACTIVO", "despues": "ACTIVO"}, "fecha_baja_anterior": fecha_baja})
    return negocio


def cambiar_administrador(sesion: Session, request: Request, id_actor: int, negocio: Negocio,
                          id_nuevo: int) -> Negocio:
    if negocio.id_usuario_admin == id_nuevo:
        raise ErrorApi(409, "ESTADO_SIN_CAMBIO", "Esa cuenta ya administra el negocio.")
    _admin_disponible(sesion, id_nuevo, excepto_negocio=negocio.id_negocio)
    anterior = negocio.id_usuario_admin
    negocio.id_usuario_admin = id_nuevo
    cuentas.revocar_tokens(sesion, sesion.get(Usuario, anterior))
    cuentas.revocar_tokens(sesion, sesion.get(Usuario, id_nuevo))
    registrar(sesion, request, id_actor, "MODIFICACION", "negocio", negocio.id_negocio, negocio.id_negocio,
              {"id_usuario_admin": {"antes": anterior, "despues": id_nuevo}})
    return negocio
