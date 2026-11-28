"""Modelos de persistencia de CreditPyme (SQLAlchemy 2).

Base: DDL y diccionario de datos del Hito 1 (Anexo 13 y Tablas 24-35). Las
diferencias con ese DDL están documentadas en ``database/README.md`` y en los
comentarios marcados con «Corrección» (regla del diccionario o del enunciado que
el DDL no aplicaba), «Extensión» (columna o tabla nueva con su justificación) o
«Decisión técnica».

Aislamiento por negocio (Decisión técnica, enunciado: «múltiples tiendas ...
en la misma plataforma»): toda tabla transaccional lleva ``id_negocio`` y se
enlaza con su padre mediante claves foráneas compuestas ``(id_negocio, id_x)``.
Así la base de datos impide, por ejemplo, vender un producto de otro negocio o
registrar el pago de una obligación ajena. La cadena de deuda del cliente
(venta -> obligación -> pago, movimientos y detalle del listado) usa además
``id_cliente`` en la clave compuesta ``(id_negocio, id_cliente, id_x)``: una
obligación, un pago o un movimiento no pueden atribuirse a otro cliente del
mismo negocio.

P y P′: ``venta.monto_venta`` es el importe inicial P (6.3.1) y
``venta.monto_financiado`` es el capital P′ tras la gracia capitalizada (6.3.7);
en pago único P′ = P (7.11). La base de datos no decide contra cuál de los dos
se valida el límite de crédito: esa regla es del servicio de ventas.

Ninguna clave foránea borra en cascada: los registros financieros no se eliminan
(las bajas son cambios de estado).
"""

from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.finanzas.periodos import Periodo
from app.finanzas.tasas import TipoTasa
from app.finanzas.validaciones import MONEDAS, PLAZO_MAXIMO_PERMITIDO, Modalidad, ModalidadProducto

from .base import CANTIDAD, INSTANTE, MONTO, TASA_PORCENTUAL, Base, clave_primaria

ROLES = ("PLATAFORMA", "NEGOCIO", "CLIENTE")
ESTADOS_ACTIVO = ("ACTIVO", "INACTIVO")
ESTADOS_CONDICION = ("ACTIVA", "HISTORICA")
ESTADOS_PORTAL = ("ACTIVO", "INACTIVO")
TIPOS_ITEM = ("PRODUCTO", "SERVICIO")
ESTADOS_VENTA = ("VIGENTE", "CANCELADA", "RECHAZADA")
TIPOS_OBLIGACION = ("CUOTA", "UNICO")
ESTADOS_OBLIGACION = ("PENDIENTE", "PAGADA", "VENCIDA")
TIPOS_MOVIMIENTO = ("VENTA", "INTERES_COMP", "INTERES_MORA", "PAGO")
# DDL del Hito 1 + LOGIN_FALLIDO (Extensión: «registrar todas las operaciones» incluye los accesos rechazados).
ACCIONES_AUDITORIA = (
    "ALTA", "BAJA", "MODIFICACION", "LOGIN", "LOGIN_FALLIDO", "VENTA", "VENTA_RECHAZADA",
    "PAGO", "PAGO_RECHAZADO", "CORTE",
    # Fase 2B-2 (migración 0002): eventos de seguridad.
    "CAMBIO_CLAVE", "ACCESO_DENEGADO",
)
PERIODOS = tuple(p.value for p in Periodo)
TIPOS_TASA = tuple(t.value for t in TipoTasa)
MODALIDADES_VENTA = tuple(m.value for m in Modalidad)
MODALIDADES_PRODUCTO = tuple(m.value for m in ModalidadProducto)


def en(columna: str, valores: tuple[str, ...]) -> str:
    """Expresión SQL ``columna IN ('A', 'B', ...)``."""
    lista = ", ".join(f"'{v}'" for v in valores)
    return f"{columna} IN ({lista})"


def ck(expresion: str, nombre: str) -> CheckConstraint:
    return CheckConstraint(expresion, name=nombre)


# ---------------------------------------------------------------------------
# Seguridad y plataforma
# ---------------------------------------------------------------------------


class Usuario(Base):
    """Cuentas de acceso de los tres perfiles (Tabla 24)."""

    __tablename__ = "usuario"
    __table_args__ = (
        ck(en("rol", ROLES), "rol"),
        ck(en("estado", ESTADOS_ACTIVO), "estado"),
        # Corrección: el diccionario exige «formato de correo».
        ck(r"email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'", "email_formato"),
        # Decisión técnica: el correo es único sin distinguir mayúsculas.
        Index("ux_usuario_email_minusculas", func.lower(text("email")), unique=True),
        ck("version_credenciales >= 0", "version_credenciales"),
        {"comment": "Cuentas de acceso: administrador de plataforma, de negocio y cliente"},
    )

    id_usuario: Mapped[int] = clave_primaria()
    email: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255), comment="Hash de la contraseña (nunca la contraseña)")
    rol: Mapped[str] = mapped_column(String(20))
    fecha_registro: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())
    estado: Mapped[str] = mapped_column(String(10), server_default="ACTIVO")
    # Extensión 0002: cada cambio de contraseña, desactivación, reactivación o cambio de negocio la incrementa;
    # el token lleva la versión vigente al emitirse y deja de valer cuando cambia (decisión 4 de 2B-2).
    version_credenciales: Mapped[int] = mapped_column(
        Integer, server_default="0", comment="Versión de credenciales; invalida los tokens anteriores"
    )
    # Extensión 0002: contraseña temporal asignada por un administrador (prototipo: «Contraseña temporal»).
    debe_cambiar_clave: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), comment="La contraseña es temporal y debe cambiarse"
    )


