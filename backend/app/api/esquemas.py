"""Esquemas de entrada y salida (Pydantic).

- Ninguna salida incluye contraseñas, hashes ni tokens (salvo el token de acceso del login).
- Importes y tasas son ``Decimal`` con dígitos y decimales acotados (los de las
  columnas NUMERIC): un valor con decimales de más se rechaza, no se redondea.
  En JSON se devuelven como texto, sin pasar por float.
- ``extra="forbid"``: un campo no previsto (por ejemplo, intentar cambiar el RUC o
  el negocio) se rechaza con 422.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.db.modelos import PERIODOS

Periodo = Literal["DIARIO", "QUINCENAL", "MENSUAL", "BIMESTRAL", "TRIMESTRAL", "CUATRIMESTRAL", "SEMESTRAL", "ANUAL"]
assert set(Periodo.__args__) == set(PERIODOS)  # mismo dominio que la base y el motor

Monto = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]
MontoPositivo = Annotated[Decimal, Field(max_digits=12, decimal_places=2, gt=0)]
TasaPorcentual = Annotated[Decimal, Field(max_digits=12, decimal_places=9, ge=0)]
# AUD-06: los textos obligatorios se recortan antes de validar su longitud: «   » no es un nombre.
Texto = lambda maximo, minimo=1: Annotated[str, StringConstraints(strip_whitespace=True, min_length=minimo,  # noqa: E731
                                                                  max_length=maximo)]


class Esquema(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class EsquemaCambios(Esquema):
    """PATCH: un campo omitido no cambia; ``null`` solo se admite en los campos opcionales del modelo."""

    NO_NULOS: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def _sin_nulos_obligatorios(self):
        nulos = [c for c in self.NO_NULOS if c in self.model_fields_set and getattr(self, c) is None]
        if nulos:
            raise ValueError(f"no se admite null en: {', '.join(nulos)}")
        return self


# ---------------- Autenticación ----------------

class EntradaLogin(Esquema):
    email: str = Field(min_length=3, max_length=120, examples=["admin@santarosa.pe"])
    password: str = Field(min_length=1, max_length=128)
    # Perfil elegido en la pantalla de acceso. Si se envía, debe coincidir con el rol real de la cuenta:
    # el servidor lo comprueba después de validar la contraseña y no emite token si no coincide.
    perfil: Literal["PLATAFORMA", "NEGOCIO", "CLIENTE"] | None = None


class SalidaToken(Esquema):
    access_token: str
    token_type: str = "bearer"
    expira_en: datetime
    rol: str
    debe_cambiar_clave: bool = False


class EntradaCambioClave(Esquema):
    clave_actual: str = Field(min_length=1, max_length=128)
    clave_nueva: str = Field(min_length=10, max_length=128)


class EntradaClave(Esquema):
    password: str = Field(min_length=10, max_length=128, description="Contraseña temporal")


# ---------------- Usuarios ----------------

class NegocioAsociado(Esquema):
    id_negocio: int
    nombre_comercial: str
    estado: str
    relacion: Literal["ADMINISTRADOR", "CLIENTE"]


class SalidaUsuario(Esquema):
    id_usuario: int
    email: str
    rol: str
    estado: str
    fecha_registro: datetime
    debe_cambiar_clave: bool
    # AUD-12: negocios con los que se relaciona la cuenta (solo en el listado de plataforma).
    negocios: list[NegocioAsociado] = []


class EntradaUsuario(Esquema):
    email: Texto(120, 3)
    password: str = Field(min_length=10, max_length=128, description="Contraseña temporal")
    rol: Literal["PLATAFORMA", "NEGOCIO"] = Field(
        description="Las cuentas de cliente se crean desde la ficha del cliente (POST /negocio/clientes/{id}/portal)")


# ---------------- Negocios ----------------

class NegocioResumen(Esquema):
    id_negocio: int
    nombre_comercial: str
    ruc: str
    rubro: str
    estado: str
    fecha_afiliacion: date
    zona_horaria: str


class NegocioDetalle(NegocioResumen):
    id_usuario_admin: int
    representante: str
    fecha_baja: date | None


class EntradaAdministrador(Esquema):
    email: Texto(120, 3)
    password: str = Field(min_length=10, max_length=128, description="Contraseña temporal")


class EntradaNegocio(Esquema):
    nombre_comercial: Texto(100)
    ruc: str = Field(pattern=r"^[0-9]{11}$", description="RUC de 11 dígitos")
    rubro: Texto(80)
    representante: Texto(100)
    zona_horaria: str | None = Field(default=None, max_length=64, examples=["America/Lima"])
    administrador: EntradaAdministrador | None = Field(default=None, description="Cuenta nueva del administrador")
    id_usuario_admin: int | None = Field(default=None, gt=0, description="O una cuenta NEGOCIO existente sin negocio activo")


class EntradaNegocioCambios(EsquemaCambios):
    NO_NULOS = ("nombre_comercial", "rubro", "representante", "zona_horaria")

    nombre_comercial: Texto(100) | None = None
    rubro: Texto(80) | None = None
    representante: Texto(100) | None = None
    zona_horaria: str | None = Field(default=None, max_length=64)


class EntradaCambioAdministrador(Esquema):
    id_usuario_admin: int = Field(gt=0)


# ---------------- Clientes ----------------

class ClienteResumen(Esquema):
    id_cliente: int
    id_negocio: int
    nombres: str
    documento_identidad: str
    telefono: str | None
    email: str | None
    estado_cliente: str
    acceso_portal: str
    id_usuario: int | None = None
    invitacion_pendiente: bool = False


class CarteraMoneda(Esquema):
    moneda: str
    capital_por_cobrar: Decimal
    clientes_con_deuda: int
    obligaciones_vencidas: int
    monto_vencido: Decimal = Field(description="Cuotas vencidas sin la mora, que se liquida al pagar")
    cuotas_proximas: int
    monto_proximo: Decimal
    linea_total: Decimal | None
    linea_disponible: Decimal | None


class CobroProximo(Esquema):
    id_obligacion: int
    id_cliente: int
    cliente: str
    id_venta: int
    numero_cuota: int
    total_cuotas: int
    fecha_vencimiento: date
    monto_total: Decimal
    moneda: str


class VencimientoMes(Esquema):
    moneda: str
    mes: str = Field(description="AAAA-MM del vencimiento")
    monto: Decimal
    cuotas: int


class VencimientoCliente(Esquema):
    moneda: str
    id_cliente: int
    cliente: str
    monto: Decimal
    cuotas: int
    proximo_vencimiento: date


class SalidaResumenNegocio(Esquema):
    """Pantalla de inicio del negocio: cartera por moneda y cobros de los próximos días."""
    fecha: date
    dias_proximos: int
    clientes_total: int
    clientes_activos: int
    ventas_vigentes: int
    ventas_canceladas: int
    carteras: list[CarteraMoneda]
    cobros_proximos: list[CobroProximo]
    vencimientos_por_mes: list[VencimientoMes] = []
    vencimientos_por_cliente: list[VencimientoCliente] = []


class ClientesPorNegocio(Esquema):
    id_negocio: int
    nombre_comercial: str
    rubro: str
    estado: str
    clientes: int
    clientes_activos: int


class SalidaResumenPlataforma(Esquema):
    """AUD-11 (P14): distribución real de clientes por negocio."""
    clientes_total: int
    clientes_por_negocio: list[ClientesPorNegocio]


class SalidaCreditoCliente(Esquema):
    """Resumen de crédito por cliente (misma regla que /clientes/{id}/obligaciones)."""
    id_cliente: int
    moneda: str | None
    limite_credito: Decimal | None
    credito_utilizado: Decimal
    credito_disponible: Decimal | None


class EntradaCliente(Esquema):
    nombres: Texto(120)
    documento_identidad: str = Field(pattern=r"^[A-Za-z0-9]{1,12}$", description="DNI o carné de extranjería")
    telefono: str | None = Field(default=None, pattern=r"^[0-9+()\- ]{6,15}$")
    email: str | None = Field(default=None, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class EntradaClienteCambios(EsquemaCambios):
    NO_NULOS = ("nombres", "documento_identidad")

    nombres: Texto(120) | None = None
    documento_identidad: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{1,12}$")
    telefono: str | None = Field(default=None, pattern=r"^[0-9+()\- ]{6,15}$")
    email: str | None = Field(default=None, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class EntradaPortal(Esquema):
    email: Texto(120, 3)
    password: str | None = Field(default=None, min_length=10, max_length=128,
                                 description="Contraseña temporal; omítala si la cuenta ya existe en otro negocio")


class SalidaPortal(Esquema):
    cliente: ClienteResumen
    cuenta_creada: bool
    invitacion_pendiente: bool = False


class Invitacion(Esquema):
    id_cliente: int
    id_negocio: int
    negocio: str
    nombres: str


class CuentaCliente(Esquema):
    id_cliente: int
    id_negocio: int
    negocio: str
    nombres: str


class SalidaYo(Esquema):
    id_usuario: int
    email: str
    rol: str
    debe_cambiar_clave: bool = False
    negocio: NegocioResumen | None = None
    cuentas: list[CuentaCliente] = []


# ---------------- Condiciones de crédito ----------------

class EntradaTasa(Esquema):
    tipo: Literal["NOMINAL", "EFECTIVA"]
    valor: TasaPorcentual = Field(description="En porcentaje: 28.5 = 28.5 %")
    periodo: Periodo
    capitalizacion: Periodo | None = Field(default=None, description="Obligatoria si la tasa es nominal")


class EntradaCondicion(Esquema):
    moneda: Literal["PEN", "USD"] = "PEN"
    limite_credito: MontoPositivo
    plazo_maximo_meses: int = Field(ge=1, le=36)
    tasa_compensatoria: EntradaTasa
    tasa_moratoria: EntradaTasa
    dia_corte: int = Field(ge=1, le=31)
    hora_corte: time = Field(default=time(23, 59), description="Hora local del negocio, HH:MM")
    dia_pago: int = Field(ge=1, le=31)


class SalidaCondicion(Esquema):
    id_condicion: int
    id_cliente: int
    estado_condicion: str
    fecha_registro: datetime
    fecha_fin_vigencia: datetime | None
    moneda: str
    limite_credito: Decimal
    plazo_maximo_meses: int
    tipo_tasa_compensatoria: str
    valor_tasa_compensatoria: Decimal
    periodo_tasa_compensatoria: str
    frecuencia_capitalizacion: str | None
    tipo_tasa_moratoria: str
    valor_tasa_moratoria: Decimal
    periodo_tasa_moratoria: str
    frecuencia_capitalizacion_moratoria: str | None
    dia_corte: int
    hora_corte: time
    dia_pago: int


# ---------------- Catálogo ----------------

class EntradaProducto(Esquema):
    codigo: Texto(20)
    tipo: Literal["PRODUCTO", "SERVICIO"] = "PRODUCTO"
    descripcion: Texto(150)
    detalle: str | None = Field(default=None, max_length=300)
    proveedor: str | None = Field(default=None, max_length=100)
    marca: str | None = Field(default=None, max_length=80)
    unidad_medida: Texto(40)
    precio_contado: Annotated[Decimal, Field(max_digits=12, decimal_places=2, ge=0)] | None = None
    precio_credito: MontoPositivo
    modalidad_venta: Literal["UNICO", "CUOTAS", "AMBAS"] = "AMBAS"


class EntradaProductoCambios(EsquemaCambios):
    NO_NULOS = ("codigo", "tipo", "descripcion", "unidad_medida", "precio_credito", "modalidad_venta")

    codigo: Texto(20) | None = None
    tipo: Literal["PRODUCTO", "SERVICIO"] | None = None
    descripcion: Texto(150) | None = None
    detalle: str | None = Field(default=None, max_length=300)
    proveedor: str | None = Field(default=None, max_length=100)
    marca: str | None = Field(default=None, max_length=80)
    unidad_medida: Texto(40) | None = None
    precio_contado: Annotated[Decimal, Field(max_digits=12, decimal_places=2, ge=0)] | None = None
    precio_credito: MontoPositivo | None = None
    modalidad_venta: Literal["UNICO", "CUOTAS", "AMBAS"] | None = None


class SalidaProducto(Esquema):
    id_producto: int
    id_negocio: int
    codigo: str
    tipo: str
    descripcion: str
    detalle: str | None
    proveedor: str | None
    marca: str | None
    imagen_url: str | None
    unidad_medida: str
    precio_contado: Decimal | None
    precio_credito: Decimal
    modalidad_venta: str
    estado: str


class SalidaSalud(Esquema):
    estado: str
    base_datos: str
    version_esquema: str | None


# ---------------- Ventas al crédito ----------------

class EntradaItemVenta(Esquema):
    id_producto: int = Field(gt=0, le=2**63 - 1)
    cantidad: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class EntradaVenta(Esquema):
    id_cliente: int = Field(gt=0, le=2**63 - 1)
    items: list[EntradaItemVenta] = Field(min_length=1)
    modalidad: Literal["UNICO", "CUOTAS"]
    numero_cuotas: int | None = Field(default=None, ge=1, le=36)

    @model_validator(mode="after")
    def _items_y_cuotas(self):
        ids = [item.id_producto for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("no se admite id_producto repetido")
        if self.modalidad == "CUOTAS" and self.numero_cuotas is None:
            raise ValueError("la venta en cuotas requiere numero_cuotas")
        if self.modalidad == "UNICO" and self.numero_cuotas not in (None, 1):
            raise ValueError("el pago único solo admite una cuota")
        return self


class SalidaDetalleVenta(Esquema):
    id_producto: int
    cantidad: Decimal
    precio_unitario: Decimal
    subtotal: Decimal


class SalidaObligacionVenta(Esquema):
    numero_cuota: int
    fecha_vencimiento: date
    saldo_inicial: Decimal
    interes_compensatorio: Decimal
    amortizacion: Decimal
    monto_total: Decimal
    saldo_pendiente: Decimal
    estado: str


class SalidaSimulacionVenta(Esquema):
    id_cliente: int
    modalidad_financiamiento: str
    num_cuotas: int
    monto_venta: Decimal
    monto_financiado: Decimal
    tasa_aplicada: Decimal
    dias_gracia: int
    fecha_hora_venta: datetime
    fecha_corte_ciclo: datetime
    fecha_pago_ciclo: date
    detalles: list[SalidaDetalleVenta]
    obligaciones: list[SalidaObligacionVenta]
    credito_utilizado: Decimal
    credito_disponible: Decimal
    moneda: str
    condicion_original: SalidaCondicion


class SalidaVenta(SalidaSimulacionVenta):
    id_venta: int
    estado: str
    repetida: bool


# ---------------- Obligaciones y pagos ----------------

EstadoObligacion = Literal["PENDIENTE", "VENCIDA", "PAGADA"]


class EntradaPago(Esquema):
    monto_entregado: MontoPositivo
    medio_pago: str = Field(default="EFECTIVO", min_length=1, max_length=20, pattern=r"^[A-Z_]+$")


class SalidaPago(Esquema):
    id_pago: int
    id_obligacion: int
    fecha_pago: datetime
    medio_pago: str
    monto_pagado: Decimal
    monto_interes_moratorio: Decimal
    monto_interes_compensatorio: Decimal
    monto_capital: Decimal
    excedente: Decimal


class SalidaObligacion(Esquema):
    id_obligacion: int
    id_venta: int
    tipo_obligacion: str
    numero_cuota: int
    fecha_vencimiento: date
    amortizacion: Decimal
    interes_compensatorio: Decimal
    monto_total: Decimal
    estado: EstadoObligacion
    vencida: bool
    dias_mora: int | None
    interes_moratorio: Decimal | None
    total_exigible: Decimal
    pago: SalidaPago | None


class TotalesObligaciones(Esquema):
    capital: Decimal
    compensatorio: Decimal
    moratorio: Decimal
    total_exigible: Decimal = Field(description="Total pendiente del cronograma, liquidado a la fecha")
    # AUD-14: lo vencido o que vence hoy, separado de las cuotas con vencimiento posterior.
    exigible_a_la_fecha: Decimal = Field(description="Obligaciones vencidas o que vencen hoy, con su mora")
    por_vencer: Decimal = Field(description="Obligaciones con vencimiento posterior a la fecha de liquidación")


class SalidaObligaciones(Esquema):
    id_cliente: int
    id_negocio: int
    nombre_comercial: str
    fecha_liquidacion: date
    obligaciones: list[SalidaObligacion]
    totales: TotalesObligaciones
    credito_utilizado: Decimal
    credito_disponible: Decimal | None
    moneda_cuenta: Literal["PEN", "USD"] | None = Field(description="Moneda de la condición vigente (línea y disponible)")


class SalidaRegistroPago(SalidaPago):
    dias_mora: int
    total_exigible: Decimal
    estado_obligacion: EstadoObligacion
    estado_venta: str
    credito_utilizado: Decimal
    credito_disponible: Decimal | None
    moneda_cuenta: Literal["PEN", "USD"] | None = None


class SalidaHistorialPago(SalidaPago):
    id_venta: int
    numero_cuota: int
    id_negocio: int
    nombre_comercial: str


# ---------------- Cortes y cuenta corriente ----------------

class SalidaCortes(Esquema):
    generados: list[int]
    existentes: int
    sin_deuda: int


class SalidaEstadoCuentaResumen(Esquema):
    id_estado_cuenta: int
    id_negocio: int
    id_cliente: int
    fecha_corte: datetime
    fecha_pago: date
    moneda: Literal["PEN", "USD"] | None
    fecha_generacion: datetime
    total_capital: Decimal
    total_compensatorio: Decimal
    total_moratorio: Decimal
    total_pagar: Decimal


class SalidaEstadoCuentaDetalle(Esquema):
    id_detalle_estado: int
    id_obligacion: int
    id_venta: int
    fecha_compra: datetime
    orden: int
    fecha_vencimiento: date
    capital: Decimal
    interes_compensatorio: Decimal
    dias_mora: int
    interes_moratorio: Decimal
    total: Decimal


class SalidaEstadoCuenta(SalidaEstadoCuentaResumen):
    detalles: list[SalidaEstadoCuentaDetalle]


class SalidaMovimiento(Esquema):
    id_movimiento: int
    id_negocio: int
    id_cliente: int
    fecha: datetime
    tipo_movimiento: Literal["VENTA", "INTERES_COMP", "INTERES_MORA", "PAGO"]
    monto: Decimal
    saldo_resultante: Decimal
    id_venta: int | None
    id_pago: int | None
    moneda: Literal["PEN", "USD"] = Field(description="Moneda de la operación que originó el movimiento")
