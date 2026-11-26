"""Contexto autenticado: quién es el usuario y a qué datos puede llegar.

El contexto se obtiene SIEMPRE de la base de datos a partir del id del usuario
del token; nunca de parámetros enviados por el navegador. Se vuelve a calcular
en cada petición, de modo que desactivar una cuenta, un negocio o un cliente
surte efecto de inmediato aunque el token aún no haya expirado.

Reglas por perfil:

- PLATAFORMA: sin negocio asociado.
- NEGOCIO: exactamente un negocio ACTIVO cuyo ``id_usuario_admin`` es el
  usuario. El esquema no impide que una cuenta administre dos negocios
  (``negocio.id_usuario_admin`` no es UNIQUE); en ese caso el contexto sería
  ambiguo y el acceso se deniega (decisión pendiente del equipo: restricción
  UNIQUE o selección explícita de negocio).
- CLIENTE: sus fichas de cliente ACTIVAS en negocios ACTIVOS (una persona
  puede ser cliente de varios negocios: ``UNIQUE (id_negocio, id_usuario)``).
"""

from dataclasses import dataclass, field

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


def resolver_contexto(sesion: Session, usuario: Usuario) -> Contexto:
    """Construye el contexto o lanza AccesoDenegado si la cuenta no puede operar."""
    if usuario.estado != "ACTIVO":
        raise AccesoDenegado("CUENTA_INACTIVA", "La cuenta está deshabilitada.")
    if usuario.rol == "PLATAFORMA":
        return Contexto(usuario)
    if usuario.rol == "NEGOCIO":
        negocios = sesion.scalars(
            select(Negocio).where(Negocio.id_usuario_admin == usuario.id_usuario, Negocio.estado == "ACTIVO")
        ).all()
        if not negocios:
            raise AccesoDenegado("NEGOCIO_INACTIVO", "La cuenta no administra ningún negocio activo.")
        if len(negocios) > 1:
            raise AccesoDenegado("CONTEXTO_AMBIGUO", "La cuenta administra más de un negocio activo.")
        return Contexto(usuario, negocio=negocios[0])
    if usuario.rol == "CLIENTE":
        cuentas = sesion.scalars(
            select(Cliente)
            .join(Negocio, Negocio.id_negocio == Cliente.id_negocio)
            .where(Cliente.id_usuario == usuario.id_usuario, Cliente.estado_cliente == "ACTIVO",
                   Negocio.estado == "ACTIVO")
            .order_by(Cliente.id_negocio)
        ).all()
        if not cuentas:
            raise AccesoDenegado("SIN_CUENTA_ACTIVA", "La cuenta no tiene ningún crédito activo en un negocio activo.")
        return Contexto(usuario, cuentas_cliente=tuple(cuentas))
    raise AccesoDenegado("ROL_DESCONOCIDO", "Perfil de usuario no reconocido.")
