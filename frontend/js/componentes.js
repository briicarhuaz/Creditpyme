import { url } from './api.js';
export const esc = value => CP.esc(value ?? '');
export const $ = (selector, base = document) => base.querySelector(selector);
export const money = (value, moneda = 'PEN') => value == null ? '—' : new Intl.NumberFormat('es-PE', { style: 'currency', currency: moneda }).format(value);
export const fecha = value => value ? (value.includes('T') ? new Intl.DateTimeFormat('es-PE', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Lima' }).format(new Date(value)) : value.split('-').reverse().join('/')) : '—';
export const badge = estado => CP.badge(({ ACTIVO: 'Activo', INACTIVO: 'Inactivo', VIGENTE: 'Vigente', PAGADA: 'Pagada', VENCIDA: 'Vencida', PENDIENTE: 'Pendiente', CANCELADA: 'Cancelada' })[estado] || estado);
export const btn = (text, action, id = '', secondary = true) => `<button type="button" class="btn btn--${secondary ? 'secondary' : 'primary'} btn--sm" data-action="${action}" data-id="${esc(id)}">${esc(text)}</button>`;
export const link = (text, path) => `<a class="btn btn--secondary btn--sm" href="${url(path)}">${esc(text)}</a>`;
const unidadTabla = (cantidad, unidad) => cantidad === 1 ? ({ registros: 'registro', usuarios: 'usuario', clientes: 'cliente', ítems: 'ítem' }[unidad] || unidad) : unidad;
export function activar() { CP.expand(document); CP_MARCA.pintar(document); }
export function cabecera(title, subtitle, action = '') {
  return `<div class="page-head"><div><div class="breadcrumb">CreditPyme / ${esc(title)}</div><h1>${esc(title)}</h1><p>${esc(subtitle)}</p></div><div class="page-head__actions">${action}</div></div><div id="aviso-pagina" aria-live="polite"></div>`;
}
// Filtros opcionales (prototipo aprobado): [{clave, etiqueta, opciones:[[valor,texto]], segmentado}]. Cada fila
// puede ser un arreglo de celdas o {celdas, datos:{clave:valor}}; los filtros se combinan con la búsqueda.
export function tabla(headers, rows, id = 'tabla-datos', { filtros = [], placeholder = 'Buscar…', unidad = 'registros', vacio = 'Todavía no hay registros. Los datos guardados aparecerán aquí.' } = {}) {
  const filas = rows.map(r => Array.isArray(r) ? { celdas: r, datos: {} } : r);
  const controles = filtros.map(f => f.segmentado
    ? `<div class="segmented" role="group" aria-label="${esc(f.etiqueta)}" data-tabla-filtro="${esc(f.clave)}" data-tabla="#${id}"><button type="button" aria-pressed="true" data-value="">Todos</button>${f.opciones.map(([v,t]) => `<button type="button" aria-pressed="false" data-value="${esc(v)}">${esc(t)}</button>`).join('')}</div>`
    : `<select class="select" aria-label="${esc(f.etiqueta)}" data-tabla-filtro="${esc(f.clave)}" data-tabla="#${id}"><option value="">${esc(f.todos || 'Todos')}</option>${f.opciones.map(([v,t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('')}</select>`).join('');
  const cuerpo = filas.length ? filas.map(({ celdas, datos, id }) => `<tr ${id != null ? `data-id="${esc(id)}" class="fila-seleccionable" ` : ''}${Object.entries(datos || {}).map(([k,v]) => `data-f-${esc(k)}="${esc(v)}"`).join(' ')}>${celdas.map((cell, i) => `<td data-label="${esc(headers[i])}"><div class="cell-value">${cell}</div></td>`).join('')}</tr>`).join('') : `<tr><td colspan="${headers.length}"><div class="empty-state">${esc(vacio)}</div></td></tr>`;
  return `<div class="card card--flush"><div class="table-toolbar"><label class="search">${CP.icon('search')}<input class="input" type="search" aria-label="Buscar en la tabla" placeholder="${esc(placeholder)}" data-buscar="#${id}"></label>${controles}<span class="subtle" data-cuenta="#${id}">${filas.length} ${esc(unidadTabla(filas.length, unidad))}</span></div><div class="table-wrap"><table class="table table--stack"><thead><tr>${headers.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody id="${id}" data-unidad="${esc(unidad)}">${cuerpo}</tbody></table></div></div>`;
}
function filtrarTabla(sel) {
  const tbody = document.querySelector(sel); if (!tbody) return;
  const q = (document.querySelector(`[data-buscar="${sel}"]`)?.value || '').trim().toLowerCase();
  const activos = [...document.querySelectorAll(`[data-tabla="${sel}"]`)].map(el => [el.dataset.tablaFiltro, el.tagName === 'SELECT' ? el.value : (el.querySelector('[aria-pressed="true"]')?.dataset.value || '')]).filter(([, v]) => v);
  const filas = [...tbody.querySelectorAll(':scope > tr')].filter(tr => !tr.querySelector('.empty-state'));
  let visibles = 0;
  for (const tr of filas) {
    const ok = (!q || tr.textContent.toLowerCase().includes(q)) && activos.every(([k, v]) => (tr.getAttribute('data-f-' + k) || '').split(' ').includes(v));
    tr.hidden = !ok; if (ok) visibles++;
  }
  const cuenta = document.querySelector(`[data-cuenta="${sel}"]`);
  if (cuenta) cuenta.textContent = visibles === filas.length ? `${filas.length} ${unidadTabla(filas.length, tbody.dataset.unidad)}` : `${visibles} de ${filas.length} ${unidadTabla(filas.length, tbody.dataset.unidad)}`;
}
document.addEventListener('input', e => { const sel = e.target.dataset?.buscar; if (sel) filtrarTabla(sel); });
document.addEventListener('change', e => { if (e.target.dataset?.tablaFiltro) filtrarTabla(e.target.dataset.tabla); });
document.addEventListener('click', e => {
  const b = e.target.closest?.('.segmented[data-tabla-filtro] button'); if (!b) return;
  const grupo = b.parentElement; grupo.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  filtrarTabla(grupo.dataset.tabla);
});
export const kpi = (label, value, meta = '') => `<div class="kpi"><div class="kpi__label">${esc(label)}</div><div class="kpi__value">${esc(value)}</div><div class="kpi__meta">${esc(meta)}</div></div>`;
export function aviso(target, message, error = false) {
  if (!target) return;
  target.innerHTML = `<div class="alert alert--${error ? 'bad' : 'info'}" role="${error ? 'alert' : 'status'}">${CP.icon(error ? 'alert' : 'info')}<div>${esc(message)}</div></div>`;
}
const motivos = { CLIENTE_INACTIVO: 'El cliente está inactivo y no puede comprar.', SIN_CONDICION_VIGENTE: 'Primero registra las condiciones de crédito del cliente.', PRODUCTO_INACTIVO: 'Hay un producto inactivo. Actualiza la selección.', PRODUCTO_NO_DISPONIBLE: 'Un producto ya no está disponible.', CREDITO_INSUFICIENTE: 'La venta supera el crédito disponible.', MONEDA_DISTINTA: 'Hay deuda pendiente en una moneda diferente.', MONTO_FUERA_DE_RANGO: 'El importe de la operación (cuotas, intereses o saldo de la cuenta) supera el máximo que CreditPyme puede registrar: 9,999,999,999.99. Reduce el monto o el plazo.' };
export function mensaje(e) { return motivos[e.message] || (e.message?.includes('CREDITO') || e.message?.includes('LIMITE') ? 'La venta excede el límite de crédito disponible. Reduce el monto o revisa las condiciones.' : e.message); }
export function errorFormulario(form, e) {
  form.querySelectorAll('[aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
  form.querySelectorAll('.error-campo').forEach(el => el.textContent = '');
  aviso($('.form-aviso', form), mensaje(e), true);
  for (const d of e.detalles || []) {
    const nombre = d.campo?.replace(/^tasa_/, '');
    const campo = form.elements.namedItem(nombre);
    if (campo && campo.setAttribute) { campo.setAttribute('aria-invalid', 'true'); const error = $(`[data-error="${CSS.escape(nombre)}"]`, form); if (error) error.textContent = d.mensaje || 'Revisa este dato.'; }
  }
}
export function campo(name, label, { type = 'text', value = '', required = false, options, help = 'Completa este dato. El servidor comprobará su validez.', ...attrs } = {}) {
  const id = 'f-' + name.replaceAll('.', '-');
  const propiedades = `aria-describedby="${id}-error" ` + Object.entries(attrs).filter(([,v]) => v !== false && v != null).map(([k,v]) => `${k}="${esc(v === true ? k : v)}"`).join(' ');
  const control = options ? `<select class="select" id="${id}" name="${name}" ${required ? 'required' : ''} ${propiedades}>${options.map(o => { const [v,t] = Array.isArray(o) ? o : [o,o]; return `<option value="${esc(v)}" ${String(v) === String(value) ? 'selected' : ''}>${esc(t)}</option>`; }).join('')}</select>` : `<input class="input" id="${id}" name="${name}" type="${type}" ${type === 'file' ? '' : `value="${esc(value)}"`} ${required ? 'required' : ''} ${propiedades}>`;
  return `<div class="field col-6" data-field="${name}"><label class="field__label" for="${id}">${esc(label)} ${required ? '<span class="req">*</span>' : ''} ${CP.help(label, esc(help))}</label>${control}<span class="error-campo" data-error="${name}" id="${id}-error"></span></div>`;
}
export function datos(form) { return Object.fromEntries(new FormData(form).entries()); }
export function formulario(fields, submit = 'Guardar') { return `<div class="form-aviso" aria-live="polite"></div><div class="form-grid">${fields}</div><div class="form-actions"><button class="btn btn--primary" type="submit">${esc(submit)}</button></div>`; }
export function manejar(form, action) {
  form.addEventListener('submit', async e => {
    e.preventDefault(); if (form.dataset.busy || !form.reportValidity()) return;
    const d = datos(form), b = $('button[type=submit]', form);
    const estados = [...form.elements].map(el => [el, el.disabled]);
    form.dataset.busy = '1'; estados.forEach(([el]) => el.disabled = true);
    const text = b.textContent; b.textContent = 'Procesando…';
    try { await action(d, form); } catch (err) { errorFormulario(form, err); }
    finally { delete form.dataset.busy; estados.forEach(([el, disabled]) => el.disabled = disabled); b.textContent = text; }
  });
}
export function editar(title, fields, action, after = () => {}, { soloLectura = false } = {}) {
  const old = $('#editor'); if (old) { CP.close(old); old.remove(); }
  const el = document.createElement('aside'); el.id = 'editor'; el.className = 'drawer'; el.setAttribute('role','dialog'); el.setAttribute('aria-modal','true'); el.setAttribute('aria-labelledby','editor-title'); el.setAttribute('aria-hidden','true');
  el.innerHTML = `<div class="drawer__head"><h2 id="editor-title">${esc(title)}</h2><button class="icon-btn" data-close aria-label="Cerrar">${CP.icon('close')}</button></div><form id="form-editor" class="drawer__body">${formulario(fields, soloLectura ? 'Cerrar' : 'Guardar')}</form>`;
  document.body.appendChild(el); activar(); CP.open('#editor');
  const form = $('form', el); manejar(form, async (d, f) => {
    await action(d, f);
    try { await after(); } catch (error) { aviso($('#aviso-pagina'), 'Los cambios se guardaron, pero no se pudo actualizar la vista. Recarga la página. ' + error.message, true); }
    if (el.classList.contains('is-open')) CP.close(el);
    el.remove();
    if (!soloLectura) CP.toast('Cambios guardados.');
  });
  setTimeout(() => $('input,select',form)?.focus(), 210); return form;
}
export function confirmar(text, action, after) {
  editar('Confirmar operación', `<p class="col-12">${esc(text)}</p>`, async () => action(), after);
}
document.addEventListener('keydown', e => {
  const panel = $('.drawer.is-open, .modal.is-open'); if (!panel || e.key !== 'Tab') return;
  const list = [...panel.querySelectorAll('button,input,select,textarea,a[href]')].filter(el => !el.disabled && el.offsetParent !== null);
  if (e.shiftKey && document.activeElement === list[0]) { e.preventDefault(); list.at(-1).focus(); }
  if (!e.shiftKey && document.activeElement === list.at(-1)) { e.preventDefault(); list[0].focus(); }
});
// Imagen registrada del producto (servida por la API) o la ilustración neutra si no tiene.
export const imagenProducto = (p, clase = 'miniatura') => `<img class="${clase}" src="${p?.imagen_url ? esc(new URL(p.imagen_url, window.CREDITPYME_CONFIG.api).href) : url('assets/productos/sin-imagen.svg')}" alt="${esc(p?.descripcion || 'Producto')}" loading="lazy">`;
