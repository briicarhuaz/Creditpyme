"""Clientes del negocio y su acceso al portal (Fase 2B-2, apartado C).

- Todas las operaciones se limitan al negocio del contexto autenticado.
- Pedir la ficha de un cliente de OTRO negocio responde 404 (sin revelar que
  existe) y se audita como ACCESO_DENEGADO.
- ``estado_cliente`` (diccionario: «habilitado para comprar al crédito»):
  INACTIVO impide nuevas compras (fase siguiente); NO borra obligaciones ni
  impide consultar.
- ``acceso_portal`` (por ficha): lo gestiona cada negocio. Retirarlo saca la
  ficha del contexto del titular al instante; restituirlo fija
  ``portal_vigente_desde``, de modo que los tokens emitidos antes no vuelven a
  verla. Ninguno de los dos cierra las sesiones del titular en otros negocios
  (auditoría A1 de 2B-2).
- Cuenta de portal: con un correo nuevo se crea una cuenta CLIENTE con contraseña
  temporal. Si el correo es de una cuenta CLIENTE existente (cliente de otro
  negocio), el negocio solo puede INVITARLA: la ficha se vincula cuando el titular
  acepta desde su portal (``/cliente/invitaciones``). Un negocio no puede vincular
  ni afectar una cuenta ajena sin consentimiento.
- Un negocio solo puede restablecer la contraseña de una cuenta que no comparte
  con otro negocio; el intento sobre una compartida se audita.
"""

from decimal import Decimal

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.contexto import Contexto
from app.api.errores import ErrorApi, no_encontrado
from app.db.modelos import Cliente, CondicionCredito, Negocio, ObligacionPago, Usuario

from . import cuentas
from .auditoria import aplicar_cambios, denegar_con_auditoria, registrar

CAMPOS_MODIFICABLES = ("nombres", "documento_identidad", "telefono", "email")


def obtener_propio(sesion: Session, request: Request, ctx: Contexto, id_cliente: int) -> Cliente:
    ficha = sesion.scalars(select(Cliente).where(Cliente.id_cliente == id_cliente,
                                                 Cliente.id_negocio == ctx.negocio.id_negocio)).one_or_none()
    if ficha is not None:
        return ficha
    if sesion.get(Cliente, id_cliente) is not None:  # existe, pero en otro negocio
        denegar_con_auditoria(sesion, request, ctx, "RECURSO_DE_OTRO_NEGOCIO",
                              {"entidad": "cliente", "id_registro": id_cliente}, no_encontrado("cliente"))
    raise no_encontrado("cliente")


def listar(sesion: Session, ctx: Contexto, estado: str | None = None) -> list[Cliente]:
    consulta = select(Cliente).where(Cliente.id_negocio == ctx.negocio.id_negocio).order_by(Cliente.id_cliente)
    if estado:
        consulta = consulta.where(Cliente.estado_cliente == estado)
    return list(sesion.scalars(consulta))


def credito_por_cliente(sesion: Session, ctx: Contexto) -> list[dict]:
    """Crédito de todos los clientes del negocio en dos consultas (pantalla Clientes, RNF-05).

    Utilizado = suma de la amortización de las obligaciones no pagadas; disponible =
    límite de la condición ACTIVA menos utilizado (sin condición: no definido).
    """
    id_negocio = ctx.negocio.id_negocio
    usado = dict(sesion.execute(
        select(ObligacionPago.id_cliente, func.sum(ObligacionPago.amortizacion))
        .where(ObligacionPago.id_negocio == id_negocio, ObligacionPago.estado != "PAGADA")
        .group_by(ObligacionPago.id_cliente)).all())
    vigentes = {c.id_cliente: c for c in sesion.scalars(
        select(CondicionCredito).join(Cliente, Cliente.id_cliente == CondicionCredito.id_cliente)
        .where(Cliente.id_negocio == id_negocio, CondicionCredito.estado_condicion == "ACTIVA"))}
    filas = []
    for id_cliente in sesion.scalars(select(Cliente.id_cliente).where(Cliente.id_negocio == id_negocio)
                                     .order_by(Cliente.id_cliente)):
        utilizado = usado.get(id_cliente) or Decimal("0")
        cond = vigentes.get(id_cliente)
        filas.append({"id_cliente": id_cliente, "moneda": cond.moneda if cond else None,
                      "limite_credito": cond.limite_credito if cond else None, "credito_utilizado": utilizado,
                      "credito_disponible": cond.limite_credito - utilizado if cond else None})
    return filas


