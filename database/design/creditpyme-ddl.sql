-- CreditPyme · script DDL de referencia (PostgreSQL 15+).

CREATE TABLE usuario (
  id_usuario BIGSERIAL PRIMARY KEY,
  email VARCHAR(120) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  rol VARCHAR(20) NOT NULL CHECK (rol IN ('PLATAFORMA','NEGOCIO','CLIENTE')),
  fecha_registro TIMESTAMP NOT NULL DEFAULT now(),
  estado VARCHAR(10) NOT NULL DEFAULT 'ACTIVO' CHECK (estado IN ('ACTIVO','INACTIVO'))
);

CREATE TABLE negocio (
  id_negocio BIGSERIAL PRIMARY KEY,
  id_usuario_admin BIGINT NOT NULL REFERENCES usuario(id_usuario),
  nombre_comercial VARCHAR(100) NOT NULL,
  ruc CHAR(11) NOT NULL UNIQUE,
  rubro VARCHAR(80) NOT NULL,
  representante VARCHAR(100) NOT NULL,
  estado VARCHAR(10) NOT NULL DEFAULT 'ACTIVO' CHECK (estado IN ('ACTIVO','INACTIVO')),
  fecha_afiliacion DATE NOT NULL DEFAULT current_date,
  fecha_baja DATE
);

CREATE TABLE cliente (
  id_cliente BIGSERIAL PRIMARY KEY,
  id_negocio BIGINT NOT NULL REFERENCES negocio(id_negocio),
  id_usuario BIGINT REFERENCES usuario(id_usuario),
  nombres VARCHAR(120) NOT NULL,
  documento_identidad VARCHAR(12) NOT NULL,
  telefono VARCHAR(15),
  email VARCHAR(120),
  estado_cliente VARCHAR(10) NOT NULL DEFAULT 'ACTIVO' CHECK (estado_cliente IN ('ACTIVO','INACTIVO'))
);

CREATE TABLE condicion_credito (
  id_condicion BIGSERIAL PRIMARY KEY,
  id_cliente BIGINT NOT NULL REFERENCES cliente(id_cliente),
  moneda CHAR(3) NOT NULL DEFAULT 'PEN' CHECK (moneda IN ('PEN','USD')),
  limite_credito NUMERIC(12,2) NOT NULL CHECK (limite_credito > 0),
  plazo_maximo_meses SMALLINT NOT NULL CHECK (plazo_maximo_meses BETWEEN 1 AND 36),
  tipo_tasa_compensatoria VARCHAR(8) NOT NULL CHECK (tipo_tasa_compensatoria IN ('NOMINAL','EFECTIVA')),
  valor_tasa_compensatoria NUMERIC(12,9) NOT NULL CHECK (valor_tasa_compensatoria >= 0),
  periodo_tasa_compensatoria VARCHAR(12) NOT NULL,
  frecuencia_capitalizacion VARCHAR(12),
  tipo_tasa_moratoria VARCHAR(8) NOT NULL CHECK (tipo_tasa_moratoria IN ('NOMINAL','EFECTIVA')),
  valor_tasa_moratoria NUMERIC(12,9) NOT NULL CHECK (valor_tasa_moratoria >= 0),
  periodo_tasa_moratoria VARCHAR(12) NOT NULL,
  frecuencia_capitalizacion_moratoria VARCHAR(12),
  dia_corte SMALLINT NOT NULL CHECK (dia_corte BETWEEN 1 AND 31),
  hora_corte TIME NOT NULL DEFAULT '23:59',
  dia_pago SMALLINT NOT NULL CHECK (dia_pago BETWEEN 1 AND 31),
  estado_condicion VARCHAR(10) NOT NULL DEFAULT 'ACTIVA' CHECK (estado_condicion IN ('ACTIVA','HISTORICA'))
);

CREATE TABLE producto (
  id_producto BIGSERIAL PRIMARY KEY,
  id_negocio BIGINT NOT NULL REFERENCES negocio(id_negocio),
  codigo VARCHAR(20) NOT NULL,
  tipo VARCHAR(10) NOT NULL DEFAULT 'PRODUCTO' CHECK (tipo IN ('PRODUCTO','SERVICIO')),
  descripcion VARCHAR(150) NOT NULL,
  proveedor VARCHAR(100),
  marca VARCHAR(80),
  imagen_url VARCHAR(255),
  unidad_medida VARCHAR(40) NOT NULL,
  precio_contado NUMERIC(12,2) CHECK (precio_contado >= 0),
  precio_credito NUMERIC(12,2) NOT NULL CHECK (precio_credito > 0),
  modalidad_venta VARCHAR(10) NOT NULL DEFAULT 'AMBAS' CHECK (modalidad_venta IN ('UNICO','CUOTAS','AMBAS')),
  estado VARCHAR(10) NOT NULL DEFAULT 'ACTIVO' CHECK (estado IN ('ACTIVO','INACTIVO'))
);

CREATE TABLE auditoria (
  id_auditoria BIGSERIAL PRIMARY KEY,
  id_usuario BIGINT NOT NULL REFERENCES usuario(id_usuario),
  fecha_hora TIMESTAMP NOT NULL DEFAULT now(),
  entidad VARCHAR(30) NOT NULL,
  id_registro BIGINT,
  accion VARCHAR(20) NOT NULL CHECK (accion IN ('ALTA','BAJA','MODIFICACION','LOGIN','VENTA','VENTA_RECHAZADA','PAGO','PAGO_RECHAZADO','CORTE')),
  detalle TEXT,
  ip VARCHAR(45)
);

