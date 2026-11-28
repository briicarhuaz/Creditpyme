const KEY = 'creditpyme.sesion';
export const API = window.CREDITPYME_CONFIG.api.replace(/\/$/, '');
export const ROOT = new URL('../', import.meta.url);
export const url = path => new URL(path, ROOT).href;
export function sesion() { try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; } }
export function guardarSesion(datos) { sessionStorage.setItem(KEY, JSON.stringify(datos)); }
export function limpiarSesion() {
  Object.keys(sessionStorage).filter(k => k.startsWith('creditpyme.')).forEach(k => sessionStorage.removeItem(k));
}
export const home = rol => ({ PLATAFORMA: 'plataforma/panel.html', NEGOCIO: 'negocio/panel.html', CLIENTE: 'cliente/portal.html' }[rol] || 'index.html');
export function expirar(motivo = 'La sesión terminó. Ingresa nuevamente.') {
  limpiarSesion(); location.replace(url('index.html') + '?mensaje=' + encodeURIComponent(motivo));
}
export class ErrorAPI extends Error {
  constructor(status, error) { super(error.mensaje); this.status = status; this.codigo = error.codigo; this.detalles = error.detalles || []; }
}
export async function api(path, { method = 'GET', body, headers = {}, signal, publico = false } = {}) {
  const s = sesion();
  if (!publico && (!s || Date.parse(s.expira_en) <= Date.now())) { expirar(); throw new Error('Sesión expirada'); }
  const h = { ...headers };
  if (!publico) h.Authorization = 'Bearer ' + s.access_token;
  let contenido = body;
  if (body != null && !(body instanceof Blob)) { h['Content-Type'] = 'application/json'; contenido = JSON.stringify(body); }
  let r;
  try { r = await fetch(API + path, { method, headers: h, body: contenido, signal, credentials: 'omit', cache: 'no-store' }); }
  catch (e) { if (e.name === 'AbortError') throw e; throw new Error('No se pudo conectar con el servidor. Revisa la conexión y vuelve a intentar.'); }
  if (r.status === 204) return null;
  const data = await r.json().catch(() => ({ error: { codigo: 'RESPUESTA_INVALIDA', mensaje: 'El servidor no devolvió una respuesta válida.' } }));
  if (!r.ok) {
    if (r.status === 401 && !publico) expirar(data.error?.mensaje);
    const e = new ErrorAPI(r.status, data.error || { mensaje: 'No se pudo completar la operación.' });
    const espera = r.headers.get('Retry-After');
    if (espera) e.message += ` Intenta de nuevo en ${espera} segundos.`;
    throw e;
  }
  return data;
}
export async function salir() {
  let mensaje = 'Sesión cerrada.';
  try { await api('/auth/logout', { method: 'POST' }); }
  catch { mensaje = 'La sesión local se cerró. No se pudo confirmar la revocación en el servidor.'; }
  limpiarSesion(); location.replace(url('index.html') + '?mensaje=' + encodeURIComponent(mensaje));
}