def _documento_libre(sesion: Session, ctx: Contexto, documento: str, excepto: int | None = None) -> None:
    consulta = select(Cliente.id_cliente).where(Cliente.id_negocio == ctx.negocio.id_negocio,
                                                Cliente.documento_identidad == documento)
    existente = sesion.scalars(consulta).first()
    if existente is not None and existente != excepto:
        raise ErrorApi(409, "DOCUMENTO_DUPLICADO", "Ya existe un cliente con ese documento en el negocio.")


def crear(sesion: Session, request: Request, ctx: Contexto, datos: dict) -> Cliente:
    _documento_libre(sesion, ctx, datos["documento_identidad"])
    ficha = Cliente(id_negocio=ctx.negocio.id_negocio, nombres=datos["nombres"],
                    documento_identidad=datos["documento_identidad"], telefono=datos.get("telefono"),
                    email=datos.get("email"))
    sesion.add(ficha)
    sesion.flush()
    registrar(sesion, request, ctx.usuario.id_usuario, "ALTA", "cliente", ficha.id_cliente, ctx.negocio.id_negocio,
              {k: datos.get(k) for k in CAMPOS_MODIFICABLES})
    return ficha


def modificar(sesion: Session, request: Request, ctx: Contexto, ficha: Cliente, datos: dict) -> Cliente:
    datos = {k: v for k, v in datos.items() if k in CAMPOS_MODIFICABLES}
    if "documento_identidad" in datos:
        _documento_libre(sesion, ctx, datos["documento_identidad"], excepto=ficha.id_cliente)
    cambios = aplicar_cambios(ficha, datos)
    if cambios:
        registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "cliente", ficha.id_cliente,
                  ctx.negocio.id_negocio, cambios)
    return ficha


def cambiar_estado(sesion: Session, request: Request, ctx: Contexto, ficha: Cliente, activo: bool) -> Cliente:
    nuevo = "ACTIVO" if activo else "INACTIVO"
    if ficha.estado_cliente == nuevo:
        raise ErrorApi(409, "ESTADO_SIN_CAMBIO", f"El cliente ya está {nuevo.lower()}.")
    anterior, ficha.estado_cliente = ficha.estado_cliente, nuevo
    registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION" if activo else "BAJA", "cliente",
              ficha.id_cliente, ctx.negocio.id_negocio, {"estado_cliente": {"antes": anterior, "despues": nuevo}})
    return ficha


# ---------------- Portal del cliente (lado del negocio) ----------------

def habilitar_portal(sesion: Session, request: Request, ctx: Contexto, ficha: Cliente, email: str,
                     clave: str | None) -> tuple[Cliente, bool]:
    """Crea la cuenta (correo nuevo) o invita a una cuenta de cliente existente. Devuelve (ficha, creada)."""
    if ficha.id_usuario is not None:
        raise ErrorApi(409, "PORTAL_YA_HABILITADO", "El cliente ya tiene una cuenta de portal.")
    if ficha.id_usuario_invitado is not None:
        raise ErrorApi(409, "INVITACION_PENDIENTE", "Ya hay una invitación pendiente para este cliente.")
    email = cuentas.normalizar_email(email)
    existente = cuentas.buscar_por_email(sesion, email)
    if existente is None:
        if not clave:
            raise ErrorApi(422, "CLAVE_REQUERIDA", "Indique una contraseña temporal para la cuenta nueva.")
        usuario = cuentas.crear_usuario(sesion, request, ctx.usuario.id_usuario, email, clave, "CLIENTE",
                                        ctx.negocio.id_negocio)
        ficha.id_usuario = usuario.id_usuario
        ficha.acceso_portal = "ACTIVO"
        registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "cliente", ficha.id_cliente,
                  ctx.negocio.id_negocio, {"portal": "HABILITADO", "id_usuario": usuario.id_usuario,
                                           "cuenta_creada": True})
        return ficha, True
    if existente.rol != "CLIENTE":
        raise ErrorApi(409, "EMAIL_DUPLICADO", "Ese correo pertenece a una cuenta que no es de cliente.")
    if clave:
        raise ErrorApi(409, "CUENTA_EXISTENTE", "Ya existe una cuenta de cliente con ese correo: se le enviará una "
                       "invitación que su titular debe aceptar (no envíe contraseña).")
    if sesion.scalar(select(func.count()).select_from(Cliente).where(
            Cliente.id_negocio == ctx.negocio.id_negocio, Cliente.id_usuario == existente.id_usuario)):
        raise ErrorApi(409, "CUENTA_YA_VINCULADA", "Esa cuenta ya está vinculada a otro cliente de este negocio.")
    ficha.id_usuario_invitado = existente.id_usuario
    registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "cliente", ficha.id_cliente,
              ctx.negocio.id_negocio, {"portal": "INVITACION_ENVIADA", "id_usuario_invitado": existente.id_usuario})
    return ficha, False