class Negocio(Base):
    """Establecimientos afiliados (Tabla 25)."""

    __tablename__ = "negocio"
    __table_args__ = (
        UniqueConstraint("ruc"),
        ck(en("estado", ESTADOS_ACTIVO), "estado"),
        ck("ruc ~ '^[0-9]{11}$'", "ruc_formato"),  # Corrección: regla del diccionario
        ck("fecha_baja IS NULL OR fecha_baja >= fecha_afiliacion", "fecha_baja"),  # Corrección
        # Decisión 1 de 2B-2 (migración 0002): un administrador gestiona un único negocio ACTIVO.
        # Es parcial: los negocios dados de baja conservan su administrador histórico.
        Index("ux_negocio_admin_activo", "id_usuario_admin", unique=True,
              postgresql_where=text("estado = 'ACTIVO'")),
        {"comment": "Establecimientos afiliados a la plataforma"},
    )

    id_negocio: Mapped[int] = clave_primaria()
    id_usuario_admin: Mapped[int] = mapped_column(BigInteger, ForeignKey("usuario.id_usuario"), index=True)
    nombre_comercial: Mapped[str] = mapped_column(String(100))
    ruc: Mapped[str] = mapped_column(String(11))
    rubro: Mapped[str] = mapped_column(String(80))
    representante: Mapped[str] = mapped_column(String(100))
    estado: Mapped[str] = mapped_column(String(10), server_default="ACTIVO")
    # Corrección (auditoría A5): CURRENT_DATE daría la fecha de UTC (las conexiones usan UTC);
    # el valor por defecto es la fecha de calendario de Lima, la zona por defecto del negocio.
    # Para negocios de otra zona, el servicio debe enviar la fecha local explícitamente.
    fecha_afiliacion: Mapped[date] = mapped_column(
        Date, server_default=text("((now() AT TIME ZONE 'America/Lima'))::date")
    )
    fecha_baja: Mapped[date | None] = mapped_column(Date)
    # Extensión: zona horaria IANA del negocio, para convertir los instantes UTC a la hora
    # local con la que se compara la hora de corte (7.8).
    zona_horaria: Mapped[str] = mapped_column(
        String(64), server_default="America/Lima", comment="Zona horaria IANA del negocio"
    )
    # Extensión 0002: momento desde el que vale el acceso al negocio. Al reactivarlo se actualiza y los
    # tokens emitidos antes dejan de dar acceso a ESTE negocio, sin cerrar las sesiones de sus clientes
    # en otros negocios (auditoría A1 de 2B-2).
    vigente_desde: Mapped[datetime] = mapped_column(
        INSTANTE, server_default=func.now(), comment="Los tokens emitidos antes no acceden a este negocio"
    )

    administrador: Mapped[Usuario] = relationship()

    @validates("zona_horaria")
    def _validar_zona(self, _clave: str, zona: str) -> str:
        try:
            ZoneInfo(zona)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"zona horaria IANA no válida: {zona!r}") from exc
        return zona


# ---------------------------------------------------------------------------
# Clientes, condiciones de crédito y catálogo
# ---------------------------------------------------------------------------


class Cliente(Base):
    """Clientes de cada negocio (Tabla 26)."""

    __tablename__ = "cliente"
    __table_args__ = (
        UniqueConstraint("id_negocio", "documento_identidad"),
        UniqueConstraint("id_negocio", "id_cliente"),  # destino de las FK compuestas
        UniqueConstraint("id_negocio", "id_usuario"),  # Decisión técnica: una cuenta por cliente en cada negocio
        ck(en("estado_cliente", ESTADOS_ACTIVO), "estado_cliente"),
        ck(en("acceso_portal", ESTADOS_PORTAL), "acceso_portal"),
        # Extensión 0002: una ficha tiene cuenta vinculada o una invitación pendiente, nunca ambas.
        ck("id_usuario IS NULL OR id_usuario_invitado IS NULL", "vinculo_o_invitacion"),
        UniqueConstraint("id_negocio", "id_usuario_invitado"),
        {"comment": "Clientes de cada negocio"},
    )

    id_cliente: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger, ForeignKey("negocio.id_negocio"), index=True)
    id_usuario: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("usuario.id_usuario"), index=True)
    nombres: Mapped[str] = mapped_column(String(120))
    documento_identidad: Mapped[str] = mapped_column(String(12))
    telefono: Mapped[str | None] = mapped_column(String(15))
    email: Mapped[str | None] = mapped_column(String(120))
    # Diccionario: «Habilitado para comprar al crédito». Un cliente INACTIVO no compra, pero conserva
    # sus obligaciones y puede consultarlas (decisión 2 de 2B-2).
    estado_cliente: Mapped[str] = mapped_column(String(10), server_default="ACTIVO")
    # Extensión 0002: acceso al portal de ESTA ficha, controlado por su negocio. Es independiente de
    # usuario.estado porque una misma persona puede ser cliente de varios negocios.
    acceso_portal: Mapped[str] = mapped_column(
        String(10), server_default="ACTIVO", comment="Acceso al portal del cliente para esta ficha"
    )
    # Extensión 0002: al restituir el acceso a esta ficha, los tokens emitidos antes no la ven (A1).
    portal_vigente_desde: Mapped[datetime] = mapped_column(
        INSTANTE, server_default=func.now(), comment="Los tokens emitidos antes no acceden a esta ficha"
    )
    # Extensión 0002: invitación a una cuenta de cliente existente; el titular debe aceptarla (A1).
    id_usuario_invitado: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("usuario.id_usuario"), index=True,
        comment="Cuenta invitada a vincularse; se vincula solo si su titular acepta",
    )

    negocio: Mapped[Negocio] = relationship()
    condiciones: Mapped[list["CondicionCredito"]] = relationship(back_populates="cliente")

    @property
    def invitacion_pendiente(self) -> bool:
        return self.id_usuario_invitado is not None


