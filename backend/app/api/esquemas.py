"""Esquemas de entrada y salida (Pydantic)."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class Esquema(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class EntradaLogin(Esquema):
    email: str = Field(min_length=3, max_length=120, examples=["admin@santarosa.pe"])
    password: str = Field(min_length=1, max_length=128)


class SalidaToken(Esquema):
    access_token: str
    token_type: str = "bearer"
    expira_en: datetime
    rol: str


class NegocioResumen(Esquema):
    id_negocio: int
    nombre_comercial: str
    ruc: str
    rubro: str
    estado: str
    fecha_afiliacion: date
    zona_horaria: str


class ClienteResumen(Esquema):
    id_cliente: int
    id_negocio: int
    nombres: str
    documento_identidad: str
    telefono: str | None
    email: str | None
    estado_cliente: str


class CuentaCliente(Esquema):
    id_cliente: int
    id_negocio: int
    negocio: str
    nombres: str


class SalidaYo(Esquema):
    id_usuario: int
    email: str
    rol: str
    negocio: NegocioResumen | None = None
    cuentas: list[CuentaCliente] = []


class SalidaSalud(Esquema):
    estado: str
    base_datos: str
    version_esquema: str | None
