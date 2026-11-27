"""Usuarios, negocios y clientes de prueba para la API (solo pruebas).

Las contraseñas son ficticias y solo existen dentro de la base de pruebas, que se
revierte al terminar cada prueba.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.modelos import Cliente, Negocio, Usuario
from app.seguridad import contrasenas

CLAVE = "Clave-de-prueba-2026"
_HASH = contrasenas.hashear(CLAVE)  # se calcula una vez: Argon2id es deliberadamente costoso


@dataclass
class Escenario:
    plataforma: Usuario
    admin_a: Usuario
    admin_b: Usuario
    negocio_a: Negocio
    negocio_b: Negocio
    cliente_a1: Cliente      # usuario cliente1, en el negocio A
    cliente_a2: Cliente      # usuario cliente2, en el negocio A
    cliente_b1: Cliente      # usuario cliente3, en el negocio B
    multi_a: Cliente         # usuario multi, cliente de A y de B
    multi_b: Cliente
    inactivo: Usuario        # cuenta INACTIVA (rol NEGOCIO, negocio activo)
    admin_negocio_inactivo: Usuario
    cliente_inactivo: Usuario  # su única ficha está INACTIVA para comprar (sigue pudiendo consultar)
    cliente_sin_portal: Usuario  # su única ficha tiene el acceso al portal retirado
    admin_historico: Usuario   # administra un negocio activo y otro dado de baja (histórico)


def usuario(s: Session, email: str, rol: str, estado: str = "ACTIVO", hash_clave: str = _HASH) -> Usuario:
    u = Usuario(email=email, password_hash=hash_clave, rol=rol, estado=estado)
    s.add(u)
    s.flush()
    return u


def negocio(s: Session, admin: Usuario, nombre: str, ruc: str, estado: str = "ACTIVO") -> Negocio:
    n = Negocio(id_usuario_admin=admin.id_usuario, nombre_comercial=nombre, ruc=ruc, rubro="Bodega",
                representante="Representante ficticio", estado=estado)
    s.add(n)
    s.flush()
    return n


def cliente(s: Session, neg: Negocio, cuenta: Usuario | None, documento: str, nombres: str,
            estado: str = "ACTIVO") -> Cliente:
    c = Cliente(id_negocio=neg.id_negocio, id_usuario=cuenta.id_usuario if cuenta else None,
                nombres=nombres, documento_identidad=documento, estado_cliente=estado)
    s.add(c)
    s.flush()
    return c


def poblar(s: Session) -> Escenario:
    plataforma = usuario(s, "soporte@creditpyme.pe", "PLATAFORMA")
    admin_a = usuario(s, "admin@santarosa.pe", "NEGOCIO")
    admin_b = usuario(s, "admin@donpepe.pe", "NEGOCIO")
    neg_a = negocio(s, admin_a, "Bodega Santa Rosa", "20111111111")
    neg_b = negocio(s, admin_b, "Minimarket Don Pepe", "20222222222")
    u1, u2, u3 = (usuario(s, f"cliente{i}@correo.pe", "CLIENTE") for i in (1, 2, 3))
    multi = usuario(s, "multi@correo.pe", "CLIENTE")
    c_a1 = cliente(s, neg_a, u1, "40000001", "Rosa Quispe")
    c_a2 = cliente(s, neg_a, u2, "40000002", "Luis Ramos")
    c_b1 = cliente(s, neg_b, u3, "40000003", "Ana Torres")
    m_a = cliente(s, neg_a, multi, "40000004", "Eva Multi")
    m_b = cliente(s, neg_b, multi, "40000004", "Eva Multi")
    cliente(s, neg_b, None, "40000005", "Cliente sin cuenta de portal")

    inactivo = usuario(s, "inactivo@santarosa.pe", "NEGOCIO", estado="INACTIVO")
    negocio(s, inactivo, "Negocio de cuenta inactiva", "20333333333")
    admin_neg_inactivo = usuario(s, "admin@cerrado.pe", "NEGOCIO")
    negocio(s, admin_neg_inactivo, "Negocio dado de baja", "20444444444", estado="INACTIVO")
    cli_inactivo = usuario(s, "cliente.inactivo@correo.pe", "CLIENTE")
    cliente(s, neg_a, cli_inactivo, "40000006", "Cliente inactivo", estado="INACTIVO")
    sin_portal = usuario(s, "cliente.sinportal@correo.pe", "CLIENTE")
    ficha = cliente(s, neg_a, sin_portal, "40000007", "Cliente sin portal")
    ficha.acceso_portal = "INACTIVO"
    historico = usuario(s, "admin@doble.pe", "NEGOCIO")
    negocio(s, historico, "Negocio vigente", "20555555555")
    negocio(s, historico, "Negocio anterior dado de baja", "20666666666", estado="INACTIVO")
    s.commit()
    return Escenario(plataforma, admin_a, admin_b, neg_a, neg_b, c_a1, c_a2, c_b1, m_a, m_b,
                     inactivo, admin_neg_inactivo, cli_inactivo, sin_portal, historico)