class CondicionCredito(Base):
    """Condición de crédito con histórico; una sola ACTIVA por cliente (Tabla 27).

    Las tasas se guardan en porcentaje (Decisión técnica, ver ``base.py``).
    """

    __tablename__ = "condicion_credito"
    __table_args__ = (
        UniqueConstraint("id_cliente", "id_condicion"),  # destino de la FK compuesta de venta
        ck(en("moneda", MONEDAS), "moneda"),
        ck("limite_credito > 0", "limite_credito"),
        ck(f"plazo_maximo_meses BETWEEN 1 AND {PLAZO_MAXIMO_PERMITIDO}", "plazo_maximo"),
        ck(en("tipo_tasa_compensatoria", TIPOS_TASA), "tipo_tasa_comp"),
        ck("valor_tasa_compensatoria >= 0", "valor_tasa_comp"),
        ck(en("periodo_tasa_compensatoria", PERIODOS), "periodo_tasa_comp"),  # Corrección: dominio de 7.1
        ck(f"frecuencia_capitalizacion IS NULL OR {en('frecuencia_capitalizacion', PERIODOS)}", "frecuencia_cap"),
        # Corrección: el diccionario declara la capitalización «obligatoria si la tasa es nominal».
        ck("tipo_tasa_compensatoria = 'EFECTIVA' OR frecuencia_capitalizacion IS NOT NULL", "nominal_con_cap"),
        ck(en("tipo_tasa_moratoria", TIPOS_TASA), "tipo_tasa_mora"),
        ck("valor_tasa_moratoria >= 0", "valor_tasa_mora"),
        ck(en("periodo_tasa_moratoria", PERIODOS), "periodo_tasa_mora"),
        ck(
            f"frecuencia_capitalizacion_moratoria IS NULL OR {en('frecuencia_capitalizacion_moratoria', PERIODOS)}",
            "frecuencia_cap_mora",
        ),
        ck("tipo_tasa_moratoria = 'EFECTIVA' OR frecuencia_capitalizacion_moratoria IS NOT NULL", "nominal_mora_con_cap"),
        ck("dia_corte BETWEEN 1 AND 31", "dia_corte"),
        ck("dia_pago BETWEEN 1 AND 31", "dia_pago"),
        ck(en("estado_condicion", ESTADOS_CONDICION), "estado_condicion"),
        Index(
            "ux_condicion_activa", "id_cliente", unique=True,
            postgresql_where=text("estado_condicion = 'ACTIVA'"),
        ),
        # Extensión 0002: una condición HISTORICA tiene fin de vigencia; la ACTIVA no.
        ck("(estado_condicion = 'ACTIVA') = (fecha_fin_vigencia IS NULL)", "vigencia_coherente"),
        ck("fecha_fin_vigencia IS NULL OR fecha_fin_vigencia >= fecha_registro", "fin_posterior"),
        {"comment": "Condiciones de crédito por cliente; tasas en porcentaje. Inmutables (trigger)"},
    )

    id_condicion: Mapped[int] = clave_primaria()
    id_cliente: Mapped[int] = mapped_column(BigInteger, ForeignKey("cliente.id_cliente"))
    moneda: Mapped[str] = mapped_column(String(3), server_default="PEN")
    limite_credito: Mapped[Decimal] = mapped_column(MONTO)
    plazo_maximo_meses: Mapped[int] = mapped_column(SmallInteger)
    tipo_tasa_compensatoria: Mapped[str] = mapped_column(String(8))
    valor_tasa_compensatoria: Mapped[Decimal] = mapped_column(TASA_PORCENTUAL, comment="Tasa en porcentaje: 28.5 = 28.5 %")
    periodo_tasa_compensatoria: Mapped[str] = mapped_column(String(13))
    frecuencia_capitalizacion: Mapped[str | None] = mapped_column(String(13))
    tipo_tasa_moratoria: Mapped[str] = mapped_column(String(8))
    valor_tasa_moratoria: Mapped[Decimal] = mapped_column(TASA_PORCENTUAL, comment="Tasa en porcentaje")
    periodo_tasa_moratoria: Mapped[str] = mapped_column(String(13))
    frecuencia_capitalizacion_moratoria: Mapped[str | None] = mapped_column(String(13))
    dia_corte: Mapped[int] = mapped_column(SmallInteger)
    hora_corte: Mapped[time] = mapped_column(Time, server_default=text("'23:59'"), comment="Hora local del negocio")
    # El diccionario lo describe como «día de pago del mes siguiente», pero 7.8 fija la regla:
    # mismo mes del corte si dia_pago > dia_corte; mes siguiente en otro caso.
    dia_pago: Mapped[int] = mapped_column(SmallInteger, comment="Día de pago; el mes lo determina la regla 7.8")
    estado_condicion: Mapped[str] = mapped_column(String(10), server_default="ACTIVA")
    # Extensión: momento de registro (inicio de vigencia), para ordenar el histórico de condiciones.
    fecha_registro: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())
    # Extensión 0002: fin de vigencia. Modificar una condición = crear una nueva y cerrar esta.
    fecha_fin_vigencia: Mapped[datetime | None] = mapped_column(INSTANTE, comment="Fin de vigencia (si es HISTORICA)")

    cliente: Mapped[Cliente] = relationship(back_populates="condiciones")


