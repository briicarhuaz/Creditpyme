"""Utilidades para las pruebas de la API de gestión (2B-2)."""

from sqlalchemy import func, select

from app.db.modelos import Auditoria

from .api_datos import CLAVE

CLAVE_NUEVA = "Clave-definitiva-2026"
TEMPORAL = "Temporal-de-prueba-1"


def cabecera(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def iniciar(entorno_api, email: str, clave: str = CLAVE) -> dict:
    r = entorno_api.http.post("/auth/login", json={"email": email, "password": clave})
    assert r.status_code == 200, r.text
    return cabecera(r.json()["access_token"])


def activar_cuenta(entorno_api, email: str, temporal: str = TEMPORAL, nueva: str = CLAVE_NUEVA) -> dict:
    """Primer acceso de una cuenta creada con contraseña temporal: la cambia y devuelve el token nuevo."""
    h = iniciar(entorno_api, email, temporal)
    r = entorno_api.http.post("/auth/cambiar-clave", headers=h, json={"clave_actual": temporal, "clave_nueva": nueva})
    assert r.status_code == 200, r.text
    return cabecera(r.json()["access_token"])


def auditoria(entorno_api, **filtros) -> list[Auditoria]:
    s = entorno_api.sesion
    s.expire_all()
    consulta = select(Auditoria).order_by(Auditoria.id_auditoria)
    for campo, valor in filtros.items():
        consulta = consulta.where(getattr(Auditoria, campo) == valor)
    return list(s.scalars(consulta))


def ultimo_id_auditoria(entorno_api) -> int:
    """Marca para filtrar la auditoría de UNA prueba: hay pruebas con commits reales que dejan registros
    en la base de pruebas, y la auditoría es inalterable (no se puede limpiar)."""
    return entorno_api.sesion.scalar(select(func.coalesce(func.max(Auditoria.id_auditoria), 0)))


def sin_secretos(texto: str) -> bool:
    bajo = texto.lower()
    return "$argon2" not in bajo and "password_hash" not in bajo and CLAVE.lower() not in bajo
