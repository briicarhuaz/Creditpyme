/*
 * Fase 3C — obligaciones, pagos, mora, cuenta corriente y estados de cuenta.
 * El backend es la autoridad: esta capa solo consulta, presenta y envía datos.
 * No calcula intereses, mora, saldos ni imputaciones.
 */
import { api, url } from './api.js';
import { $, esc, money, fecha, badge, btn, activar, cabecera, tabla, kpi, campo, aviso, editar, confirmar } from './componentes.js';

const TIPOS_MOV = { VENTA: 'Venta al crédito', INTERES_COMP: 'Interés compensatorio', INTERES_MORA: 'Interés moratorio', PAGO: 'Pago' };
const MEDIOS = [['EFECTIVO', 'Efectivo'], ['TRANSFERENCIA', 'Transferencia bancaria'], ['BILLETERA_DIGITAL', 'Billetera digital (Yape/Plin)'], ['TARJETA', 'Tarjeta de débito o crédito']];
const ESTADOS = [['', 'Por pagar'], ['VENCIDA', 'Vencidas'], ['PENDIENTE', 'Pendientes sin vencer'], ['PAGADA', 'Pagadas']];
const medio = v => MEDIOS.find(m => m[0] === v)?.[1] || v;
const ayudaKpi = (label, texto) => `${esc(label)} ${CP.help(label, esc(texto))}`;
const kpiAyuda = (label, value, meta, texto) => kpi(label, value, meta).replace(`<div class="kpi__label">${esc(label)}</div>`, `<div class="kpi__label">${ayudaKpi(label, texto)}</div>`);
const cargando = target => { target.innerHTML = '<p class="subtle" role="status">Consultando al servidor…</p>'; };

/* ---------------- Exportación (solo formato de datos ya calculados por el servidor) ---------------- */