class Producto(Base):
    """Catálogo de productos y servicios (Tabla 28)."""

    __tablename__ = "producto"
    __table_args__ = (
        UniqueConstraint("id_negocio", "codigo"),
        UniqueConstraint("id_negocio", "id_producto"),  # destino de la FK compuesta de detalle_venta
        ck(en("tipo", TIPOS_ITEM), "tipo"),
        ck("precio_contado IS NULL OR precio_contado >= 0", "precio_contado"),
        ck("precio_credito > 0", "precio_credito"),
        ck(en("modalidad_venta", MODALIDADES_PRODUCTO), "modalidad_venta"),
        ck(en("estado", ESTADOS_ACTIVO), "estado"),
        {"comment": "Catálogo de productos y servicios del negocio"},
    )

    id_producto: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger, ForeignKey("negocio.id_negocio"), index=True)
    codigo: Mapped[str] = mapped_column(String(20))
    tipo: Mapped[str] = mapped_column(String(10), server_default="PRODUCTO")
    descripcion: Mapped[str] = mapped_column(String(150))
    # Extensión 0002: «Descripción completa» del prototipo aprobado (enunciado: identificarlo de forma completa).
    detalle: Mapped[str | None] = mapped_column(String(300), comment="Descripción completa")
    proveedor: Mapped[str | None] = mapped_column(String(100))
    marca: Mapped[str | None] = mapped_column(String(80))
    imagen_url: Mapped[str | None] = mapped_column(String(255))
    unidad_medida: Mapped[str] = mapped_column(String(40))
    precio_contado: Mapped[Decimal | None] = mapped_column(MONTO)
    precio_credito: Mapped[Decimal] = mapped_column(MONTO)
    modalidad_venta: Mapped[str] = mapped_column(String(10), server_default="AMBAS")
    estado: Mapped[str] = mapped_column(String(10), server_default="ACTIVO")


class MedioImagen(Base):
    """Extensión 0006: bytes de las imágenes del catálogo cuando el servidor no tiene disco persistente.

    Justificación: en un alojamiento gratuito con disco efímero (Render Free) las imágenes
    guardadas en disco se pierden al reiniciar. ``producto.imagen_url`` sigue siendo la
    referencia pública; esta tabla solo guarda el contenido, con el nombre aleatorio que
    genera el sistema (``<32 hex>.<ext>``).
    """

    __tablename__ = "medio_imagen"
    __table_args__ = (
        ck(r"nombre ~ '^[0-9a-f]{32}\.(png|jpg|webp)$'", "nombre"),
        ck("bytes > 0 AND bytes <= 2097152", "bytes"),
        ck("octet_length(contenido) = bytes", "bytes_cuadran"),
        {"comment": "Imágenes del catálogo guardadas en la base (extensión del Hito 2)"},
    )

    nombre: Mapped[str] = mapped_column(String(40), primary_key=True)
    contenido: Mapped[bytes] = mapped_column(LargeBinary)
    bytes: Mapped[int] = mapped_column(Integer)
    creado_en: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())


# ---------------------------------------------------------------------------
# Ventas, obligaciones y pagos
# ---------------------------------------------------------------------------


