/*
 * CreditPyme — textos de ayuda contextual por campo (enunciado: ayuda en cada campo).
 * Formato: clave: [título, texto]. Se muestran con el botón «?» junto a cada etiqueta.
 * Esta tabla puede reutilizarse en el informe como «Campo | Texto de ayuda».
 */
window.CP_AYUDAS = {
  /* Inicio de sesión */
  "login-perfil": ["Tipo de acceso", "<em>Negocio</em>: administrador del establecimiento. <em>Cliente</em>: consulta de su cuenta de crédito. <em>Plataforma</em>: administración de CreditPyme. Solo puede ingresar con un perfil asignado a su correo."],
  "login-correo": ["Correo electrónico", "Correo registrado en CreditPyme. Es su identificador de acceso y debe corresponder al tipo de acceso elegido."],
  "login-clave": ["Contraseña", "Clave personal de acceso. Se distingue entre mayúsculas y minúsculas. Si la olvidó, use «¿Olvidaste tu contraseña?»."],
  "login-recordar": ["Mantener la sesión", "Conserva la sesión abierta en este equipo hasta que se cierre manualmente. No lo marque en equipos compartidos."],
  "rec-correo": ["Correo de recuperación", "Ingrese el correo con el que accede. Recibirá un enlace temporal para definir una nueva contraseña."],

  /* Negocio y usuarios (plataforma) */
  "neg-nombre": ["Nombre del negocio", "Nombre comercial del establecimiento afiliado. Obligatorio, hasta 100 caracteres."],
  "neg-ruc": ["RUC", "Registro Único de Contribuyentes del negocio: exactamente 11 dígitos numéricos."],
  "neg-rubro": ["Rubro", "Actividad comercial principal (por ejemplo: bodega, ferretería, librería)."],
  "neg-rep": ["Representante", "Nombre de la persona responsable o representante legal del negocio."],
  "neg-estado": ["Estado del negocio", "<em>Activo</em>: puede operar en la plataforma. <em>Inactivo</em>: sus usuarios no pueden ingresar; la información se conserva."],
  "usr-correo": ["Correo del usuario", "Será su identificador de acceso. Debe tener formato válido (nombre@dominio.pe) y no repetirse."],
  "usr-clave": ["Contraseña temporal", "Clave inicial que el usuario deberá cambiar en su primer ingreso."],
  "usr-perfil": ["Perfil", "Define las funciones permitidas: <em>administrador de plataforma</em>, <em>administrador del negocio</em> o <em>cliente</em>."],
  "usr-negocio": ["Negocio asociado", "Establecimiento al que pertenece el usuario. El administrador de plataforma no se asocia a un negocio."],

  /* Clientes */
  "cli-nombre": ["Nombres y apellidos", "Nombre completo del cliente tal como figura en su documento de identidad."],
  "cli-doc": ["Documento de identidad", "DNI (8 dígitos) o carné de extranjería. No puede repetirse para otro cliente del negocio."],
  "cli-correo": ["Correo del cliente", "Correo de contacto. También será su usuario para ingresar al portal del cliente."],
  "cli-tel": ["Teléfono", "Número de contacto del cliente (celular o fijo), solo dígitos."],
  "cli-estado": ["Estado del cliente", "<em>Activo</em>: puede comprar al crédito. <em>Inactivo</em>: no se le registran nuevas ventas; conserva su historial."],
  "cli-acceso": ["Acceso al portal", "Si se marca, se crea un usuario con perfil <em>Cliente</em> para consultar su deuda, cuotas y movimientos."],
  "cli-situacion": ["Situación de pago", "<em>Al día</em>: sin obligaciones vencidas. <em>En mora</em>: tiene al menos una obligación vencida y no pagada."],

  /* Condiciones de crédito */
  "cc-cliente": ["Cliente a configurar", "Seleccione el cliente. Las condiciones se aplican a sus nuevas ventas al crédito."],
  "cc-moneda": ["Moneda", "Moneda en que se registran las operaciones del cliente: soles (PEN) o dólares (USD)."],
  "cc-limite": ["Límite de crédito", "Monto máximo que el cliente puede adeudar en capital. Toda venta nueva debe ser menor o igual al <em>crédito disponible</em> = límite − crédito utilizado."],
  "cc-plazo": ["Plazo máximo", "Número máximo de cuotas mensuales permitido para una operación. El número de cuotas de cada venta no puede superarlo."],
  "cc-tipo": ["Tipo de tasa compensatoria", "<em>Efectiva</em>: ya incluye la capitalización del período. <em>Nominal</em>: requiere indicar su frecuencia de capitalización para convertirla."],
  "cc-tasa": ["Valor de la tasa", "Porcentaje de la tasa compensatoria. Se registra con 7 decimales (ej.: 28.5000000 %)."],
  "cc-periodo": ["Período de la tasa", "Período al que corresponde la tasa: diario, quincenal, mensual, bimestral, trimestral, cuatrimestral, semestral o anual (año de 360 días)."],
  "cc-capit": ["Capitalización", "Frecuencia con que se capitalizan los intereses. Solo se exige si la tasa es <em>nominal</em>; para tasas efectivas no aplica."],
  "cc-tipo-mora": ["Tipo de tasa moratoria", "Indica si la tasa moratoria es nominal o efectiva. La mora se calcula solo después del vencimiento y por separado del interés compensatorio."],
  "cc-mora": ["Tasa moratoria", "Porcentaje que se aplica sobre el importe vencido por los días de atraso. Se registra con 7 decimales."],
  "cc-periodo-mora": ["Período de la tasa moratoria", "Período al que corresponde la tasa moratoria (por ejemplo, mensual = 30 días)."],
  "cc-capit-mora": ["Capitalización moratoria", "Frecuencia de capitalización de la tasa moratoria; solo se exige si esta es nominal."],
  "cc-dia-corte": ["Día de corte", "Día del mes en que se cierra el ciclo. Las compras hechas hasta la hora de corte entran en el ciclo; las posteriores pasan al siguiente."],
  "cc-hora-corte": ["Hora de corte", "Hora exacta del cierre del ciclo (formato 24 h, HH:MM). Ej.: 23:59."],
  "cc-dia-pago": ["Día de pago", "Día del mes en que vence la obligación del ciclo. Pagar después de esta fecha genera interés moratorio."],
  "cc-30360": ["Convención 30/360", "Para los cálculos se usa un año comercial de 360 días y meses de 30 días."],

  /* Catálogo */
  "prd-tipo": ["Tipo", "<em>Producto</em>: bien físico que se entrega al cliente. <em>Servicio</em>: prestación del negocio (por ejemplo, reparto). Ambos pueden venderse al crédito."],
  "prd-detalle": ["Descripción completa", "Texto que ayuda a identificar el ítem: presentación, contenido o alcance del servicio. Opcional, hasta 300 caracteres."],
  "prd-desc": ["Descripción", "Nombre o descripción del producto o servicio. Obligatorio, hasta 150 caracteres."],
  "prd-prov": ["Proveedor", "Proveedor del producto, cuando corresponda. Campo opcional."],
  "prd-marca": ["Marca", "Marca comercial, cuando corresponda. Puede quedar vacía en servicios."],
  "prd-unidad": ["Unidad", "Unidad de venta: unidad, caja, saco, pack, servicio, etc."],
  "prd-img": ["Imagen", "Imagen referencial en JPG o PNG."],
  "prd-contado": ["Precio al contado", "Precio para venta en efectivo. Referencial: las ventas al crédito usan el precio para crédito."],
  "prd-credito": ["Precio para crédito", "Precio que se usa para calcular el monto de la venta al crédito (P = Σ precio para crédito × cantidad)."],
  "prd-modalidad": ["Modalidad permitida", "Cómo puede venderse al crédito: <em>Pago único</em>, <em>Cuotas mensuales</em> o <em>Ambas</em>."],
  "prd-estado": ["Estado", "Solo los productos activos pueden agregarse a una venta al crédito."],

  /* Venta al crédito */
  "v-cliente": ["Cliente", "Solo se listan clientes activos con condiciones de crédito registradas."],
  "v-fecha": ["Fecha y hora de compra", "Momento de la operación. Determina el ciclo: si es posterior a la fecha y hora de corte, la compra pasa al ciclo siguiente."],
  "v-ciclo": ["Ciclo asignado", "Ciclo de facturación al que se asigna la compra según su fecha y hora frente al corte."],
  "v-limite": ["Límite de crédito", "Monto máximo autorizado al cliente en sus condiciones de crédito."],
  "v-utilizado": ["Crédito utilizado", "Saldo de capital pendiente de las operaciones activas del cliente."],
  "v-disponible": ["Crédito disponible", "Límite − crédito utilizado. La venta se aprueba solo si su monto es menor o igual a este valor."],
  "v-producto": ["Producto o servicio", "Producto activo del catálogo. Se usa su precio para crédito."],
  "v-cantidad": ["Cantidad", "Número entero de unidades; debe ser mayor que cero."],
  "v-modalidad": ["Modalidad de pago", "<em>Pago único</em>: se cancela en la fecha de pago del ciclo. <em>Cuotas mensuales</em>: método francés con cuota constante."],
  "v-cuotas": ["Número de cuotas", "Cuotas mensuales de la operación. No puede superar el plazo máximo del cliente."],
  "v-gracia": ["Días de gracia", "Días entre la compra y la fecha de pago del ciclo asignado. En ese período no se paga y el interés se capitaliza (gracia total)."],
  "v-monto": ["Monto de la venta (P)", "Suma de precio para crédito × cantidad de cada producto. Es el capital inicial de la operación."],
  "v-tem": ["Tasa efectiva mensual", "Tasa equivalente a 30 días obtenida de la tasa del cliente: TEM = (1 + TEA)^(30/360) − 1."],
  "v-cuota": ["Cuota mensual", "Cuota constante del método francés sobre el capital luego de la gracia. La última cuota absorbe el ajuste de redondeo."],

  /* Cronograma, pagos y cuentas */
  "cr-operacion": ["Operación", "Venta al crédito en cuotas cuyo cronograma desea consultar."],
  "cr-saldo-ini": ["Saldo inicial", "Capital adeudado al inicio del período."],
  "cr-interes": ["Interés", "Saldo inicial × tasa efectiva mensual, redondeado a 2 decimales."],
  "cr-amort": ["Amortización", "Parte de la cuota que reduce el capital: cuota − interés."],
  "cr-saldo-fin": ["Saldo final", "Saldo inicial − amortización. En la última cuota queda en cero."],
  "pg-cliente": ["Cliente", "Cliente que realiza el pago."],
  "pg-obligacion": ["Obligación", "Cuota o pago único al que se aplicará el abono. Se proponen primero las obligaciones más antiguas."],
  "pg-fecha": ["Fecha real de pago", "Fecha en que el cliente paga. Si es posterior al vencimiento, se calculan días de mora (30/360)."],
  "pg-monto": ["Monto entregado", "Importe recibido. Debe ser mayor que cero."],
  "pg-exigible": ["Importe exigible", "Monto de la obligación a la fecha de vencimiento (capital + interés compensatorio)."],
  "pg-mora": ["Interés moratorio", "Se genera solo después del vencimiento: importe vencido × [(1 + tasa moratoria)^(días de atraso / días del período) − 1]. Se muestra por separado."],
  "pg-imputacion": ["Orden de imputación", "El pago se aplica en este orden: 1) interés moratorio, 2) interés compensatorio, 3) capital."],
  "cta-cliente": ["Cliente", "Seleccione el cliente para ver todos sus cargos (ventas, intereses, mora) y abonos (pagos) en orden cronológico."],
  "cta-cargos": ["Total cargos", "Suma de capital financiado, interés compensatorio y mora registrados en la cuenta."],
  "cta-abonos": ["Total abonos", "Suma de pagos aplicados a la cuenta."],
  "cta-saldo": ["Saldo pendiente", "Cargos − abonos a la fecha de referencia."],
  "ec-ciclo": ["Ciclo", "Período entre dos cortes. El listado incluye las compras registradas hasta la fecha y hora de corte."],
  "ec-corte": ["Fecha de corte", "Fecha y hora en que se cierra el ciclo y se genera el listado de pago."],
  "ec-pago": ["Fecha de pago", "Fecha límite para pagar lo exigible del ciclo sin mora."],

  /* Indicadores */
  "k-cartera": ["Capital por cobrar", "Suma del capital pendiente de las operaciones vigentes (incluye intereses de gracia capitalizados)."],
  "k-clientes": ["Clientes activos", "Clientes habilitados para comprar al crédito."],
  "k-ciclo": ["Exigible del ciclo", "Suma de cuotas y pagos únicos que vencen en la fecha de pago del ciclo actual."],
  "k-mora": ["Obligaciones vencidas", "Cuotas o pagos únicos vencidos y no pagados a la fecha de referencia."],
  "k-linea": ["Línea de crédito", "Límite de crédito autorizado por el negocio."],
  "k-deuda": ["Deuda actual", "Capital pendiente de sus operaciones, incluidos los intereses de gracia capitalizados."]
};