def _ahora_exacto():
    """Instante real (no el inicio de la transacción): los tokens emitidos antes quedan fuera."""
    return func.clock_timestamp()


def cambiar_acceso_portal(sesion: Session, request: Request, ctx: Contexto, ficha: Cliente, activo: bool) -> Cliente:
    if ficha.id_usuario is None and ficha.id_usuario_invitado is not None and not activo:
        invitado, ficha.id_usuario_invitado = ficha.id_usuario_invitado, None
        registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "cliente", ficha.id_cliente,
                  ctx.negocio.id_negocio, {"portal": "INVITACION_CANCELADA", "id_usuario_invitado": invitado})
        return ficha
    if ficha.id_usuario is None:
        raise ErrorApi(409, "SIN_PORTAL", "El cliente no tiene cuenta de portal.")
    nuevo = "ACTIVO" if activo else "INACTIVO"
    if ficha.acceso_portal == nuevo:
        raise ErrorApi(409, "ESTADO_SIN_CAMBIO", f"El acceso al portal ya está {nuevo.lower()}.")
    anterior, ficha.acceso_portal = ficha.acceso_portal, nuevo
    if activo:
        ficha.portal_vigente_desde = _ahora_exacto()  # los tokens emitidos antes no ven esta ficha
    registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "cliente", ficha.id_cliente,
              ctx.negocio.id_negocio, {"acceso_portal": {"antes": anterior, "despues": nuevo}})
    return ficha


def restablecer_clave_portal(sesion: Session, request: Request, ctx: Contexto, ficha: Cliente, clave: str) -> Cliente:
    if ficha.id_usuario is None:
        raise ErrorApi(409, "SIN_PORTAL", "El cliente no tiene cuenta de portal.")
    usuario = sesion.get(Usuario, ficha.id_usuario)
    otros = sesion.scalar(select(func.count()).select_from(Cliente).where(
        Cliente.id_usuario == usuario.id_usuario, Cliente.id_negocio != ctx.negocio.id_negocio))
    if otros:
        denegar_con_auditoria(sesion, request, ctx, "CUENTA_COMPARTIDA",
                              {"operacion": "RESTABLECER_CLAVE", "id_usuario": usuario.id_usuario},
                              ErrorApi(409, "CUENTA_COMPARTIDA",
                                       "La cuenta también es cliente de otro negocio; solo su titular o la plataforma "
                                       "pueden cambiar su contraseña."))
    cuentas.restablecer_clave(sesion, request, ctx.usuario.id_usuario, usuario, clave, ctx.negocio.id_negocio)
    return ficha


# ---------------- Invitaciones (lado del cliente) ----------------

def _invitacion_propia(sesion: Session, request: Request, ctx: Contexto, id_cliente: int) -> Cliente:
    for ficha in ctx.invitaciones:
        if ficha.id_cliente == id_cliente:
            return ficha
    if sesion.get(Cliente, id_cliente) is not None:
        denegar_con_auditoria(sesion, request, ctx, "INVITACION_AJENA",
                              {"entidad": "cliente", "id_registro": id_cliente}, no_encontrado("invitación"))
    raise no_encontrado("invitación")


def responder_invitacion(sesion: Session, request: Request, ctx: Contexto, id_cliente: int, aceptar: bool) -> Cliente:
    ficha = _invitacion_propia(sesion, request, ctx, id_cliente)
    sesion.refresh(ficha, with_for_update=True)
    if ficha.id_usuario_invitado != ctx.usuario.id_usuario:  # cancelada mientras tanto
        raise no_encontrado("invitación")
    ficha.id_usuario_invitado = None
    if aceptar:
        ficha.id_usuario = ctx.usuario.id_usuario
        ficha.acceso_portal = "ACTIVO"
        # La vinculación la decide el propio titular: sus tokens vigentes deben ver la ficha que aceptó.
        # (portal_vigente_desde sirve para que una RESTITUCIÓN del acceso no reabra tokens anteriores.)
        ficha.portal_vigente_desde = func.to_timestamp(0)
    registrar(sesion, request, ctx.usuario.id_usuario, "MODIFICACION", "cliente", ficha.id_cliente,
              ficha.id_negocio, {"portal": "INVITACION_ACEPTADA" if aceptar else "INVITACION_RECHAZADA"})
    return ficha


def nombre_negocio(sesion: Session, id_negocio: int) -> str:
    return sesion.scalar(select(Negocio.nombre_comercial).where(Negocio.id_negocio == id_negocio))