class Venta(Base):
    """Operaciones de venta al crédito (Tabla 30)."""

    __tablename__ = "venta"
    __table_args__ = (
        UniqueConstraint("id_negocio", "clave_idempotencia"),
        UniqueConstraint("id_negocio", "id_venta"),
        UniqueConstraint("id_negocio", "id_cliente", "id_venta"),  # destino de la cadena de deuda del cliente
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente"], ["cliente.id_negocio", "cliente.id_cliente"], name="fk_venta_cliente_negocio"
        ),
        # La condición usada debe ser del mismo cliente.
        ForeignKeyConstraint(
            ["id_cliente", "id_condicion"], ["condicion_credito.id_cliente", "condicion_credito.id_condicion"],
            name="fk_venta_condicion_cliente",
        ),
        ck(en("modalidad_financiamiento", MODALIDADES_VENTA), "modalidad"),
        ck("num_cuotas >= 1", "num_cuotas"),
        ck("modalidad_financiamiento = 'CUOTAS' OR num_cuotas = 1", "unico_una_cuota"),
        ck("dias_gracia IS NULL OR dias_gracia >= 0", "dias_gracia"),
        ck("monto_venta > 0", "monto_venta"),
        ck("monto_financiado > 0", "monto_financiado"),
        # Invariantes de 6.3.7 y 7.11 con tasas >= 0: P' >= P, y P' = P en pago único.
        ck("monto_financiado >= monto_venta", "financiado_no_menor"),
        ck("modalidad_financiamiento = 'CUOTAS' OR monto_financiado = monto_venta", "unico_sin_gracia"),
        ck("tasa_aplicada >= 0", "tasa_aplicada"),
        ck(en("estado", ESTADOS_VENTA), "estado"),
        Index("ix_venta_negocio_cliente_fecha", "id_negocio", "id_cliente", "fecha_hora_venta"),
        {"comment": "Ventas al crédito; monto_venta = P y monto_financiado = P'"},
    )

    id_venta: Mapped[int] = clave_primaria()
    clave_idempotencia: Mapped[str | None] = mapped_column(String(64))
    huella_solicitud: Mapped[str | None] = mapped_column(CHAR(64))
    id_negocio: Mapped[int] = mapped_column(BigInteger, ForeignKey("negocio.id_negocio"))
    id_cliente: Mapped[int] = mapped_column(BigInteger)
    id_condicion: Mapped[int] = mapped_column(BigInteger, index=True)
    fecha_hora_venta: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())
    modalidad_financiamiento: Mapped[str] = mapped_column(String(10))
    num_cuotas: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    dias_gracia: Mapped[int | None] = mapped_column(
        SmallInteger, comment="Días de gracia (cuotas) o de financiamiento (pago único), 30/360"
    )
    monto_venta: Mapped[Decimal] = mapped_column(MONTO, comment="P: suma de precio de crédito x cantidad (6.3.1)")
    monto_financiado: Mapped[Decimal] = mapped_column(MONTO, comment="P': capital tras la gracia capitalizada (6.3.7)")
    tasa_aplicada: Mapped[Decimal] = mapped_column(
        TASA_PORCENTUAL, comment="Tasa efectiva del período de cuota (o del plazo, si es pago único), en porcentaje"
    )
    # Corrección: el corte incluye la hora (7.8); el DDL lo guardaba como DATE.
    fecha_corte_ciclo: Mapped[datetime] = mapped_column(INSTANTE, comment="Instante de corte del ciclo asignado")
    fecha_pago_ciclo: Mapped[date] = mapped_column(Date, comment="Fecha de pago del ciclo asignado")
    estado: Mapped[str] = mapped_column(String(12), server_default="VIGENTE")

    cliente: Mapped[Cliente] = relationship(foreign_keys=[id_cliente], primaryjoin="Venta.id_cliente == Cliente.id_cliente", viewonly=True)
    detalles: Mapped[list["DetalleVenta"]] = relationship(back_populates="venta", order_by="DetalleVenta.id_detalle")
    obligaciones: Mapped[list["ObligacionPago"]] = relationship(back_populates="venta", order_by="ObligacionPago.numero_cuota")


class DetalleVenta(Base):
    """Productos o servicios de cada venta (Tabla 31)."""

    __tablename__ = "detalle_venta"
    __table_args__ = (
        ForeignKeyConstraint(["id_negocio", "id_venta"], ["venta.id_negocio", "venta.id_venta"], name="fk_detalle_venta_venta_negocio"),
        ForeignKeyConstraint(
            ["id_negocio", "id_producto"], ["producto.id_negocio", "producto.id_producto"], name="fk_detalle_venta_producto_negocio"
        ),
        ck("cantidad > 0", "cantidad"),
        ck("precio_unitario > 0", "precio_unitario"),
        # Corrección: el diccionario declara subtotal = cantidad x precio_unitario. Se redondea a 2
        # decimales por línea, como el motor (6.3.1); round() de PostgreSQL redondea medio hacia arriba.
        ck("subtotal = round(cantidad * precio_unitario, 2)", "subtotal"),
        {"comment": "Detalle de productos o servicios de cada venta"},
    )

    id_detalle: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger)
    id_venta: Mapped[int] = mapped_column(BigInteger, index=True)
    id_producto: Mapped[int] = mapped_column(BigInteger, index=True)
    cantidad: Mapped[Decimal] = mapped_column(CANTIDAD)
    precio_unitario: Mapped[Decimal] = mapped_column(MONTO, comment="Precio de crédito al momento de la venta")
    subtotal: Mapped[Decimal] = mapped_column(MONTO)

    venta: Mapped[Venta] = relationship(
        back_populates="detalles", foreign_keys=[id_venta], primaryjoin="DetalleVenta.id_venta == Venta.id_venta"
    )