export function descargarCSV(nombre, encabezados, filas) {
  const celda = v => { const s = String(v ?? ''); return /[";\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s; };
  const texto = [encabezados, ...filas].map(f => f.map(celda).join(';')).join('\r\n');
  const enlace = document.createElement('a');
  enlace.href = URL.createObjectURL(new Blob(['﻿' + texto], { type: 'text/csv;charset=utf-8' }));
  enlace.download = nombre;
  document.body.append(enlace); enlace.click(); enlace.remove();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
}

function imprimir(zona) {
  document.body.dataset.imprimir = zona;
  const limpiar = () => { delete document.body.dataset.imprimir; removeEventListener('afterprint', limpiar); };
  addEventListener('afterprint', limpiar);
  window.print();
  setTimeout(limpiar, 1500);
}

const botonesExportar = (csv, print) => `<div class="actions export-actions">${csv ? `<button type="button" class="btn btn--secondary btn--sm" data-action="${csv}">${CP.icon('download')}Descargar CSV</button>` : ''}${print ? `<button type="button" class="btn btn--secondary btn--sm" data-action="${print}">${CP.icon('file')}Imprimir o guardar PDF</button>` : ''}</div>`;

/* ---------------- Selección de cuenta (negocio: clientes; cliente: sus cuentas) ---------------- */

async function contexto(me) {
  const esCliente = me.rol === 'CLIENTE';
  const params = new URLSearchParams(location.search);
  if (esCliente) {
    const cuentas = me.cuentas.map(c => ({ id: c.id_cliente, id_negocio: c.id_negocio, nombre: `${c.negocio} · ${c.nombres}` }));
    const elegido = cuentas.find(c => String(c.id) === params.get('cuenta')) || cuentas[0];
    return { esCliente, cuentas, elegido };
  }
  const clientes = await api('/negocio/clientes');
  const cuentas = clientes.map(c => ({ id: c.id_cliente, nombre: `${c.nombres} · ${c.documento_identidad}`, estado: c.estado_cliente }));
  const elegido = cuentas.find(c => String(c.id) === params.get('cliente')) || cuentas[0];
  return { esCliente, cuentas, elegido };
}

function selector(ctx) {
  if (!ctx.cuentas.length) return '';
  const nombre = ctx.esCliente ? 'cuenta' : 'cliente';
  return `<div class="live-select">${campo(nombre, ctx.esCliente ? 'Cuenta de crédito' : 'Cliente', { value: ctx.elegido?.id, options: ctx.cuentas.map(c => [c.id, c.nombre]), help: ctx.esCliente ? 'Cada negocio administra una cuenta independiente con sus propias condiciones.' : 'Solo se listan clientes de tu negocio. La información se consulta en el servidor.' })}</div>`;
}

function enlazarSelector(main, ctx) {
  const control = $(ctx.esCliente ? '[name=cuenta]' : '[name=cliente]', main);
  if (control) control.onchange = e => { const p = new URLSearchParams(location.search); p.set(ctx.esCliente ? 'cuenta' : 'cliente', e.target.value); p.delete('estado'); location.assign(location.pathname + '?' + p); };
}

const sinCuentas = ctx => `<div class="card"><div class="empty-state">${ctx.esCliente ? 'Todavía no tienes cuentas de crédito vinculadas. Consulta con tu negocio.' : 'Todavía no hay clientes registrados. Registra un cliente y sus condiciones de crédito para operar.'}</div></div>`;

/** Moneda por venta y moneda vigente de la cuenta, tal como las devuelve el servidor. */
async function monedas(ctx) {
  const id = ctx.elegido.id;
  if (ctx.esCliente) {
    const [ventas, condicion] = await Promise.all([api('/cliente/ventas?id_negocio=' + ctx.elegido.id_negocio), api(`/cliente/cuentas/${id}/condicion`).catch(() => null)]);
    const propias = ventas.filter(v => v.id_cliente === id);
    return { porVenta: new Map(propias.map(v => [v.id_venta, v.moneda])), modalidad: new Map(propias.map(v => [v.id_venta, v.modalidad_financiamiento])), cuenta: condicion?.moneda || propias[0]?.moneda || 'PEN', condicion };
  }
  const [ventas, condiciones] = await Promise.all([api('/negocio/ventas?id_cliente=' + id), api(`/negocio/clientes/${id}/condiciones`)]);
  const condicion = condiciones.find(c => c.estado_condicion === 'ACTIVA') || null;
  const propias = ventas.filter(v => v.id_cliente === id);
  return { porVenta: new Map(propias.map(v => [v.id_venta, v.moneda])), modalidad: new Map(propias.map(v => [v.id_venta, v.modalidad_financiamiento])), cuenta: condicion?.moneda || propias[0]?.moneda || 'PEN', condicion };
}

/* ---------------- Obligaciones, mora y pagos ---------------- */

function filaObligacion(o, moneda, esCliente) {
  const mora = o.estado === 'PAGADA'
    ? (o.pago ? money(o.pago.monto_interes_moratorio, moneda) : '—')
    : (o.vencida ? `${money(o.interes_moratorio, moneda)}<div class="cell-sub">${o.dias_mora} días de atraso</div>` : money(0, moneda));
  const accion = o.estado === 'PAGADA'
    ? btn('Ver pago', 'ver-pago', o.id_obligacion)
    : (esCliente ? '<span class="subtle">Paga en tu negocio</span>' : btn('Registrar pago', 'pagar', o.id_obligacion, false));
  return [
    `${esCliente ? 'Compra' : 'Venta'} #${o.id_venta}<div class="cell-sub">${o.tipo_obligacion === 'CUOTA' ? 'Cuota ' + o.numero_cuota : 'Pago único'}</div>`,
    fecha(o.fecha_vencimiento), money(o.amortizacion, moneda), money(o.interes_compensatorio, moneda), mora,
    o.estado === 'PAGADA' ? (o.pago ? `Pagado<div class="cell-sub">${fecha(o.pago.fecha_pago)}</div>` : 'Pagado') : `<b>${money(o.total_exigible, moneda)}</b>`,
    badge(o.estado), accion,
  ];
}

function resumenCuenta(r, moneda, condicion, esCliente) {
  // AUD-14: lo exigible a la fecha (vencido o que vence hoy, con mora) se distingue del total del cronograma.
  // AUD-02: la línea y el disponible se expresan en la moneda de la condición vigente.
  const mc = r.moneda_cuenta || moneda, t = r.totales;
  return `<section class="card stat-strip stat-strip--4">${kpiAyuda('Exigible a la fecha', money(t.exigible_a_la_fecha, moneda), `Vencido o vence hoy · al ${fecha(r.fecha_liquidacion)}`, 'Obligaciones vencidas o que vencen hoy: capital, interés compensatorio e interés moratorio calculados por el servidor a la fecha local del negocio.')}${kpiAyuda('Interés moratorio', money(t.moratorio, moneda), 'Ya sumado en el importe vencido', `Se calcula desde el día siguiente al vencimiento con la tasa moratoria original de cada ${esCliente ? 'compra' : 'venta'} (convención 30/360).`)}${kpiAyuda('Total pendiente del cronograma', money(t.total_exigible, moneda), Number(t.por_vencer) > 0 ? `${money(t.por_vencer, moneda)} vencen más adelante` : 'Sin cuotas por vencer', 'Suma de todas las obligaciones no pagadas, incluidas las cuotas con vencimiento posterior. Una cuota futura puede pagarse por adelantado, pero todavía no es exigible.')}${kpiAyuda('Crédito disponible', r.credito_disponible == null ? 'Sin condición' : money(r.credito_disponible, mc), `Utilizado ${money(r.credito_utilizado, mc)}${condicion ? ' · límite ' + money(condicion.limite_credito, mc) : ''}`, 'Límite de crédito vigente menos el capital financiado pendiente de pago, en la moneda de la condición vigente.')}</section>`;
}

const filaPago = (p, moneda, modalidad, esCliente) => [
  `#${p.id_pago}<div class="cell-sub">${fecha(p.fecha_pago)}</div>`, `${esCliente ? 'Compra' : 'Venta'} #${p.id_venta} · ${modalidad === 'CUOTAS' ? 'cuota ' + p.numero_cuota : 'pago único'}`, esc(medio(p.medio_pago)),
  money(p.monto_pagado, moneda), money(p.monto_interes_moratorio, moneda), money(p.monto_interes_compensatorio, moneda), money(p.monto_capital, moneda), money(p.excedente, moneda),
];
const ENC_PAGOS = ['Pago / fecha', 'Obligación', 'Medio', 'Entregado', 'A mora', 'A interés', 'A capital', 'Vuelto'];

function detallePago(p, moneda) {
  return `<ol class="imput col-12"><li>Interés moratorio <span class="num">${money(p.monto_interes_moratorio, moneda)}</span></li><li>Interés compensatorio <span class="num">${money(p.monto_interes_compensatorio, moneda)}</span></li><li>Capital <span class="num">${money(p.monto_capital, moneda)}</span></li></ol><div class="imput-total col-12"><span>Monto entregado</span><span>${money(p.monto_pagado, moneda)}</span></div><p class="col-12 subtle mt-16">Vuelto devuelto: ${money(p.excedente, moneda)} · Medio: ${esc(medio(p.medio_pago))} · Registrado el ${fecha(p.fecha_pago)}.</p>`;
}

export async function obligaciones(main, me) {
  const ctx = await contexto(me);
  const titulo = ctx.esCliente ? 'Mis obligaciones y pagos' : 'Obligaciones y pagos';
  const sub = ctx.esCliente ? 'Cuotas pendientes, vencidas y pagadas, con la mora calculada por tu negocio a la fecha.' : 'Liquidación al día, registro de pagos completos e historial de cobros del cliente.';
  if (!ctx.elegido) { main.innerHTML = cabecera(titulo, sub) + sinCuentas(ctx); return; }
  const filtro = new URLSearchParams(location.search).get('estado') || '';
  const q = filtro ? '?estado=' + filtro : '';
  const [cuentaR, historial, mon] = await Promise.all([
    ctx.esCliente ? api(`/cliente/obligaciones?id_negocio=${ctx.elegido.id_negocio}${filtro ? '&estado=' + filtro : ''}`).then(l => l.find(c => c.id_cliente === ctx.elegido.id)) : api(`/negocio/clientes/${ctx.elegido.id}/obligaciones${q}`),
    ctx.esCliente ? api('/cliente/pagos?id_negocio=' + ctx.elegido.id_negocio) : api(`/negocio/clientes/${ctx.elegido.id}/pagos`),
    monedas(ctx),
  ]);
  const r = cuentaR || { obligaciones: [], totales: { total_exigible: 0, moratorio: 0 }, credito_utilizado: 0, credito_disponible: null, fecha_liquidacion: null };
  const moneda = id => mon.porVenta.get(id) || mon.cuenta;
  const pagos = historial.filter(p => !ctx.esCliente || p.id_negocio === ctx.elegido.id_negocio);
  const orden = { VENCIDA: 0, PENDIENTE: 1, PAGADA: 2 };
  const filas = [...r.obligaciones].sort((a, b) => orden[a.estado] - orden[b.estado] || a.fecha_vencimiento.localeCompare(b.fecha_vencimiento) || a.id_obligacion - b.id_obligacion);
  const vencidas = r.obligaciones.filter(o => o.estado === 'VENCIDA').length;
  main.innerHTML = cabecera(titulo, sub) + selector(ctx) + resumenCuenta(r, mon.cuenta, mon.condicion, ctx.esCliente)
    + (vencidas ? `<div class="alert alert--warn mt-16" role="status">${CP.icon('alert')}<div>${vencidas} obligación(es) vencida(s). La mora sigue aumentando hasta que se registre el pago completo.</div></div>` : '')
    + `<div class="section-head mt-24"><h2>Obligaciones</h2><div class="filtro-estado" role="group" aria-label="Filtrar por estado">${ESTADOS.map(([v, t]) => `<button type="button" class="chip ${v === filtro ? 'is-active' : ''}" data-action="filtro" data-id="${v}" aria-pressed="${v === filtro}">${t}</button>`).join('')}</div></div>`
    + tabla(['Obligación', 'Vencimiento', 'Capital', 'Interés comp.', 'Interés moratorio', 'Exigible / pagado', 'Estado', 'Acción'], filas.map(o => filaObligacion(o, moneda(o.id_venta), ctx.esCliente)), 'tabla-obligaciones')
    + `<div class="section-head mt-24"><h2>Historial de pagos</h2>${botonesExportar('csv-pagos')}</div>`
    + tabla(ENC_PAGOS, pagos.map(p => filaPago(p, moneda(p.id_venta), mon.modalidad.get(p.id_venta), ctx.esCliente)), 'tabla-pagos');
  enlazarSelector(main, ctx);
  const recargar = () => obligaciones(main, me).then(activar);
  main.onclick = async e => {
    const b = e.target.closest('[data-action]'); if (!b || b.disabled) return;
    const id = Number(b.dataset.id), o = r.obligaciones.find(x => x.id_obligacion === id);
    try {
      if (b.dataset.action === 'filtro') { const p = new URLSearchParams(location.search); if (b.dataset.id) p.set('estado', b.dataset.id); else p.delete('estado'); history.replaceState(null, '', location.pathname + '?' + p); cargando($('#tabla-obligaciones')); await recargar(); }
      else if (b.dataset.action === 'ver-pago' && o?.pago) editar(`Pago de la ${ctx.esCliente ? 'compra' : 'venta'} #${o.id_venta}, ${o.tipo_obligacion === 'CUOTA' ? 'cuota ' + o.numero_cuota : 'pago único'}`, detallePago(o.pago, moneda(o.id_venta)) + `<p class="col-12 subtle">Días de atraso al pagar: ${o.dias_mora ?? 0}.</p>`, async () => {}, () => {}, { soloLectura: true });
      else if (b.dataset.action === 'pagar') await registrarPago(id, moneda(o.id_venta), ctx, recargar);
      else if (b.dataset.action === 'csv-pagos') descargarCSV(`pagos-cliente-${ctx.elegido.id}.csv`, ['id_pago', 'fecha_pago', 'id_venta', 'numero_cuota', 'medio_pago', 'monto_entregado', 'interes_moratorio', 'interes_compensatorio', 'capital', 'vuelto'], pagos.map(p => [p.id_pago, p.fecha_pago, p.id_venta, p.numero_cuota, p.medio_pago, p.monto_pagado, p.monto_interes_moratorio, p.monto_interes_compensatorio, p.monto_capital, p.excedente]));
    } catch (err) { aviso($('#aviso-pagina'), err.message, true); }
  };
}

async function registrarPago(id, moneda, ctx, recargar) {
  // Liquidación fresca del servidor: el exigible puede variar entre la lista y el pago.
  const o = await api('/negocio/obligaciones/' + id);
  if (o.estado === 'PAGADA') { aviso($('#aviso-pagina'), 'Esta obligación ya fue pagada. Se actualizará la vista.', true); await recargar(); return; }
  let resultado = null;
  const form = editar(`Registrar pago · venta #${o.id_venta}, ${o.tipo_obligacion === 'CUOTA' ? 'cuota ' + o.numero_cuota : 'pago único'}`,
    `<div class="col-12"><p class="subtle">Liquidación del servidor al día de hoy. Vence: ${fecha(o.fecha_vencimiento)}${o.vencida ? ` · <b class="text-bad">${o.dias_mora} días de atraso</b>` : ''}.</p><ol class="imput mt-16"><li>Interés moratorio <span class="num">${money(o.interes_moratorio ?? 0, moneda)}</span></li><li>Interés compensatorio <span class="num">${money(o.interes_compensatorio, moneda)}</span></li><li>Capital <span class="num">${money(o.amortizacion, moneda)}</span></li></ol><div class="imput-total"><span>Total exigible</span><span>${money(o.total_exigible, moneda)}</span></div></div>`
    + campo('monto_entregado', 'Monto entregado', { type: 'number', min: o.total_exigible, step: '0.01', max: '9999999999.99', value: o.total_exigible, required: true, inputmode: 'decimal', help: 'Debe cubrir el total exigible: no se aceptan pagos parciales. Si entregas más, el servidor calcula el vuelto.' })
    + campo('medio_pago', 'Medio de pago', { options: MEDIOS, value: 'EFECTIVO', required: true, help: 'Forma en que el cliente entregó el dinero. Se guarda en el historial y en la auditoría.' })
    + `<p class="col-12 subtle">Orden de imputación: interés moratorio, interés compensatorio y capital. Al confirmar se actualizan el saldo, la cuenta corriente y el crédito disponible.</p>`,
    async d => {
      try { resultado = await api(`/negocio/obligaciones/${id}/pagos`, { method: 'POST', body: { monto_entregado: d.monto_entregado, medio_pago: d.medio_pago } }); }
      catch (err) {
        if (err.codigo === 'PAGO_RECHAZADO' && err.message.includes('PAGO_PARCIAL')) err.message = `Pago rechazado: no se aceptan pagos parciales. ${err.message.replace('PAGO_PARCIAL', 'Detalle del servidor:')}`;
        else if (err.codigo === 'PAGO_RECHAZADO' && err.message.includes('OBLIGACION_YA_PAGADA')) err.message = 'Pago rechazado: la obligación ya fue pagada. Cierra este panel para ver el estado actualizado.';
        throw err;
      }
    },
    async () => {
      await recargar();
      if (resultado) aviso($('#aviso-pagina'), `Pago #${resultado.id_pago} registrado: ${money(resultado.monto_interes_moratorio, moneda)} a mora, ${money(resultado.monto_interes_compensatorio, moneda)} a interés y ${money(resultado.monto_capital, moneda)} a capital. Vuelto: ${money(resultado.excedente, moneda)}. Crédito disponible: ${resultado.credito_disponible == null ? '—' : money(resultado.credito_disponible, moneda)}.${resultado.estado_venta === 'CANCELADA' ? ' La venta quedó cancelada.' : ''}`);
    });
  $('.form-actions .btn', form).textContent = 'Confirmar pago';
  form.elements.monto_entregado.addEventListener('input', e => {
    const v = e.target.value;
    e.target.setCustomValidity(v && Number(v) < Number(o.total_exigible) ? `El pago debe ser completo: mínimo ${o.total_exigible}.` : '');
  });
  return ctx;
}

/* ---------------- Cuenta corriente ---------------- */

export async function cuentaCorriente(main, me) {
  const ctx = await contexto(me);
  const titulo = ctx.esCliente ? 'Mi cuenta corriente' : 'Cuenta corriente';
  const sub = ctx.esCliente ? 'Movimientos de tu cuenta en orden cronológico: compras e intereses como cargos y pagos como abonos, con el saldo de cada movimiento.' : 'Movimientos en orden cronológico: ventas e intereses como cargos y pagos como abonos, con el saldo registrado por el servidor.';
  if (!ctx.elegido) { main.innerHTML = cabecera(titulo, sub) + sinCuentas(ctx); return; }
  const [movs, mon, oblig] = await Promise.all([
    ctx.esCliente ? api('/cliente/movimientos?id_negocio=' + ctx.elegido.id_negocio) : api(`/negocio/clientes/${ctx.elegido.id}/movimientos`),
    monedas(ctx),
    ctx.esCliente ? api('/cliente/obligaciones?id_negocio=' + ctx.elegido.id_negocio).then(l => l.find(c => c.id_cliente === ctx.elegido.id)) : api(`/negocio/clientes/${ctx.elegido.id}/obligaciones`),
  ]);
  const propios = movs.filter(m => m.id_cliente === ctx.elegido.id);
  // AUD-01: cada movimiento conserva la moneda de su operación; el saldo, la del último movimiento.
  const moneda = mon.cuenta, ultimo = propios.at(-1), saldoMon = ultimo?.moneda || moneda;
  main.innerHTML = cabecera(titulo, sub) + selector(ctx)
    + `<section class="card stat-strip">${kpiAyuda('Saldo de la cuenta', money(ultimo?.saldo_resultante ?? 0, saldoMon), ultimo ? 'Último movimiento: ' + fecha(ultimo.fecha) : 'Sin movimientos', 'Saldo resultante del último movimiento registrado: cargos menos abonos. La mora se carga al momento del pago.')}${kpiAyuda('Crédito utilizado', money(oblig?.credito_utilizado ?? 0, moneda), 'Capital pendiente', 'Capital financiado aún no pagado.')}${kpiAyuda('Crédito disponible', oblig?.credito_disponible == null ? 'Sin condición' : money(oblig.credito_disponible, moneda), mon.condicion ? 'Límite ' + money(mon.condicion.limite_credito, moneda) : '', 'Límite vigente menos crédito utilizado.')}</section>`
    + `<div class="section-head"><h2>Movimientos</h2>${botonesExportar('csv-movs', 'imprimir-movs')}</div><div id="zona-movimientos">`
    + tabla(['Fecha', 'Movimiento', 'Referencia', 'Cargo', 'Abono', 'Saldo'], propios.map(m => [fecha(m.fecha), esc(ctx.esCliente && m.tipo_movimiento === 'VENTA' ? 'Compra al crédito' : TIPOS_MOV[m.tipo_movimiento] || m.tipo_movimiento), m.id_pago ? `Pago #${m.id_pago}` : m.id_venta ? `${ctx.esCliente ? 'Compra' : 'Venta'} #${m.id_venta}` : '—', m.tipo_movimiento === 'PAGO' ? '' : money(m.monto, m.moneda), m.tipo_movimiento === 'PAGO' ? money(m.monto, m.moneda) : '', `<b>${money(m.saldo_resultante, m.moneda)}</b>`]), 'tabla-movimientos') + '</div>';
  enlazarSelector(main, ctx);
  main.onclick = e => {
    const b = e.target.closest('[data-action]'); if (!b) return;
    if (b.dataset.action === 'csv-movs') descargarCSV(`cuenta-corriente-${ctx.elegido.id}.csv`, ['id_movimiento', 'fecha', 'tipo', 'id_venta', 'id_pago', 'monto', 'saldo_resultante', 'moneda'], propios.map(m => [m.id_movimiento, m.fecha, m.tipo_movimiento, m.id_venta ?? '', m.id_pago ?? '', m.monto, m.saldo_resultante, m.moneda]));
    if (b.dataset.action === 'imprimir-movs') imprimir('movimientos');
  };
}

/* ---------------- Estados de cuenta (historial de cortes) ---------------- */

function detalleEstado(e, moneda, nombre, esCliente) {
  const moras = e.detalles.filter(d => Number(d.interes_moratorio) > 0);
  return `<div class="card" id="zona-estado"><div class="card__body"><div class="section-head"><div><div class="eyebrow">Estado de cuenta #${e.id_estado_cuenta}</div><h2>${esc(nombre)}</h2></div>${botonesExportar('csv-estado', 'imprimir-estado')}</div><dl class="estado-datos mt-16"><div><dt>Fecha y hora de corte</dt><dd>${fecha(e.fecha_corte)}</dd></div><div><dt>Fecha de pago</dt><dd>${fecha(e.fecha_pago)}</dd></div><div><dt>Moneda</dt><dd>${esc(e.moneda || moneda)}</dd></div><div><dt>Generado</dt><dd>${fecha(e.fecha_generacion)}</dd></div></dl></div></div>`
    + `<h3 class="mt-24">${esCliente ? 'Compras' : 'Ventas'} del ciclo</h3><div class="mt-16">${tabla(['N.º', esCliente ? 'Compra' : 'Venta', 'Vencimiento', 'Capital', 'Interés compensatorio', 'Interés moratorio', 'Total'], e.detalles.map(d => [String(d.orden), `${fecha(d.fecha_compra)}<div class="cell-sub">${esCliente ? 'Compra' : 'Venta'} #${d.id_venta} · obligación #${d.id_obligacion}</div>`, fecha(d.fecha_vencimiento), money(d.capital, moneda), money(d.interes_compensatorio, moneda), Number(d.interes_moratorio) > 0 ? `${money(d.interes_moratorio, moneda)}<div class="cell-sub">Ver ítem de mora</div>` : money(d.interes_moratorio, moneda), `<b>${money(d.total, moneda)}</b>`]), 'tabla-detalle-estado')}</div>`
    + (moras.length ? `<h3 class="mt-24">Intereses por mora</h3><div class="mt-16">${tabla(['Ítem', esCliente ? 'Compra' : 'Venta', 'Vencimiento', 'Días de mora', 'Interés moratorio'], moras.map(d => [`Intereses por mora de la obligación #${d.id_obligacion}`, `${esCliente ? 'Compra' : 'Venta'} #${d.id_venta}`, fecha(d.fecha_vencimiento), String(d.dias_mora), `<b>${money(d.interes_moratorio, moneda)}</b>`]), 'tabla-mora-estado')}</div>` : '')
    + `<section class="card stat-strip stat-strip--4 mt-16">${kpi('Capital', money(e.total_capital, moneda))}${kpi('Interés compensatorio', money(e.total_compensatorio, moneda))}${kpi('Interés moratorio', money(e.total_moratorio, moneda))}${kpi('Total a pagar', money(e.total_pagar, moneda), 'Hasta la fecha de pago')}</section>`
    + `<p class="subtle mt-16">Fotografía histórica al corte: no cambia con pagos posteriores. Para el exigible actualizado consulta Obligaciones y pagos.</p>`;
}

export async function estadosCuenta(main, me) {
  const ctx = await contexto(me);
  const titulo = ctx.esCliente ? 'Mis estados de cuenta' : 'Estados de cuenta';
  const sub = 'Historial de cortes del ciclo con el detalle exigible a cada fecha de pago.';
  const accion = ctx.esCliente ? '' : btn('Generar cortes vencidos', 'cortes', '', false);
  if (!ctx.elegido) { main.innerHTML = cabecera(titulo, sub, accion) + sinCuentas(ctx); return; }
  const [lista, mon] = await Promise.all([
    ctx.esCliente ? api('/cliente/estados-cuenta?id_negocio=' + ctx.elegido.id_negocio) : api(`/negocio/clientes/${ctx.elegido.id}/estados-cuenta`),
    monedas(ctx),
  ]);
  const propios = lista.filter(e => e.id_cliente === ctx.elegido.id);
  const elegido = new URLSearchParams(location.search).get('estado');
  main.innerHTML = cabecera(titulo, sub, accion) + selector(ctx)
    + `<div class="section-head"><h2>Historial de cortes</h2></div>`
    + tabla(['Estado', 'Corte', 'Fecha de pago', 'Capital', 'Interés comp.', 'Interés moratorio', 'Total a pagar', 'Detalle'], propios.map(e => { const m = e.moneda || mon.cuenta; return [`#${e.id_estado_cuenta}`, fecha(e.fecha_corte), fecha(e.fecha_pago), money(e.total_capital, m), money(e.total_compensatorio, m), money(e.total_moratorio, m), `<b>${money(e.total_pagar, m)}</b>`, btn('Ver detalle', 'ver', e.id_estado_cuenta)]; }), 'tabla-estados')
    + (propios.length ? '' : `<p class="subtle mt-16">${ctx.esCliente ? 'Los estados se generan al cierre de cada ciclo de facturación de tu negocio.' : 'Los estados se generan al pasar la fecha y hora de corte. Usa «Generar cortes vencidos» o la tarea programada del servidor.'}</p>`)
    + `<section id="detalle-estado" class="mt-24"></section>`;
  enlazarSelector(main, ctx);
  let actual = null;
  const ver = async id => {
    const zona = $('#detalle-estado'); cargando(zona);
    try {
      actual = await api(ctx.esCliente ? `/cliente/estados-cuenta/${id}?id_negocio=${ctx.elegido.id_negocio}` : `/negocio/estados-cuenta/${id}`);
      zona.innerHTML = detalleEstado(actual, actual.moneda || mon.cuenta, ctx.elegido.nombre, ctx.esCliente);
      const p = new URLSearchParams(location.search); p.set('estado', id); history.replaceState(null, '', location.pathname + '?' + p);
      activar(); zona.scrollIntoView({ block: 'start' });
    } catch (err) { aviso(zona, err.message, true); }
  };
  main.onclick = async e => {
    const b = e.target.closest('[data-action]'); if (!b || b.disabled) return;
    if (b.dataset.action === 'ver') await ver(b.dataset.id);
    else if (b.dataset.action === 'imprimir-estado') imprimir('estado');
    else if (b.dataset.action === 'csv-estado' && actual) {
      const m = actual.moneda || mon.cuenta;
      descargarCSV(`estado-cuenta-${actual.id_estado_cuenta}.csv`, ['orden', 'id_venta', 'fecha_compra', 'id_obligacion', 'fecha_vencimiento', 'capital', 'interes_compensatorio', 'dias_mora', 'interes_moratorio', 'total', 'moneda'],
        [...actual.detalles.map(d => [d.orden, d.id_venta, d.fecha_compra, d.id_obligacion, d.fecha_vencimiento, d.capital, d.interes_compensatorio, d.dias_mora, d.interes_moratorio, d.total, m]), ['TOTAL', '', '', '', actual.fecha_pago, actual.total_capital, actual.total_compensatorio, '', actual.total_moratorio, actual.total_pagar, m]]);
    } else if (b.dataset.action === 'cortes') {
      let r = null;
      confirmar('Se recuperarán los cortes vencidos de todos los clientes activos de tu negocio con el reloj del servidor. Los estados existentes no se modifican. ¿Continuar?',
        async () => { r = await api('/negocio/cortes', { method: 'POST' }); },
        async () => { await estadosCuenta(main, me); activar(); if (r) aviso($('#aviso-pagina'), `Cortes procesados: ${r.generados.length} estado(s) nuevo(s), ${r.existentes} ya existente(s) y ${r.sin_deuda} ciclo(s) sin deuda.`); });
    }
  };
  if (elegido && propios.some(e => String(e.id_estado_cuenta) === elegido)) await ver(elegido);
}

/* ---------------- Resumen financiero del cliente (portal) ---------------- */

export async function resumenCliente(me) {
  const filas = await api('/cliente/obligaciones');
  return filas.map(r => {
    const cuenta = me.cuentas.find(c => c.id_cliente === r.id_cliente);
    const vencidas = r.obligaciones.filter(o => o.estado === 'VENCIDA').length;
    const proxima = r.obligaciones.filter(o => o.estado !== 'PAGADA').sort((a, b) => a.fecha_vencimiento.localeCompare(b.fecha_vencimiento))[0];
    return { id_cliente: r.id_cliente, negocio: cuenta?.negocio || r.nombre_comercial, exigible: r.totales.exigible_a_la_fecha, pendiente: r.totales.total_exigible, vencidas, proxima, disponible: r.credito_disponible, utilizado: r.credito_utilizado, moneda: r.moneda_cuenta };
  });
}

export { url };
