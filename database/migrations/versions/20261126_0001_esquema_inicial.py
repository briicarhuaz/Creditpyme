"""Esquema inicial de CreditPyme (Hito 2, Fase 2A).

Revision ID: 0001
Revises:
Create Date: 2026-11-26

Crea las 12 tablas del DDL del Hito 1 (Anexo 13), corregidas según su
diccionario de datos (Tablas 24-35), y una tabla de extensión
(estado_cuenta_detalle). El detalle de cada corrección, extensión y decisión
técnica está en database/README.md y en app/db/modelos.py.

Generada con ``alembic revision --autogenerate`` a partir de app/db/modelos.py
y revisada a mano; se añadió el trigger que hace inalterable la auditoría.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('usuario',
    sa.Column('id_usuario', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('email', sa.String(length=120), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False, comment='Hash de la contraseña (nunca la contraseña)'),
    sa.Column('rol', sa.String(length=20), nullable=False),
    sa.Column('fecha_registro', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('estado', sa.String(length=10), server_default='ACTIVO', nullable=False),
    sa.CheckConstraint("email ~ '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$'", name=op.f('ck_usuario_email_formato')),
    sa.CheckConstraint("estado IN ('ACTIVO', 'INACTIVO')", name=op.f('ck_usuario_estado')),
    sa.CheckConstraint("rol IN ('PLATAFORMA', 'NEGOCIO', 'CLIENTE')", name=op.f('ck_usuario_rol')),
    sa.PrimaryKeyConstraint('id_usuario', name=op.f('pk_usuario')),
    comment='Cuentas de acceso: administrador de plataforma, de negocio y cliente'
    )
    op.create_index('ux_usuario_email_minusculas', 'usuario', [sa.literal_column('lower(email)')], unique=True)
    op.create_table('negocio',
    sa.Column('id_negocio', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_usuario_admin', sa.BigInteger(), nullable=False),
    sa.Column('nombre_comercial', sa.String(length=100), nullable=False),
    sa.Column('ruc', sa.String(length=11), nullable=False),
    sa.Column('rubro', sa.String(length=80), nullable=False),
    sa.Column('representante', sa.String(length=100), nullable=False),
    sa.Column('estado', sa.String(length=10), server_default='ACTIVO', nullable=False),
    sa.Column('fecha_afiliacion', sa.Date(), server_default=sa.text("((now() AT TIME ZONE 'America/Lima'))::date"), nullable=False),
    sa.Column('fecha_baja', sa.Date(), nullable=True),
    sa.Column('zona_horaria', sa.String(length=64), server_default='America/Lima', nullable=False, comment='Zona horaria IANA del negocio'),
    sa.CheckConstraint("estado IN ('ACTIVO', 'INACTIVO')", name=op.f('ck_negocio_estado')),
    sa.CheckConstraint("ruc ~ '^[0-9]{11}$'", name=op.f('ck_negocio_ruc_formato')),
    sa.CheckConstraint('fecha_baja IS NULL OR fecha_baja >= fecha_afiliacion', name=op.f('ck_negocio_fecha_baja')),
    sa.ForeignKeyConstraint(['id_usuario_admin'], ['usuario.id_usuario'], name=op.f('fk_negocio_id_usuario_admin_usuario')),
    sa.PrimaryKeyConstraint('id_negocio', name=op.f('pk_negocio')),
    sa.UniqueConstraint('ruc', name=op.f('uq_negocio_ruc')),
    comment='Establecimientos afiliados a la plataforma'
    )
    op.create_index(op.f('ix_negocio_id_usuario_admin'), 'negocio', ['id_usuario_admin'], unique=False)
    op.create_table('auditoria',
    sa.Column('id_auditoria', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_usuario', sa.BigInteger(), nullable=True),
    sa.Column('id_negocio', sa.BigInteger(), nullable=True),
    sa.Column('fecha_hora', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('entidad', sa.String(length=30), nullable=False),
    sa.Column('id_registro', sa.BigInteger(), nullable=True),
    sa.Column('accion', sa.String(length=20), nullable=False),
    sa.Column('detalle', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ip', sa.String(length=45), nullable=True),
    sa.CheckConstraint("accion IN ('ALTA', 'BAJA', 'MODIFICACION', 'LOGIN', 'LOGIN_FALLIDO', 'VENTA', 'VENTA_RECHAZADA', 'PAGO', 'PAGO_RECHAZADO', 'CORTE')", name=op.f('ck_auditoria_accion')),
    sa.CheckConstraint("id_usuario IS NOT NULL OR accion IN ('LOGIN_FALLIDO', 'CORTE')", name=op.f('ck_auditoria_usuario_requerido')),
    sa.ForeignKeyConstraint(['id_negocio'], ['negocio.id_negocio'], name=op.f('fk_auditoria_id_negocio_negocio')),
    sa.ForeignKeyConstraint(['id_usuario'], ['usuario.id_usuario'], name=op.f('fk_auditoria_id_usuario_usuario')),
    sa.PrimaryKeyConstraint('id_auditoria', name=op.f('pk_auditoria')),
    comment='Registro inalterable de operaciones (solo INSERT)'
    )
    op.create_index('ix_auditoria_entidad_registro', 'auditoria', ['entidad', 'id_registro'], unique=False)
    op.create_index(op.f('ix_auditoria_id_usuario'), 'auditoria', ['id_usuario'], unique=False)
    op.create_index('ix_auditoria_negocio_fecha', 'auditoria', ['id_negocio', 'fecha_hora'], unique=False)
    op.create_table('cliente',
    sa.Column('id_cliente', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_usuario', sa.BigInteger(), nullable=True),
    sa.Column('nombres', sa.String(length=120), nullable=False),
    sa.Column('documento_identidad', sa.String(length=12), nullable=False),
    sa.Column('telefono', sa.String(length=15), nullable=True),
    sa.Column('email', sa.String(length=120), nullable=True),
    sa.Column('estado_cliente', sa.String(length=10), server_default='ACTIVO', nullable=False),
    sa.CheckConstraint("estado_cliente IN ('ACTIVO', 'INACTIVO')", name=op.f('ck_cliente_estado_cliente')),
    sa.ForeignKeyConstraint(['id_negocio'], ['negocio.id_negocio'], name=op.f('fk_cliente_id_negocio_negocio')),
    sa.ForeignKeyConstraint(['id_usuario'], ['usuario.id_usuario'], name=op.f('fk_cliente_id_usuario_usuario')),
    sa.PrimaryKeyConstraint('id_cliente', name=op.f('pk_cliente')),
    sa.UniqueConstraint('id_negocio', 'documento_identidad', name=op.f('uq_cliente_id_negocio_documento_identidad')),
    sa.UniqueConstraint('id_negocio', 'id_cliente', name=op.f('uq_cliente_id_negocio_id_cliente')),
    sa.UniqueConstraint('id_negocio', 'id_usuario', name=op.f('uq_cliente_id_negocio_id_usuario')),
    comment='Clientes de cada negocio'
    )
    op.create_index(op.f('ix_cliente_id_negocio'), 'cliente', ['id_negocio'], unique=False)
    op.create_index(op.f('ix_cliente_id_usuario'), 'cliente', ['id_usuario'], unique=False)
    op.create_table('producto',
    sa.Column('id_producto', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('codigo', sa.String(length=20), nullable=False),
    sa.Column('tipo', sa.String(length=10), server_default='PRODUCTO', nullable=False),
    sa.Column('descripcion', sa.String(length=150), nullable=False),
    sa.Column('proveedor', sa.String(length=100), nullable=True),
    sa.Column('marca', sa.String(length=80), nullable=True),
    sa.Column('imagen_url', sa.String(length=255), nullable=True),
    sa.Column('unidad_medida', sa.String(length=40), nullable=False),
    sa.Column('precio_contado', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.Column('precio_credito', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('modalidad_venta', sa.String(length=10), server_default='AMBAS', nullable=False),
    sa.Column('estado', sa.String(length=10), server_default='ACTIVO', nullable=False),
    sa.CheckConstraint("estado IN ('ACTIVO', 'INACTIVO')", name=op.f('ck_producto_estado')),
    sa.CheckConstraint("modalidad_venta IN ('UNICO', 'CUOTAS', 'AMBAS')", name=op.f('ck_producto_modalidad_venta')),
    sa.CheckConstraint("tipo IN ('PRODUCTO', 'SERVICIO')", name=op.f('ck_producto_tipo')),
    sa.CheckConstraint('precio_contado IS NULL OR precio_contado >= 0', name=op.f('ck_producto_precio_contado')),
    sa.CheckConstraint('precio_credito > 0', name=op.f('ck_producto_precio_credito')),
    sa.ForeignKeyConstraint(['id_negocio'], ['negocio.id_negocio'], name=op.f('fk_producto_id_negocio_negocio')),
    sa.PrimaryKeyConstraint('id_producto', name=op.f('pk_producto')),
    sa.UniqueConstraint('id_negocio', 'codigo', name=op.f('uq_producto_id_negocio_codigo')),
    sa.UniqueConstraint('id_negocio', 'id_producto', name=op.f('uq_producto_id_negocio_id_producto')),
    comment='Catálogo de productos y servicios del negocio'
    )
    op.create_index(op.f('ix_producto_id_negocio'), 'producto', ['id_negocio'], unique=False)
    op.create_table('condicion_credito',
    sa.Column('id_condicion', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_cliente', sa.BigInteger(), nullable=False),
    sa.Column('moneda', sa.String(length=3), server_default='PEN', nullable=False),
    sa.Column('limite_credito', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('plazo_maximo_meses', sa.SmallInteger(), nullable=False),
    sa.Column('tipo_tasa_compensatoria', sa.String(length=8), nullable=False),
    sa.Column('valor_tasa_compensatoria', sa.Numeric(precision=12, scale=9), nullable=False, comment='Tasa en porcentaje: 28.5 = 28.5 %'),
    sa.Column('periodo_tasa_compensatoria', sa.String(length=13), nullable=False),
    sa.Column('frecuencia_capitalizacion', sa.String(length=13), nullable=True),
    sa.Column('tipo_tasa_moratoria', sa.String(length=8), nullable=False),
    sa.Column('valor_tasa_moratoria', sa.Numeric(precision=12, scale=9), nullable=False, comment='Tasa en porcentaje'),
    sa.Column('periodo_tasa_moratoria', sa.String(length=13), nullable=False),
    sa.Column('frecuencia_capitalizacion_moratoria', sa.String(length=13), nullable=True),
    sa.Column('dia_corte', sa.SmallInteger(), nullable=False),
    sa.Column('hora_corte', sa.Time(), server_default=sa.text("'23:59'"), nullable=False, comment='Hora local del negocio'),
    sa.Column('dia_pago', sa.SmallInteger(), nullable=False, comment='Día de pago; el mes lo determina la regla 7.8'),
    sa.Column('estado_condicion', sa.String(length=10), server_default='ACTIVA', nullable=False),
    sa.Column('fecha_registro', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("estado_condicion IN ('ACTIVA', 'HISTORICA')", name=op.f('ck_condicion_credito_estado_condicion')),
    sa.CheckConstraint("frecuencia_capitalizacion IS NULL OR frecuencia_capitalizacion IN ('DIARIO', 'QUINCENAL', 'MENSUAL', 'BIMESTRAL', 'TRIMESTRAL', 'CUATRIMESTRAL', 'SEMESTRAL', 'ANUAL')", name=op.f('ck_condicion_credito_frecuencia_cap')),
    sa.CheckConstraint("frecuencia_capitalizacion_moratoria IS NULL OR frecuencia_capitalizacion_moratoria IN ('DIARIO', 'QUINCENAL', 'MENSUAL', 'BIMESTRAL', 'TRIMESTRAL', 'CUATRIMESTRAL', 'SEMESTRAL', 'ANUAL')", name=op.f('ck_condicion_credito_frecuencia_cap_mora')),
    sa.CheckConstraint("moneda IN ('PEN', 'USD')", name=op.f('ck_condicion_credito_moneda')),
    sa.CheckConstraint("periodo_tasa_compensatoria IN ('DIARIO', 'QUINCENAL', 'MENSUAL', 'BIMESTRAL', 'TRIMESTRAL', 'CUATRIMESTRAL', 'SEMESTRAL', 'ANUAL')", name=op.f('ck_condicion_credito_periodo_tasa_comp')),
    sa.CheckConstraint("periodo_tasa_moratoria IN ('DIARIO', 'QUINCENAL', 'MENSUAL', 'BIMESTRAL', 'TRIMESTRAL', 'CUATRIMESTRAL', 'SEMESTRAL', 'ANUAL')", name=op.f('ck_condicion_credito_periodo_tasa_mora')),
    sa.CheckConstraint("tipo_tasa_compensatoria = 'EFECTIVA' OR frecuencia_capitalizacion IS NOT NULL", name=op.f('ck_condicion_credito_nominal_con_cap')),
    sa.CheckConstraint("tipo_tasa_compensatoria IN ('NOMINAL', 'EFECTIVA')", name=op.f('ck_condicion_credito_tipo_tasa_comp')),
    sa.CheckConstraint("tipo_tasa_moratoria = 'EFECTIVA' OR frecuencia_capitalizacion_moratoria IS NOT NULL", name=op.f('ck_condicion_credito_nominal_mora_con_cap')),
    sa.CheckConstraint("tipo_tasa_moratoria IN ('NOMINAL', 'EFECTIVA')", name=op.f('ck_condicion_credito_tipo_tasa_mora')),
    sa.CheckConstraint('dia_corte BETWEEN 1 AND 31', name=op.f('ck_condicion_credito_dia_corte')),
    sa.CheckConstraint('dia_pago BETWEEN 1 AND 31', name=op.f('ck_condicion_credito_dia_pago')),
    sa.CheckConstraint('limite_credito > 0', name=op.f('ck_condicion_credito_limite_credito')),
    sa.CheckConstraint('plazo_maximo_meses BETWEEN 1 AND 36', name=op.f('ck_condicion_credito_plazo_maximo')),
    sa.CheckConstraint('valor_tasa_compensatoria >= 0', name=op.f('ck_condicion_credito_valor_tasa_comp')),
    sa.CheckConstraint('valor_tasa_moratoria >= 0', name=op.f('ck_condicion_credito_valor_tasa_mora')),
    sa.ForeignKeyConstraint(['id_cliente'], ['cliente.id_cliente'], name=op.f('fk_condicion_credito_id_cliente_cliente')),
    sa.PrimaryKeyConstraint('id_condicion', name=op.f('pk_condicion_credito')),
    sa.UniqueConstraint('id_cliente', 'id_condicion', name=op.f('uq_condicion_credito_id_cliente_id_condicion')),
    comment='Condiciones de crédito por cliente; tasas en porcentaje'
    )
    op.create_index('ux_condicion_activa', 'condicion_credito', ['id_cliente'], unique=True, postgresql_where=sa.text("estado_condicion = 'ACTIVA'"))
    op.create_table('estado_cuenta',
    sa.Column('id_estado_cuenta', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_cliente', sa.BigInteger(), nullable=False),
    sa.Column('fecha_corte', sa.DateTime(timezone=True), nullable=False, comment='Instante de corte del ciclo'),
    sa.Column('fecha_pago', sa.Date(), nullable=False),
    sa.Column('total_capital', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.Column('total_compensatorio', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.Column('total_moratorio', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.Column('total_pagar', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.Column('fecha_generacion', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('total_capital >= 0', name=op.f('ck_estado_cuenta_total_capital')),
    sa.CheckConstraint('total_compensatorio >= 0', name=op.f('ck_estado_cuenta_total_comp')),
    sa.CheckConstraint('total_moratorio >= 0', name=op.f('ck_estado_cuenta_total_mora')),
    sa.CheckConstraint('total_pagar = total_capital + total_compensatorio + total_moratorio', name=op.f('ck_estado_cuenta_total_cuadra')),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente'], ['cliente.id_negocio', 'cliente.id_cliente'], name='fk_estado_cuenta_cliente_negocio'),
    sa.PrimaryKeyConstraint('id_estado_cuenta', name=op.f('pk_estado_cuenta')),
    sa.UniqueConstraint('id_cliente', 'fecha_corte', name=op.f('uq_estado_cuenta_id_cliente_fecha_corte')),
    sa.UniqueConstraint('id_negocio', 'id_cliente', 'id_estado_cuenta', name=op.f('uq_estado_cuenta_id_negocio_id_cliente_id_estado_cuenta')),
    comment='Listado de pago de cada cliente en cada corte'
    )
    op.create_index('ix_estado_cuenta_negocio_corte', 'estado_cuenta', ['id_negocio', 'fecha_corte'], unique=False)
    op.create_table('venta',
    sa.Column('id_venta', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_cliente', sa.BigInteger(), nullable=False),
    sa.Column('id_condicion', sa.BigInteger(), nullable=False),
    sa.Column('fecha_hora_venta', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('modalidad_financiamiento', sa.String(length=10), nullable=False),
    sa.Column('num_cuotas', sa.SmallInteger(), server_default='1', nullable=False),
    sa.Column('dias_gracia', sa.SmallInteger(), nullable=True, comment='Días de gracia (cuotas) o de financiamiento (pago único), 30/360'),
    sa.Column('monto_venta', sa.Numeric(precision=12, scale=2), nullable=False, comment='P: suma de precio de crédito x cantidad (6.3.1)'),
    sa.Column('monto_financiado', sa.Numeric(precision=12, scale=2), nullable=False, comment="P': capital tras la gracia capitalizada (6.3.7)"),
    sa.Column('tasa_aplicada', sa.Numeric(precision=12, scale=9), nullable=False, comment='Tasa efectiva del período de cuota (o del plazo, si es pago único), en porcentaje'),
    sa.Column('fecha_corte_ciclo', sa.DateTime(timezone=True), nullable=False, comment='Instante de corte del ciclo asignado'),
    sa.Column('fecha_pago_ciclo', sa.Date(), nullable=False, comment='Fecha de pago del ciclo asignado'),
    sa.Column('estado', sa.String(length=12), server_default='VIGENTE', nullable=False),
    sa.CheckConstraint("estado IN ('VIGENTE', 'CANCELADA', 'RECHAZADA')", name=op.f('ck_venta_estado')),
    sa.CheckConstraint("modalidad_financiamiento = 'CUOTAS' OR monto_financiado = monto_venta", name=op.f('ck_venta_unico_sin_gracia')),
    sa.CheckConstraint("modalidad_financiamiento = 'CUOTAS' OR num_cuotas = 1", name=op.f('ck_venta_unico_una_cuota')),
    sa.CheckConstraint("modalidad_financiamiento IN ('UNICO', 'CUOTAS')", name=op.f('ck_venta_modalidad')),
    sa.CheckConstraint('dias_gracia IS NULL OR dias_gracia >= 0', name=op.f('ck_venta_dias_gracia')),
    sa.CheckConstraint('monto_financiado > 0', name=op.f('ck_venta_monto_financiado')),
    sa.CheckConstraint('monto_financiado >= monto_venta', name=op.f('ck_venta_financiado_no_menor')),
    sa.CheckConstraint('monto_venta > 0', name=op.f('ck_venta_monto_venta')),
    sa.CheckConstraint('num_cuotas >= 1', name=op.f('ck_venta_num_cuotas')),
    sa.CheckConstraint('tasa_aplicada >= 0', name=op.f('ck_venta_tasa_aplicada')),
    sa.ForeignKeyConstraint(['id_cliente', 'id_condicion'], ['condicion_credito.id_cliente', 'condicion_credito.id_condicion'], name='fk_venta_condicion_cliente'),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente'], ['cliente.id_negocio', 'cliente.id_cliente'], name='fk_venta_cliente_negocio'),
    sa.ForeignKeyConstraint(['id_negocio'], ['negocio.id_negocio'], name=op.f('fk_venta_id_negocio_negocio')),
    sa.PrimaryKeyConstraint('id_venta', name=op.f('pk_venta')),
    sa.UniqueConstraint('id_negocio', 'id_cliente', 'id_venta', name=op.f('uq_venta_id_negocio_id_cliente_id_venta')),
    sa.UniqueConstraint('id_negocio', 'id_venta', name=op.f('uq_venta_id_negocio_id_venta')),
    comment="Ventas al crédito; monto_venta = P y monto_financiado = P'"
    )
    op.create_index(op.f('ix_venta_id_condicion'), 'venta', ['id_condicion'], unique=False)
    op.create_index('ix_venta_negocio_cliente_fecha', 'venta', ['id_negocio', 'id_cliente', 'fecha_hora_venta'], unique=False)
    op.create_table('detalle_venta',
    sa.Column('id_detalle', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_venta', sa.BigInteger(), nullable=False),
    sa.Column('id_producto', sa.BigInteger(), nullable=False),
    sa.Column('cantidad', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('precio_unitario', sa.Numeric(precision=12, scale=2), nullable=False, comment='Precio de crédito al momento de la venta'),
    sa.Column('subtotal', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.CheckConstraint('cantidad > 0', name=op.f('ck_detalle_venta_cantidad')),
    sa.CheckConstraint('precio_unitario > 0', name=op.f('ck_detalle_venta_precio_unitario')),
    sa.CheckConstraint('subtotal = round(cantidad * precio_unitario, 2)', name=op.f('ck_detalle_venta_subtotal')),
    sa.ForeignKeyConstraint(['id_negocio', 'id_producto'], ['producto.id_negocio', 'producto.id_producto'], name='fk_detalle_venta_producto_negocio'),
    sa.ForeignKeyConstraint(['id_negocio', 'id_venta'], ['venta.id_negocio', 'venta.id_venta'], name='fk_detalle_venta_venta_negocio'),
    sa.PrimaryKeyConstraint('id_detalle', name=op.f('pk_detalle_venta')),
    comment='Detalle de productos o servicios de cada venta'
    )
    op.create_index(op.f('ix_detalle_venta_id_producto'), 'detalle_venta', ['id_producto'], unique=False)
    op.create_index(op.f('ix_detalle_venta_id_venta'), 'detalle_venta', ['id_venta'], unique=False)
    op.create_table('obligacion_pago',
    sa.Column('id_obligacion', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_cliente', sa.BigInteger(), nullable=False, comment='Deudor; igual al cliente de la venta (FK compuesta)'),
    sa.Column('id_venta', sa.BigInteger(), nullable=False),
    sa.Column('tipo_obligacion', sa.String(length=8), nullable=False),
    sa.Column('numero_cuota', sa.SmallInteger(), server_default='1', nullable=False),
    sa.Column('fecha_vencimiento', sa.Date(), nullable=False),
    sa.Column('saldo_inicial', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('interes_compensatorio', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('amortizacion', sa.Numeric(precision=12, scale=2), nullable=False, comment='Capital exigible: A_k o el capital total del pago único'),
    sa.Column('monto_total', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('saldo_pendiente', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('dias_mora', sa.SmallInteger(), nullable=True, comment='Días de mora al pagar (30/360)'),
    sa.Column('interes_moratorio', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.Column('estado', sa.String(length=10), server_default='PENDIENTE', nullable=False),
    sa.CheckConstraint("estado IN ('PENDIENTE', 'PAGADA', 'VENCIDA')", name=op.f('ck_obligacion_pago_estado')),
    sa.CheckConstraint("tipo_obligacion = 'CUOTA' OR numero_cuota = 1", name=op.f('ck_obligacion_pago_unico_numero_1')),
    sa.CheckConstraint("tipo_obligacion IN ('CUOTA', 'UNICO')", name=op.f('ck_obligacion_pago_tipo')),
    sa.CheckConstraint('(dias_mora IS NULL) = (interes_moratorio IS NULL)', name=op.f('ck_obligacion_pago_mora_completa')),
    sa.CheckConstraint('amortizacion >= 0', name=op.f('ck_obligacion_pago_amortizacion')),
    sa.CheckConstraint('dias_mora IS NULL OR dias_mora >= 0', name=op.f('ck_obligacion_pago_dias_mora')),
    sa.CheckConstraint('interes_compensatorio >= 0', name=op.f('ck_obligacion_pago_interes_comp')),
    sa.CheckConstraint('interes_moratorio IS NULL OR interes_moratorio >= 0', name=op.f('ck_obligacion_pago_interes_mora')),
    sa.CheckConstraint('monto_total = amortizacion + interes_compensatorio', name=op.f('ck_obligacion_pago_monto_total')),
    sa.CheckConstraint('numero_cuota >= 1', name=op.f('ck_obligacion_pago_numero_cuota')),
    sa.CheckConstraint('saldo_inicial >= 0', name=op.f('ck_obligacion_pago_saldo_inicial')),
    sa.CheckConstraint('saldo_pendiente = saldo_inicial - amortizacion', name=op.f('ck_obligacion_pago_saldo_cuadra')),
    sa.CheckConstraint('saldo_pendiente >= 0', name=op.f('ck_obligacion_pago_saldo_pendiente')),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente', 'id_venta'], ['venta.id_negocio', 'venta.id_cliente', 'venta.id_venta'], name='fk_obligacion_venta_cliente'),
    sa.PrimaryKeyConstraint('id_obligacion', name=op.f('pk_obligacion_pago')),
    sa.UniqueConstraint('id_negocio', 'id_cliente', 'id_obligacion', name=op.f('uq_obligacion_pago_id_negocio_id_cliente_id_obligacion')),
    sa.UniqueConstraint('id_venta', 'numero_cuota', name=op.f('uq_obligacion_pago_id_venta_numero_cuota')),
    comment='Cuotas del cronograma o pago único de cada venta'
    )
    op.create_index('ix_obligacion_negocio_estado_venc', 'obligacion_pago', ['id_negocio', 'estado', 'fecha_vencimiento'], unique=False)
    op.create_table('estado_cuenta_detalle',
    sa.Column('id_detalle_estado', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_cliente', sa.BigInteger(), nullable=False),
    sa.Column('id_estado_cuenta', sa.BigInteger(), nullable=False),
    sa.Column('id_obligacion', sa.BigInteger(), nullable=False),
    sa.Column('orden', sa.SmallInteger(), nullable=False, comment='Posición en el listado (compras ordenadas por fecha)'),
    sa.Column('fecha_vencimiento', sa.Date(), nullable=False),
    sa.Column('capital', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('interes_compensatorio', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('dias_mora', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('interes_moratorio', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.Column('total', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.CheckConstraint('capital >= 0', name=op.f('ck_estado_cuenta_detalle_capital')),
    sa.CheckConstraint('dias_mora >= 0', name=op.f('ck_estado_cuenta_detalle_dias_mora')),
    sa.CheckConstraint('interes_compensatorio >= 0', name=op.f('ck_estado_cuenta_detalle_interes_comp')),
    sa.CheckConstraint('interes_moratorio >= 0', name=op.f('ck_estado_cuenta_detalle_interes_mora')),
    sa.CheckConstraint('orden >= 1', name=op.f('ck_estado_cuenta_detalle_orden')),
    sa.CheckConstraint('total = capital + interes_compensatorio + interes_moratorio', name=op.f('ck_estado_cuenta_detalle_total_cuadra')),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente', 'id_estado_cuenta'], ['estado_cuenta.id_negocio', 'estado_cuenta.id_cliente', 'estado_cuenta.id_estado_cuenta'], name='fk_ec_detalle_estado_cliente'),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente', 'id_obligacion'], ['obligacion_pago.id_negocio', 'obligacion_pago.id_cliente', 'obligacion_pago.id_obligacion'], name='fk_ec_detalle_obligacion_cliente'),
    sa.PrimaryKeyConstraint('id_detalle_estado', name=op.f('pk_estado_cuenta_detalle')),
    sa.UniqueConstraint('id_estado_cuenta', 'id_obligacion', name=op.f('uq_estado_cuenta_detalle_id_estado_cuenta_id_obligacion')),
    sa.UniqueConstraint('id_estado_cuenta', 'orden', name=op.f('uq_estado_cuenta_detalle_id_estado_cuenta_orden')),
    comment='Detalle de cada listado de pago (extensión del Hito 2)'
    )
    op.create_index(op.f('ix_estado_cuenta_detalle_id_obligacion'), 'estado_cuenta_detalle', ['id_obligacion'], unique=False)
    op.create_table('pago',
    sa.Column('id_pago', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_cliente', sa.BigInteger(), nullable=False, comment='Pagador; igual al deudor de la obligación (FK compuesta)'),
    sa.Column('id_obligacion', sa.BigInteger(), nullable=False),
    sa.Column('fecha_pago', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('medio_pago', sa.String(length=20), server_default='EFECTIVO', nullable=False),
    sa.Column('monto_pagado', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('monto_interes_moratorio', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.Column('monto_interes_compensatorio', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('monto_capital', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('excedente', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.CheckConstraint('excedente >= 0', name=op.f('ck_pago_excedente')),
    sa.CheckConstraint('monto_capital >= 0', name=op.f('ck_pago_capital')),
    sa.CheckConstraint('monto_interes_compensatorio >= 0', name=op.f('ck_pago_interes_comp')),
    sa.CheckConstraint('monto_interes_moratorio >= 0', name=op.f('ck_pago_interes_mora')),
    sa.CheckConstraint('monto_pagado = monto_interes_moratorio + monto_interes_compensatorio + monto_capital + excedente', name=op.f('ck_pago_imputacion_cuadra')),
    sa.CheckConstraint('monto_pagado > 0', name=op.f('ck_pago_monto_pagado')),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente', 'id_obligacion'], ['obligacion_pago.id_negocio', 'obligacion_pago.id_cliente', 'obligacion_pago.id_obligacion'], name='fk_pago_obligacion_cliente'),
    sa.PrimaryKeyConstraint('id_pago', name=op.f('pk_pago')),
    sa.UniqueConstraint('id_negocio', 'id_cliente', 'id_pago', name=op.f('uq_pago_id_negocio_id_cliente_id_pago')),
    sa.UniqueConstraint('id_obligacion', name=op.f('uq_pago_id_obligacion')),
    comment='Pagos totales; imputación mora -> compensatorio -> capital'
    )
    op.create_table('movimiento_cuenta',
    sa.Column('id_movimiento', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('id_negocio', sa.BigInteger(), nullable=False),
    sa.Column('id_cliente', sa.BigInteger(), nullable=False),
    sa.Column('id_venta', sa.BigInteger(), nullable=True),
    sa.Column('id_pago', sa.BigInteger(), nullable=True),
    sa.Column('tipo_movimiento', sa.String(length=20), nullable=False),
    sa.Column('fecha', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('monto', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('saldo_resultante', sa.Numeric(precision=12, scale=2), nullable=False, comment='Saldo de la cuenta después del movimiento'),
    sa.CheckConstraint("(tipo_movimiento = 'PAGO') = (id_pago IS NOT NULL)", name=op.f('ck_movimiento_cuenta_pago_referenciado')),
    sa.CheckConstraint("(tipo_movimiento = 'PAGO') = (id_venta IS NULL)", name=op.f('ck_movimiento_cuenta_venta_solo_en_cargos')),
    sa.CheckConstraint("tipo_movimiento IN ('VENTA', 'INTERES_COMP', 'INTERES_MORA', 'PAGO')", name=op.f('ck_movimiento_cuenta_tipo')),
    sa.CheckConstraint('monto > 0', name=op.f('ck_movimiento_cuenta_monto')),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente', 'id_pago'], ['pago.id_negocio', 'pago.id_cliente', 'pago.id_pago'], name='fk_movimiento_pago_cliente'),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente', 'id_venta'], ['venta.id_negocio', 'venta.id_cliente', 'venta.id_venta'], name='fk_movimiento_venta_cliente'),
    sa.ForeignKeyConstraint(['id_negocio', 'id_cliente'], ['cliente.id_negocio', 'cliente.id_cliente'], name='fk_movimiento_cliente_negocio'),
    sa.PrimaryKeyConstraint('id_movimiento', name=op.f('pk_movimiento_cuenta')),
    comment='Cuenta corriente del cliente'
    )
    op.create_index(op.f('ix_movimiento_cuenta_id_pago'), 'movimiento_cuenta', ['id_pago'], unique=False)
    op.create_index(op.f('ix_movimiento_cuenta_id_venta'), 'movimiento_cuenta', ['id_venta'], unique=False)
    op.create_index('ix_movimiento_negocio_cliente_fecha', 'movimiento_cuenta', ['id_negocio', 'id_cliente', 'fecha'], unique=False)

    # Auditoría inalterable: el enunciado exige registrar todas las operaciones; el registro
    # solo admite inserciones (UPDATE, DELETE y TRUNCATE se rechazan).
    op.execute(
        """
        CREATE FUNCTION auditoria_solo_insercion() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'La auditoría es inalterable: % no está permitido', TG_OP
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_auditoria_sin_cambios BEFORE UPDATE OR DELETE ON auditoria "
        "FOR EACH ROW EXECUTE FUNCTION auditoria_solo_insercion()"
    )
    op.execute(
        "CREATE TRIGGER trg_auditoria_sin_truncate BEFORE TRUNCATE ON auditoria "
        "FOR EACH STATEMENT EXECUTE FUNCTION auditoria_solo_insercion()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_auditoria_sin_truncate ON auditoria")
    op.execute("DROP TRIGGER IF EXISTS trg_auditoria_sin_cambios ON auditoria")
    op.execute("DROP FUNCTION IF EXISTS auditoria_solo_insercion()")
    op.drop_index('ix_movimiento_negocio_cliente_fecha', table_name='movimiento_cuenta')
    op.drop_index(op.f('ix_movimiento_cuenta_id_venta'), table_name='movimiento_cuenta')
    op.drop_index(op.f('ix_movimiento_cuenta_id_pago'), table_name='movimiento_cuenta')
    op.drop_table('movimiento_cuenta')
    op.drop_table('pago')
    op.drop_index(op.f('ix_estado_cuenta_detalle_id_obligacion'), table_name='estado_cuenta_detalle')
    op.drop_table('estado_cuenta_detalle')
    op.drop_index('ix_obligacion_negocio_estado_venc', table_name='obligacion_pago')
    op.drop_table('obligacion_pago')
    op.drop_index(op.f('ix_detalle_venta_id_venta'), table_name='detalle_venta')
    op.drop_index(op.f('ix_detalle_venta_id_producto'), table_name='detalle_venta')
    op.drop_table('detalle_venta')
    op.drop_index('ix_venta_negocio_cliente_fecha', table_name='venta')
    op.drop_index(op.f('ix_venta_id_condicion'), table_name='venta')
    op.drop_table('venta')
    op.drop_index('ix_estado_cuenta_negocio_corte', table_name='estado_cuenta')
    op.drop_table('estado_cuenta')
    op.drop_index('ux_condicion_activa', table_name='condicion_credito', postgresql_where=sa.text("estado_condicion = 'ACTIVA'"))
    op.drop_table('condicion_credito')
    op.drop_index(op.f('ix_producto_id_negocio'), table_name='producto')
    op.drop_table('producto')
    op.drop_index(op.f('ix_cliente_id_usuario'), table_name='cliente')
    op.drop_index(op.f('ix_cliente_id_negocio'), table_name='cliente')
    op.drop_table('cliente')
    op.drop_index('ix_auditoria_negocio_fecha', table_name='auditoria')
    op.drop_index(op.f('ix_auditoria_id_usuario'), table_name='auditoria')
    op.drop_index('ix_auditoria_entidad_registro', table_name='auditoria')
    op.drop_table('auditoria')
    op.drop_index(op.f('ix_negocio_id_usuario_admin'), table_name='negocio')
    op.drop_table('negocio')
    op.drop_index('ux_usuario_email_minusculas', table_name='usuario')
    op.drop_table('usuario')