class ObligacionPago(Base):
    """Cuotas o pago único de cada venta (Tabla 32)."""

    __tablename__ = "obligacion_pago"
    __table_args__ = (
        UniqueConstraint("id_negocio", "id_cliente", "id_obligacion"),
        UniqueConstraint("id_venta", "numero_cuota"),  # Corrección: una fila por número de cuota
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente", "id_venta"], ["venta.id_negocio", "venta.id_cliente", "venta.id_venta"],
            name="fk_obligacion_venta_cliente",
        ),
        ck(en("tipo_obligacion", TIPOS_OBLIGACION), "tipo"),
        ck("numero_cuota >= 1", "numero_cuota"),
        ck("tipo_obligacion = 'CUOTA' OR numero_cuota = 1", "unico_numero_1"),
        ck("saldo_inicial >= 0", "saldo_inicial"),
        ck("interes_compensatorio >= 0", "interes_comp"),
        ck("amortizacion >= 0", "amortizacion"),
        ck("saldo_pendiente >= 0", "saldo_pendiente"),
        # Correcciones del diccionario (6.3.10-6.3.11): cuota = A + I; saldo final = saldo inicial - A.
        ck("monto_total = amortizacion + interes_compensatorio", "monto_total"),
        ck("saldo_pendiente = saldo_inicial - amortizacion", "saldo_cuadra"),
        ck("dias_mora IS NULL OR dias_mora >= 0", "dias_mora"),
        ck("interes_moratorio IS NULL OR interes_moratorio >= 0", "interes_mora"),
        ck("(dias_mora IS NULL) = (interes_moratorio IS NULL)", "mora_completa"),
        ck(en("estado", ESTADOS_OBLIGACION), "estado"),
        # Búsqueda de obligaciones por vencer o vencidas en cada corte.
        Index("ix_obligacion_negocio_estado_venc", "id_negocio", "estado", "fecha_vencimiento"),
        {"comment": "Cuotas del cronograma o pago único de cada venta"},
    )

    id_obligacion: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger)
    id_cliente: Mapped[int] = mapped_column(BigInteger, comment="Deudor; igual al cliente de la venta (FK compuesta)")
    id_venta: Mapped[int] = mapped_column(BigInteger)
    tipo_obligacion: Mapped[str] = mapped_column(String(8))
    numero_cuota: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    fecha_vencimiento: Mapped[date] = mapped_column(Date)
    saldo_inicial: Mapped[Decimal] = mapped_column(MONTO)
    interes_compensatorio: Mapped[Decimal] = mapped_column(MONTO)
    amortizacion: Mapped[Decimal] = mapped_column(MONTO, comment="Capital exigible: A_k o el capital total del pago único")
    monto_total: Mapped[Decimal] = mapped_column(MONTO)
    saldo_pendiente: Mapped[Decimal] = mapped_column(MONTO)
    dias_mora: Mapped[int | None] = mapped_column(SmallInteger, comment="Días de mora al pagar (30/360)")
    interes_moratorio: Mapped[Decimal | None] = mapped_column(MONTO)
    estado: Mapped[str] = mapped_column(String(10), server_default="PENDIENTE")

    venta: Mapped[Venta] = relationship(
        back_populates="obligaciones", foreign_keys=[id_venta], primaryjoin="ObligacionPago.id_venta == Venta.id_venta"
    )
    pago: Mapped["Pago | None"] = relationship(
        back_populates="obligacion", uselist=False,
        foreign_keys="Pago.id_obligacion", primaryjoin="Pago.id_obligacion == ObligacionPago.id_obligacion",
    )


class Pago(Base):
    """Pago total de una obligación; no se admiten pagos parciales (Tabla 33)."""

    __tablename__ = "pago"
    __table_args__ = (
        UniqueConstraint("id_obligacion"),  # un pago por obligación
        UniqueConstraint("id_negocio", "id_cliente", "id_pago"),
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente", "id_obligacion"],
            ["obligacion_pago.id_negocio", "obligacion_pago.id_cliente", "obligacion_pago.id_obligacion"],
            name="fk_pago_obligacion_cliente",
        ),
        ck("monto_pagado > 0", "monto_pagado"),
        ck("monto_interes_moratorio >= 0", "interes_mora"),
        ck("monto_interes_compensatorio >= 0", "interes_comp"),
        ck("monto_capital >= 0", "capital"),
        ck("excedente >= 0", "excedente"),
        # Corrección: lo entregado es exactamente lo imputado (mora, compensatorio, capital) más el vuelto.
        ck(
            "monto_pagado = monto_interes_moratorio + monto_interes_compensatorio + monto_capital + excedente",
            "imputacion_cuadra",
        ),
        {"comment": "Pagos totales; imputación mora -> compensatorio -> capital"},
    )

    id_pago: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger)
    id_cliente: Mapped[int] = mapped_column(BigInteger, comment="Pagador; igual al deudor de la obligación (FK compuesta)")
    id_obligacion: Mapped[int] = mapped_column(BigInteger)
    fecha_pago: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())
    medio_pago: Mapped[str] = mapped_column(String(20), server_default="EFECTIVO")
    monto_pagado: Mapped[Decimal] = mapped_column(MONTO)
    monto_interes_moratorio: Mapped[Decimal] = mapped_column(MONTO, server_default="0")
    monto_interes_compensatorio: Mapped[Decimal] = mapped_column(MONTO)
    monto_capital: Mapped[Decimal] = mapped_column(MONTO)
    excedente: Mapped[Decimal] = mapped_column(MONTO, server_default="0")

    obligacion: Mapped[ObligacionPago] = relationship(
        back_populates="pago", foreign_keys=[id_obligacion],
        primaryjoin="Pago.id_obligacion == ObligacionPago.id_obligacion",
    )


