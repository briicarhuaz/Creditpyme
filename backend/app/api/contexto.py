"""Contexto autenticado: quién es el usuario y a qué datos puede llegar.

El contexto se obtiene SIEMPRE de la base de datos a partir del id del usuario
del token; nunca de parámetros enviados por el navegador. Se vuelve a calcular
en cada petición, de modo que desactivar una cuenta, un negocio o una ficha
surte efecto de inmediato aunque el token aún no haya expirado.

Reglas por perfil:

- PLATAFORMA: sin negocio asociado.
- NEGOCIO: exactamente un negocio ACTIVO cuyo ``id_usuario_admin`` es el
  usuario (la base lo garantiza con ``ux_negocio_admin_activo``; el control de
  ambigüedad se conserva como defensa).
- CLIENTE: sus fichas con ``acceso_portal = ACTIVO`` en negocios ACTIVOS (una
  persona puede ser cliente de varios negocios: ``UNIQUE (id_negocio, id_usuario)``).
  ``estado_cliente`` NO interviene: un cliente INACTIVO no puede comprar, pero
  sigue consultando sus deudas (decisión 2 de 2B-2). Si aún no tiene fichas
  vinculadas pero sí invitaciones pendientes, entra solo para aceptarlas.

Revocación por recurso (auditoría A1 de 2B-2): con ``emitido`` (instante de
emisión del token), un negocio reactivado o una ficha cuyo acceso se restituyó
solo son visibles para tokens emitidos desde ``vigente_desde`` /
``portal_vigente_desde``. Así los tokens anteriores no reviven, sin cerrar las
sesiones del titular en otros negocios. La comparación usa el reclamo ``emi`` del
token (microsegundos), no el ``iat`` en segundos, para que no haya ninguna
ventana en la que un token anterior a la reactivación siga valiendo.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.modelos import Cliente, Negocio, Usuario


class AccesoDenegado(Exception):
    def __init__(self, motivo: str, mensaje: str):
        super().__init__(mensaje)
        self.motivo = motivo
        self.mensaje = mensaje


@dataclass(frozen=True)
class Contexto:
    usuario: Usuario
    negocio: Negocio | None = None
    cuentas_cliente: tuple[Cliente, ...] = field(default_factory=tuple)
    invitaciones: tuple[Cliente, ...] = field(default_factory=tuple)

    @property
    def rol(self) -> str:
        return self.usuario.rol

    @property
    def id_negocio(self) -> int | None:
        """Negocio del administrador; para un cliente, el negocio si tiene una sola cuenta."""
        if self.negocio is not None:
            return self.negocio.id_negocio
        if len(self.cuentas_cliente) == 1:
            return self.cuentas_cliente[0].id_negocio
        return None

    @property
    def ids_clientes(self) -> frozenset[int]:
        return frozenset(c.id_cliente for c in self.cuentas_cliente)


def invitaciones_de(sesion: Session, usuario: Usuario) -> list[Cliente]:
    return list(sesion.scalars(
        select(Cliente).join(Negocio, Negocio.id_negocio == Cliente.id_negocio)
        .where(Cliente.id_usuario_invitado == usuario.id_usuario, Negocio.estado == "ACTIVO")
        .order_by(Cliente.id_negocio)))


def resolver_contexto(sesion: Session, usuario: Usuario, emitido: datetime | None = None) -> Contexto:
    """Construye el contexto o lanza AccesoDenegado si la cuenta no puede operar.

    ``emitido`` es el instante de emisión del token (None en el propio inicio de sesión).
    """
    if usuario.estado != "ACTIVO":
        raise AccesoDenegado("CUENTA_INACTIVA", "La cuenta está deshabilitada.")
    if usuario.rol == "PLATAFORMA":
        return Contexto(usuario)
    if usuario.rol == "NEGOCIO":
        consulta = select(Negocio).where(Negocio.id_usuario_admin == usuario.id_usuario, Negocio.estado == "ACTIVO")
        negocios = sesion.scalars(consulta).all()
        if not negocios:
            raise AccesoDenegado("NEGOCIO_INACTIVO", "La cuenta no administra ningún negocio activo.")
        if len(negocios) > 1:
            raise AccesoDenegado("CONTEXTO_AMBIGUO", "La cuenta administra más de un negocio activo.")
        if emitido is not None and negocios[0].vigente_desde > emitido:
            raise AccesoDenegado("NEGOCIO_REACTIVADO", "El negocio fue reactivado; inicie sesión nuevamente.")
        return Contexto(usuario, negocio=negocios[0])
    if usuario.rol == "CLIENTE":
        consulta = (
            select(Cliente).join(Negocio, Negocio.id_negocio == Cliente.id_negocio)
            .where(Cliente.id_usuario == usuario.id_usuario, Cliente.acceso_portal == "ACTIVO",
                   Negocio.estado == "ACTIVO")
            .order_by(Cliente.id_negocio)
        )
        if emitido is not None:
            consulta = consulta.where(Negocio.vigente_desde <= emitido, Cliente.portal_vigente_desde <= emitido)
        cuentas = sesion.scalars(consulta).all()
        invitaciones = invitaciones_de(sesion, usuario)
        if not cuentas and not invitaciones:
            raise AccesoDenegado("SIN_CUENTA_ACTIVA", "La cuenta no tiene acceso habilitado en ningún negocio activo.")
        return Contexto(usuario, cuentas_cliente=tuple(cuentas), invitaciones=tuple(invitaciones))
    raise AccesoDenegado("ROL_DESCONOCIDO", "Perfil de usuario no reconocido.")
