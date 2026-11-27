"""Auditoría de operaciones (Tabla 29; decisión 3 de 2B-2).

Qué se audita:
- ALTA, BAJA y MODIFICACION de negocios, usuarios, clientes, condiciones y
  productos, con los valores anteriores y nuevos de cada campo modificado.
- Accesos: LOGIN y LOGIN_FALLIDO; CAMBIO_CLAVE.
- Eventos de seguridad: ACCESO_DENEGADO (perfil insuficiente o intento sobre un
  recurso de otro negocio o de otro cliente).
- No se auditan las consultas GET ordinarias.

Atomicidad: ``registrar`` escribe en la MISMA sesión que la operación, de modo
que la operación y su auditoría se confirman o se revierten juntas. Un rechazo
que debe auditarse usa ``denegar_con_auditoria``: descarta lo pendiente,
confirma solo la auditoría y responde con el error.

Nunca se registran contraseñas, hashes ni tokens.
"""

import enum
from datetime import date, datetime, time
from decimal import Decimal

from fastapi import Request
from sqlalchemy.orm import Session

from app.db.modelos import Auditoria

CAMPOS_SECRETOS = {"password_hash", "password", "clave", "clave_nueva", "clave_actual", "token"}


def _json(valor):
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, enum.Enum):
        return valor.value
    if isinstance(valor, dict):
        return {k: _json(v) for k, v in valor.items() if k not in CAMPOS_SECRETOS}
    if isinstance(valor, (list, tuple)):
        return [_json(v) for v in valor]
    return valor


def ip_de(request: Request | None) -> str | None:
    cliente = getattr(request, "client", None)
    return cliente.host if cliente else None


def registrar(sesion: Session, request: Request | None, id_actor: int | None, accion: str, entidad: str,
              id_registro: int | None = None, id_negocio: int | None = None, detalle: dict | None = None) -> None:
    sesion.add(Auditoria(id_usuario=id_actor, id_negocio=id_negocio, entidad=entidad, id_registro=id_registro,
                         accion=accion, detalle=_json(detalle or {}), ip=ip_de(request)))


def aplicar_cambios(objeto, datos: dict) -> dict:
    """Asigna ``datos`` a ``objeto`` y devuelve ``{campo: {"antes": x, "despues": y}}`` de lo que cambió."""
    cambios = {}
    for campo, nuevo in datos.items():
        anterior = getattr(objeto, campo)
        if anterior != nuevo:
            setattr(objeto, campo, nuevo)
            if campo not in CAMPOS_SECRETOS:
                cambios[campo] = {"antes": anterior, "despues": nuevo}
    return cambios


def rechazo_auditado(sesion: Session, request: Request | None, id_actor: int | None, id_negocio: int | None,
                     motivo: str, detalle: dict, error: Exception):
    """Descarta lo pendiente, registra ACCESO_DENEGADO en su propia transacción y lanza ``error``.

    Se usa para rechazos de seguridad: perfil insuficiente, recurso de otro negocio o
    cliente, operaciones sobre cuentas no permitidas y uso de tokens revocados.
    """
    sesion.rollback()
    registrar(sesion, request, id_actor, "ACCESO_DENEGADO", "seguridad", id_negocio=id_negocio,
              detalle={"motivo": motivo, **detalle})
    sesion.commit()
    raise error


def denegar_con_auditoria(sesion: Session, request: Request, contexto, motivo: str, detalle: dict,
                          error: Exception):
    """Atajo de ``rechazo_auditado`` con el actor y el negocio del contexto autenticado."""
    rechazo_auditado(sesion, request, contexto.usuario.id_usuario, contexto.id_negocio, motivo, detalle, error)


def al_confirmar(sesion: Session, tarea) -> None:
    """Ejecuta ``tarea`` solo si la transacción de la petición se confirma (p. ej. borrar un archivo antiguo)."""
    sesion.info.setdefault("tras_commit", []).append(tarea)


def al_revertir(sesion: Session, tarea) -> None:
    """Ejecuta ``tarea`` si la transacción se revierte (p. ej. borrar un archivo recién escrito)."""
    sesion.info.setdefault("tras_rollback", []).append(tarea)