# ---------------------------------------------------------------------------
# Cuenta corriente, listados de pago y auditoría
# ---------------------------------------------------------------------------


class MovimientoCuenta(Base):
    """Cuenta corriente: cargos y abonos del cliente (Tabla 34)."""

    __tablename__ = "movimiento_cuenta"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente"], ["cliente.id_negocio", "cliente.id_cliente"], name="fk_movimiento_cliente_negocio"
        ),
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente", "id_venta"], ["venta.id_negocio", "venta.id_cliente", "venta.id_venta"],
            name="fk_movimiento_venta_cliente",
        ),
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente", "id_pago"], ["pago.id_negocio", "pago.id_cliente", "pago.id_pago"],
            name="fk_movimiento_pago_cliente",
        ),
        ck(en("tipo_movimiento", TIPOS_MOVIMIENTO), "tipo"),
        ck("monto > 0", "monto"),
        # Corrección: un abono referencia solo su pago (la venta se obtiene por pago -> obligación -> venta,
        # sin posibilidad de contradicción); un cargo referencia solo su venta.
        ck("(tipo_movimiento = 'PAGO') = (id_pago IS NOT NULL)", "pago_referenciado"),
        ck("(tipo_movimiento = 'PAGO') = (id_venta IS NULL)", "venta_solo_en_cargos"),
        Index("ix_movimiento_negocio_cliente_fecha", "id_negocio", "id_cliente", "fecha"),
        {"comment": "Cuenta corriente del cliente"},
    )

    id_movimiento: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger)
    id_cliente: Mapped[int] = mapped_column(BigInteger)
    id_venta: Mapped[int | None] = mapped_column(BigInteger, index=True)
    id_pago: Mapped[int | None] = mapped_column(BigInteger, index=True)
    tipo_movimiento: Mapped[str] = mapped_column(String(20))
    fecha: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())
    monto: Mapped[Decimal] = mapped_column(MONTO)
    saldo_resultante: Mapped[Decimal] = mapped_column(MONTO, comment="Saldo de la cuenta después del movimiento")


class EstadoCuenta(Base):
    """Listado de pago generado en cada fecha de corte (Tabla 35)."""

    __tablename__ = "estado_cuenta"
    __table_args__ = (
        # Cada venta conserva su calendario. Dos calendarios pueden cerrar en el
        # mismo instante y tener fechas de pago diferentes durante la transición.
        UniqueConstraint("id_cliente", "fecha_corte", "fecha_pago", "moneda",
                         name="uq_estado_cuenta_id_cliente_fecha_corte", postgresql_nulls_not_distinct=True),
        UniqueConstraint("id_negocio", "id_cliente", "id_estado_cuenta"),
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente"], ["cliente.id_negocio", "cliente.id_cliente"], name="fk_estado_cuenta_cliente_negocio"
        ),
        ck("total_capital >= 0", "total_capital"),
        ck("total_compensatorio >= 0", "total_comp"),
        ck("total_moratorio >= 0", "total_mora"),
        ck("moneda IS NULL OR moneda IN ('PEN', 'USD')", "moneda"),
        ck("total_pagar = total_capital + total_compensatorio + total_moratorio", "total_cuadra"),  # Corrección
        Index("ix_estado_cuenta_negocio_corte", "id_negocio", "fecha_corte"),
        {"comment": "Listado de pago de cada cliente en cada corte"},
    )

    id_estado_cuenta: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger)
    id_cliente: Mapped[int] = mapped_column(BigInteger)
    fecha_corte: Mapped[datetime] = mapped_column(INSTANTE, comment="Instante de corte del ciclo")
    fecha_pago: Mapped[date] = mapped_column(Date)
    # NULL solo para fotografías anteriores a 0005: no se inventa su moneda.
    moneda: Mapped[str | None] = mapped_column(String(3))
    total_capital: Mapped[Decimal] = mapped_column(MONTO, server_default="0")
    total_compensatorio: Mapped[Decimal] = mapped_column(MONTO, server_default="0")
    total_moratorio: Mapped[Decimal] = mapped_column(MONTO, server_default="0")
    total_pagar: Mapped[Decimal] = mapped_column(MONTO, server_default="0")
    # Extensión: momento en que se generó el listado.
    fecha_generacion: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())

    detalles: Mapped[list["EstadoCuentaDetalle"]] = relationship(
        back_populates="estado_cuenta", order_by="EstadoCuentaDetalle.orden",
        foreign_keys="EstadoCuentaDetalle.id_estado_cuenta",
        primaryjoin="EstadoCuentaDetalle.id_estado_cuenta == EstadoCuenta.id_estado_cuenta",
    )