CREATE TABLE venta (
  id_venta BIGSERIAL PRIMARY KEY,
  id_cliente BIGINT NOT NULL REFERENCES cliente(id_cliente),
  id_condicion BIGINT NOT NULL REFERENCES condicion_credito(id_condicion),
  fecha_hora_venta TIMESTAMP NOT NULL DEFAULT now(),
  modalidad_financiamiento VARCHAR(10) NOT NULL CHECK (modalidad_financiamiento IN ('UNICO','CUOTAS')),
  num_cuotas SMALLINT NOT NULL DEFAULT 1,
  dias_gracia SMALLINT CHECK (dias_gracia >= 0),
  monto_venta NUMERIC(12,2) NOT NULL CHECK (monto_venta > 0),
  monto_financiado NUMERIC(12,2) NOT NULL CHECK (monto_financiado > 0),
  tasa_aplicada NUMERIC(12,9) NOT NULL CHECK (tasa_aplicada >= 0),
  fecha_corte_ciclo DATE NOT NULL,
  fecha_pago_ciclo DATE NOT NULL,
  estado VARCHAR(12) NOT NULL DEFAULT 'VIGENTE' CHECK (estado IN ('VIGENTE','CANCELADA','RECHAZADA'))
);

CREATE TABLE detalle_venta (
  id_detalle BIGSERIAL PRIMARY KEY,
  id_venta BIGINT NOT NULL REFERENCES venta(id_venta),
  id_producto BIGINT NOT NULL REFERENCES producto(id_producto),
  cantidad NUMERIC(10,2) NOT NULL CHECK (cantidad > 0),
  precio_unitario NUMERIC(12,2) NOT NULL CHECK (precio_unitario > 0),
  subtotal NUMERIC(12,2) NOT NULL
);

CREATE TABLE obligacion_pago (
  id_obligacion BIGSERIAL PRIMARY KEY,
  id_venta BIGINT NOT NULL REFERENCES venta(id_venta),
  tipo_obligacion VARCHAR(8) NOT NULL CHECK (tipo_obligacion IN ('CUOTA','UNICO')),
  numero_cuota SMALLINT NOT NULL DEFAULT 1 CHECK (numero_cuota >= 1),
  fecha_vencimiento DATE NOT NULL,
  saldo_inicial NUMERIC(12,2) NOT NULL CHECK (saldo_inicial >= 0),
  interes_compensatorio NUMERIC(12,2) NOT NULL CHECK (interes_compensatorio >= 0),
  amortizacion NUMERIC(12,2) NOT NULL CHECK (amortizacion >= 0),
  monto_total NUMERIC(12,2) NOT NULL,
  saldo_pendiente NUMERIC(12,2) NOT NULL CHECK (saldo_pendiente >= 0),
  dias_mora SMALLINT CHECK (dias_mora >= 0),
  interes_moratorio NUMERIC(12,2) CHECK (interes_moratorio >= 0),
  estado VARCHAR(10) NOT NULL DEFAULT 'PENDIENTE' CHECK (estado IN ('PENDIENTE','PAGADA','VENCIDA'))
);

CREATE TABLE pago (
  id_pago BIGSERIAL PRIMARY KEY,
  id_obligacion BIGINT NOT NULL REFERENCES obligacion_pago(id_obligacion),
  fecha_pago TIMESTAMP NOT NULL DEFAULT now(),
  medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO',
  monto_pagado NUMERIC(12,2) NOT NULL CHECK (monto_pagado > 0 (el servicio valida que cubra el total exigible)),
  monto_interes_moratorio NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (monto_interes_moratorio >= 0),
  monto_interes_compensatorio NUMERIC(12,2) NOT NULL CHECK (monto_interes_compensatorio >= 0),
  monto_capital NUMERIC(12,2) NOT NULL CHECK (monto_capital >= 0),
  excedente NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (excedente >= 0)
);

CREATE TABLE movimiento_cuenta (
  id_movimiento BIGSERIAL PRIMARY KEY,
  id_cliente BIGINT NOT NULL REFERENCES cliente(id_cliente),
  id_venta BIGINT REFERENCES venta(id_venta),
  id_pago BIGINT REFERENCES pago(id_pago),
  tipo_movimiento VARCHAR(20) NOT NULL CHECK (tipo_movimiento IN ('VENTA','INTERES_COMP','INTERES_MORA','PAGO')),
  fecha TIMESTAMP NOT NULL DEFAULT now(),
  monto NUMERIC(12,2) NOT NULL CHECK (monto > 0),
  saldo_resultante NUMERIC(12,2) NOT NULL
);

CREATE TABLE estado_cuenta (
  id_estado_cuenta BIGSERIAL PRIMARY KEY,
  id_cliente BIGINT NOT NULL REFERENCES cliente(id_cliente),
  fecha_corte TIMESTAMP NOT NULL,
  fecha_pago DATE NOT NULL,
  total_capital NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (total_capital >= 0),
  total_compensatorio NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (total_compensatorio >= 0),
  total_moratorio NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (total_moratorio >= 0),
  total_pagar NUMERIC(12,2) NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX ux_condicion_activa ON condicion_credito(id_cliente) WHERE estado_condicion = 'ACTIVA';
ALTER TABLE cliente ADD CONSTRAINT uq_cliente_doc UNIQUE (id_negocio, documento_identidad);
ALTER TABLE producto ADD CONSTRAINT uq_producto_codigo UNIQUE (id_negocio, codigo);
ALTER TABLE pago ADD CONSTRAINT uq_pago_obligacion UNIQUE (id_obligacion);
ALTER TABLE estado_cuenta ADD CONSTRAINT uq_estado_corte UNIQUE (id_cliente, fecha_corte);
