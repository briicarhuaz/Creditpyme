import { api, sesion, guardarSesion, home, url, expirar, salir } from './api.js';
import { $, esc, activar, campo, formulario, manejar, aviso, editar } from './componentes.js';
import { administracion, panel } from './administracion.js';
import { venta, cronogramas, portal } from './ventas.js';
import { obligaciones, cuentaCorriente, estadosCuenta } from './finanzas.js';
import { guia } from './guia.js';

const main = $('#app'), page = document.body.dataset.page;
const grupos = {
  NEGOCIO: [['Inicio','negocio/panel.html'], ['Clientes',[['Clientes','negocio/clientes.html'],['Condiciones de crédito','negocio/condiciones.html']]], ['Catálogo','negocio/productos.html'], ['Ventas',[['Nueva venta','negocio/venta.html'],['Ventas y cronogramas','negocio/cronograma.html']]], ['Cobranza',[['Obligaciones y pagos','negocio/pagos.html'],['Cuenta corriente','negocio/cuenta-corriente.html'],['Estados de cuenta','negocio/estado-cuenta.html']]]],
  PLATAFORMA: [['Resumen','plataforma/panel.html'],['Negocios','plataforma/negocios.html'],['Usuarios y accesos','plataforma/usuarios.html']],
  CLIENTE: [['Resumen','cliente/portal.html'],['Mis ventas y cuotas','cliente/cuotas.html'],['Mi cuenta',[['Obligaciones y pagos','cliente/obligaciones.html'],['Cuenta corriente','cliente/cuenta-corriente.html'],['Estados de cuenta','cliente/estado-cuenta.html']]]]
};
function layout(me) {
  const header = document.createElement('header'); header.className = 'app-header';
  const nav = grupos[me.rol].map(([label, destino], i) => Array.isArray(destino) ? `<div class="nav__item"><button class="nav__link" aria-expanded="false" aria-controls="menu-${i}">${esc(label)}${CP.icon('chev')}</button><div class="nav__menu" id="menu-${i}">${destino.map(([t,p]) => `<a href="${url(p)}">${esc(t)}</a>`).join('')}</div></div>` : `<div class="nav__item"><a class="nav__link ${location.href.split('?')[0] === url(destino) ? 'is-active' : ''}" href="${url(destino)}">${esc(label)}</a></div>`).join('');
  header.innerHTML = `<div class="app-header__inner"><a class="brand" href="${url(home(me.rol))}" data-marca aria-label="CreditPyme, inicio"></a><nav class="nav" id="main-nav" aria-label="Navegación principal">${nav}</nav><div class="header-tools"><button type="button" class="icon-btn" id="abrir-ayuda" aria-label="Ayuda de esta pantalla" title="Ayuda">?</button><div class="nav__item user-menu"><button type="button" aria-expanded="false" aria-controls="usuario-menu"><span class="avatar">${esc(me.email.slice(0,2).toUpperCase())}</span><span class="user-menu__name">${esc(me.negocio?.nombre_comercial || me.email)}<small>${esc(me.rol)}</small></span></button><div class="nav__menu" id="usuario-menu"><a href="${url('cambiar-clave.html')}">Cambiar contraseña</a><button type="button" id="cerrar-sesion">Cerrar sesión</button></div></div><button type="button" class="icon-btn nav-toggle" aria-label="Abrir menú" aria-expanded="false" aria-controls="main-nav">${CP.icon('menu')}</button></div></div>`;
  document.body.prepend(header);
  const foot = document.createElement('footer'); foot.className='app-foot'; foot.innerHTML='<span>© 2026 CreditPyme · Gestión de créditos para pequeños negocios</span><span>Clientes, ventas, cobranza y estados de cuenta</span>'; document.body.append(foot);
  header.addEventListener('click', e => {
    const toggle=e.target.closest('.nav-toggle');
    if (toggle) { const visible=$('#main-nav').classList.toggle('is-open'); toggle.setAttribute('aria-expanded', String(visible)); }
    const button=e.target.closest('.nav__item > button');
    if (button) { const it=button.parentElement; const visible=!it.classList.contains('is-open'); header.querySelectorAll('.nav__item.is-open').forEach(el=>{ el.classList.remove('is-open'); $('button',el).setAttribute('aria-expanded','false'); }); it.classList.toggle('is-open',visible); button.setAttribute('aria-expanded',String(visible)); }
  });
  $('#cerrar-sesion').onclick=salir;
  $('#abrir-ayuda').onclick=()=>editar('Ayuda',guia(me.rol,page),async()=>{},()=>{},{soloLectura:true});
  document.addEventListener('click',e=>{ if (!header.contains(e.target)) header.querySelectorAll('.is-open').forEach(el=>{el.classList.remove('is-open'); $('button',el)?.setAttribute('aria-expanded','false');}); });
  activar();
}
function acceso() {
  main.className='login'; main.removeAttribute('aria-busy');
  main.innerHTML=`<section class="login__art" aria-label="Presentación de CreditPyme"><a class="brand" href="${url('index.html')}" data-marca aria-label="CreditPyme"></a><div class="login__pitch"><h1>El crédito de tu negocio, <span>claro y bajo control.</span></h1><p>Gestiona clientes, productos y ventas al crédito. Registra pagos, controla la mora y consulta estados de cuenta calculados con tus condiciones reales.</p></div><div class="login__figure"><img src="${url('assets/ilustracion-login.svg')}" alt="Bodega conectada con su línea de crédito y calendario" width="680" height="600"></div><div class="login__facts"><div>${CP.icon('shield')}Acceso protegido por perfil</div><div>${CP.icon('calendar')}Condiciones de crédito por cliente</div></div></section><section class="login__side"><div class="login__card"><h2>Bienvenido de nuevo</h2><p>Ingresa con la cuenta que te asignó tu administrador.</p><div id="mensaje-acceso"></div><form class="login__form" id="f-login">${formulario(campo('email','Correo electrónico',{type:'email',required:true,autocomplete:'username',maxlength:120,help:'Correo registrado por el administrador de plataforma o de tu negocio.'})+campo('password','Contraseña',{type:'password',required:true,autocomplete:'current-password',maxlength:128,help:'Tu clave personal. Distingue mayúsculas y minúsculas.'}),'Ingresar')}</form><p class="login__support">¿Olvidaste tu contraseña? Solicita una clave temporal al administrador de tu negocio o de la plataforma. La sesión expira automáticamente y se conserva en esta pestaña.</p></div></section>`;
  const mensaje=new URLSearchParams(location.search).get('mensaje'); if (mensaje) aviso($('#mensaje-acceso'),mensaje);
  manejar($('#f-login'),async d=>{ const s=await api('/auth/login',{method:'POST',body:d,publico:true}); guardarSesion(s); location.replace(url(s.debe_cambiar_clave ? 'cambiar-clave.html' : home(s.rol))); }); activar();
}
function clave(me) {
  main.innerHTML=`<div class="page-head"><div><h1>Cambiar contraseña</h1><p>${me.debe_cambiar_clave ? 'Tu contraseña es temporal. Debes cambiarla antes de continuar.' : 'El cambio revocará tus sesiones anteriores.'}</p></div></div><div class="card" style="max-width:650px"><form class="card__body" id="form-clave">${formulario(campo('clave_actual','Contraseña actual',{type:'password',required:true,autocomplete:'current-password'})+campo('clave_nueva','Nueva contraseña',{type:'password',required:true,minlength:10,maxlength:128,autocomplete:'new-password',help:'Entre 10 y 128 caracteres. Evita una clave fácil de adivinar.'})+campo('confirmacion','Repite la nueva contraseña',{type:'password',required:true,minlength:10,maxlength:128,autocomplete:'new-password'}),'Cambiar contraseña')}</form></div>`;
  manejar($('#form-clave'),async d=>{ if(d.clave_nueva!==d.confirmacion) throw new Error('Las contraseñas nuevas no coinciden.'); const s=await api('/auth/cambiar-clave',{method:'POST',body:{clave_actual:d.clave_actual,clave_nueva:d.clave_nueva}}); guardarSesion(s); location.replace(url(home(s.rol))); });
}
async function iniciar() {
  if (page==='login') { acceso(); return; }
  const me=await api('/auth/yo');
  if(me.debe_cambiar_clave && page!=='clave') { location.replace(url('cambiar-clave.html')); return; }
  if(page!=='clave' && document.body.dataset.role!==me.rol.toLowerCase()) { location.replace(url(home(me.rol))); return; }
  layout(me);
  if(page==='clave') clave(me);
  else if(['panel','panel-plataforma'].includes(page)) await panel(main,me);
  else if(['negocios','usuarios','clientes','condiciones','productos'].includes(page)) await administracion(main,me,page);
  else if(page==='venta') await venta(main,me);
  else if(page==='cronograma' || page==='cuotas') await cronogramas(main,me);
  else if(page==='portal') await portal(main,me);
  else if(['pagos','obligaciones-cliente'].includes(page)) await obligaciones(main,me);
  else if(['cuenta-corriente','cuenta-corriente-cliente'].includes(page)) await cuentaCorriente(main,me);
  else if(['estado-cuenta','estado-cuenta-cliente'].includes(page)) await estadosCuenta(main,me);
  else main.innerHTML=`<div class="page-head"><div><h1>Disponible en el próximo bloque</h1><p>La integración visual de pagos, mora, cuenta corriente y estados de cuenta todavía no está habilitada.</p></div></div><div class="card pending"><div class="card__body"><p>Este módulo no presenta datos simulados ni permite operaciones. Puedes continuar con los módulos ya conectados.</p><p class="mt-16"><a class="btn btn--primary" href="${url(home(me.rol))}">Volver al inicio</a></p></div></div>`;
  main.removeAttribute('aria-busy'); activar();
  const s=sesion();
  if(s) {
    const resta=Date.parse(s.expira_en)-Date.now(), limite=v=>Math.max(0,Math.min(2147483647,v));
    setTimeout(()=>{ const el=document.createElement('div'); el.className='alert alert--warn aviso-sesion'; el.setAttribute('role','alert'); el.innerHTML=`${CP.icon('clock')}<div>Tu sesión vence en menos de 2 minutos. Guarda tu trabajo; luego deberás ingresar de nuevo.</div>`; document.body.append(el); },limite(resta-120000));
    setTimeout(()=>expirar('La sesión expiró por tiempo. Ingresa nuevamente.'),limite(resta));
  }
}
addEventListener('pageshow',e=>{ if(e.persisted) location.reload(); });
iniciar().catch(e=>{ main.removeAttribute('aria-busy'); aviso(main,e.message,true); });
