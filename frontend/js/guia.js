/* Fase 3D — asistencia funcional por perfil y pantalla. Textos estáticos, sin datos. */
const G = {
  PLATAFORMA: {
    _: ['Administración de la plataforma', ['Afilia negocios y asigna su administrador.', 'Crea cuentas de plataforma o de negocio con clave temporal: la persona debe cambiarla al ingresar.', 'Las cuentas de cliente las habilita cada negocio desde la ficha del cliente.']],
    'panel-plataforma': ['Resumen', ['Conteos reales de negocios y usuarios registrados.']],
    negocios: ['Negocios afiliados', ['«Afiliar negocio» registra el establecimiento y su administrador (cuenta existente o nueva).', 'El RUC no cambia después de la afiliación.', 'Dar de baja conserva el historial; el negocio deja de operar hasta reactivarlo.']],
    usuarios: ['Usuarios y accesos', ['«Restablecer clave» asigna una clave temporal y revoca las sesiones abiertas de esa persona.', 'Desactivar impide el ingreso sin borrar datos.']],
  },
  NEGOCIO: {
    _: ['Operación del negocio', ['Recorrido habitual: registrar cliente → condiciones de crédito → catálogo → venta → cronograma → pagos → estados de cuenta.', 'Todos los importes, intereses, mora y saldos los calcula el servidor; la pantalla solo los muestra.', 'Cada venta conserva la condición y el calendario vigentes al venderse.']],
    panel: ['Inicio', ['Resumen de clientes, catálogo, ventas y cobranza del negocio.']],
    clientes: ['Clientes', ['El estado ACTIVO habilita compras; el acceso al portal es independiente.', '«Portal» crea la cuenta del cliente con clave temporal o invita una cuenta existente.', 'Si un cliente olvida su contraseña, usa «Portal → Restablecer contraseña temporal».']],
    condiciones: ['Condiciones de crédito', ['Cada registro crea una versión nueva; no modifica ventas anteriores.', 'Tasas en porcentaje (28.5 = 28,5 %). La tasa nominal requiere capitalización.', 'El día de corte y de pago definen el ciclo de los estados de cuenta.']],
    productos: ['Catálogo', ['El precio para crédito es el que usa el servidor al vender.', 'La modalidad permitida limita si el producto se vende en pago único, cuotas o ambas.']],
    venta: ['Nueva venta', ['«Calcular y validar» consulta al servidor sin guardar nada.', '«Confirmar venta» revalida precios y crédito y registra la venta una sola vez, aunque se pulse dos veces.']],
    cronograma: ['Ventas y cronogramas', ['Cada cronograma se muestra con las condiciones originales de la venta.']],
    pagos: ['Obligaciones y pagos', ['«Por pagar» muestra cuotas pendientes y vencidas, con la mora liquidada a la fecha local del negocio.', 'Solo se admiten pagos completos: el monto entregado debe cubrir el total exigible. Si es mayor, se registra el vuelto.', 'Imputación: primero interés moratorio, luego interés compensatorio y al final capital.', 'Al registrar el pago se actualizan la cuenta corriente, el crédito utilizado y el disponible.']],
    'cuenta-corriente': ['Cuenta corriente', ['Ventas, intereses y mora son cargos; los pagos son abonos.', 'El saldo es el registrado por el servidor en cada movimiento.', 'Puedes descargar los movimientos en CSV o imprimirlos.']],
    'estado-cuenta': ['Estados de cuenta', ['Cada estado es una fotografía al corte del ciclo y no cambia con pagos posteriores.', '«Generar cortes vencidos» recupera los cortes pendientes de todos tus clientes activos; no duplica estados existentes.', 'Para el exigible actualizado consulta Obligaciones y pagos.', '«Imprimir o guardar PDF» usa el diálogo de impresión del navegador.']],
  },
  CLIENTE: {
    _: ['Tu portal', ['Consultas solo las cuentas que los negocios vincularon a tu nombre.', 'Los pagos se registran en el negocio; aquí ves el resultado.', 'Si olvidas tu contraseña, solicita una clave temporal al negocio.']],
    portal: ['Resumen', ['Exigible, obligaciones vencidas y crédito disponible por cada negocio.', 'Puedes aceptar o rechazar invitaciones de otros negocios.']],
    cuotas: ['Mis compras y cuotas', ['Cronograma de cada compra con sus condiciones originales.']],
    'obligaciones-cliente': ['Mis obligaciones y pagos', ['Cuotas pendientes, vencidas y pagadas, con la mora calculada a hoy.', 'El historial muestra cómo se aplicó cada pago: mora, interés y capital.']],
    'cuenta-corriente-cliente': ['Mi cuenta corriente', ['Cargos y abonos de tu cuenta con el saldo después de cada movimiento.']],
    'estado-cuenta-cliente': ['Mis estados de cuenta', ['Un estado por cada cierre de ciclo, con el detalle a pagar hasta la fecha de pago.']],
  },
};
const esc = v => CP.esc(v ?? '');
export function guia(rol, page) {
  const general = G[rol]?._, propia = G[rol]?.[page];
  const bloque = ([t, items]) => `<h3>${esc(t)}</h3><ul>${items.map(i => `<li>${esc(i)}</li>`).join('')}</ul>`;
  return `<div class="col-12 guia">${propia ? bloque(propia) : ''}${general ? bloque(general) : ''}<h3>Sesión y seguridad</h3><ul><li>La sesión expira automáticamente; se avisa unos minutos antes y luego se solicita ingresar de nuevo.</li><li>Cerrar sesión revoca el acceso en el servidor.</li><li>Los botones «?» junto a cada campo explican el dato solicitado.</li></ul></div>`;
}