class EstadoCuentaDetalle(Base):
    """Extensión: cada obligación incluida en un listado de pago, con sus importes a la fecha de corte.

    Justificación: el enunciado (punto 6) exige que el listado detalle las compras
    ordenadas por fecha con sus intereses y la mora como ítem separado. La Tabla 35
    solo guarda totales; sin este detalle no puede reconstruirse qué obligaciones
    y qué importes formaron el listado de un ciclo ya cerrado (la mora de una
    obligación cambia con la fecha y la obligación puede pagarse después).
    """

    __tablename__ = "estado_cuenta_detalle"
    __table_args__ = (
        UniqueConstraint("id_estado_cuenta", "id_obligacion"),
        UniqueConstraint("id_estado_cuenta", "orden"),
        # El listado y cada obligación incluida pertenecen al mismo cliente (auditoría A2).
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente", "id_estado_cuenta"],
            ["estado_cuenta.id_negocio", "estado_cuenta.id_cliente", "estado_cuenta.id_estado_cuenta"],
            name="fk_ec_detalle_estado_cliente",
        ),
        ForeignKeyConstraint(
            ["id_negocio", "id_cliente", "id_obligacion"],
            ["obligacion_pago.id_negocio", "obligacion_pago.id_cliente", "obligacion_pago.id_obligacion"],
            name="fk_ec_detalle_obligacion_cliente",
        ),
        ck("orden >= 1", "orden"),
        ck("capital >= 0", "capital"),
        ck("interes_compensatorio >= 0", "interes_comp"),
        ck("dias_mora >= 0", "dias_mora"),
        ck("interes_moratorio >= 0", "interes_mora"),
        ck("total = capital + interes_compensatorio + interes_moratorio", "total_cuadra"),
        {"comment": "Detalle de cada listado de pago (extensión del Hito 2)"},
    )

    id_detalle_estado: Mapped[int] = clave_primaria()
    id_negocio: Mapped[int] = mapped_column(BigInteger)
    id_cliente: Mapped[int] = mapped_column(BigInteger)
    id_estado_cuenta: Mapped[int] = mapped_column(BigInteger)
    id_obligacion: Mapped[int] = mapped_column(BigInteger, index=True)
    orden: Mapped[int] = mapped_column(SmallInteger, comment="Posición en el listado (compras ordenadas por fecha)")
    fecha_vencimiento: Mapped[date] = mapped_column(Date)
    capital: Mapped[Decimal] = mapped_column(MONTO)
    interes_compensatorio: Mapped[Decimal] = mapped_column(MONTO)
    dias_mora: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    interes_moratorio: Mapped[Decimal] = mapped_column(MONTO, server_default="0")
    total: Mapped[Decimal] = mapped_column(MONTO)

    estado_cuenta: Mapped[EstadoCuenta] = relationship(
        back_populates="detalles", foreign_keys=[id_estado_cuenta],
        primaryjoin="EstadoCuentaDetalle.id_estado_cuenta == EstadoCuenta.id_estado_cuenta",
    )
    # Solo lectura: identifica la compra de cada ítem en el listado de pago (enunciado, punto 6).
    obligacion: Mapped["ObligacionPago"] = relationship(
        primaryjoin="foreign(EstadoCuentaDetalle.id_obligacion) == ObligacionPago.id_obligacion",
        viewonly=True,
    )

    @property
    def id_venta(self) -> int:
        return self.obligacion.id_venta

    @property
    def fecha_compra(self) -> datetime:
        return self.obligacion.venta.fecha_hora_venta


class Auditoria(Base):
    """Registro de todas las operaciones (Tabla 29). Solo admite inserciones (trigger en la migración)."""

    __tablename__ = "auditoria"
    __table_args__ = (
        ck(en("accion", ACCIONES_AUDITORIA), "accion"),
        # Solo un acceso rechazado sin cuenta identificada o el corte automático carecen de usuario.
        ck("id_usuario IS NOT NULL OR accion IN ('LOGIN_FALLIDO', 'CORTE')", "usuario_requerido"),
        Index("ix_auditoria_negocio_fecha", "id_negocio", "fecha_hora"),
        Index("ix_auditoria_entidad_registro", "entidad", "id_registro"),
        {"comment": "Registro inalterable de operaciones (solo INSERT)"},
    )

    id_auditoria: Mapped[int] = clave_primaria()
    # Extensión: nulo solo cuando no hay usuario identificado (p. ej. LOGIN_FALLIDO con correo inexistente).
    id_usuario: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("usuario.id_usuario"), index=True)
    # Extensión: negocio afectado, para consultar la auditoría de cada negocio por separado.
    id_negocio: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("negocio.id_negocio"))
    fecha_hora: Mapped[datetime] = mapped_column(INSTANTE, server_default=func.now())
    entidad: Mapped[str] = mapped_column(String(30))
    id_registro: Mapped[int | None] = mapped_column(BigInteger)
    accion: Mapped[str] = mapped_column(String(20))
    # Decisión técnica: JSONB en lugar de TEXT, para guardar datos estructurados de la operación.
    detalle: Mapped[dict | None] = mapped_column(JSONB)
    ip: Mapped[str | None] = mapped_column(String(45))


TABLAS_HITO1 = (
    "usuario", "negocio", "cliente", "condicion_credito", "producto", "auditoria",
    "venta", "detalle_venta", "obligacion_pago", "pago", "movimiento_cuenta", "estado_cuenta",
)
TABLAS_EXTENSION = ("estado_cuenta_detalle", "medio_imagen")
