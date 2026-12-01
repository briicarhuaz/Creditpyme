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
  CLIENTE: [['Resumen','cliente/portal.html'],['Mis compras y cuotas','cliente/cuotas.html'],['Mi cuenta',[['Mis obligaciones y pagos','cliente/obligaciones.html'],['Mi cuenta corriente','cliente/cuenta-corriente.html'],['Mis estados de cuenta','cliente/estado-cuenta.html']]]]
};
function layout(me) {
  const header = document.createElement('header'); header.className = 'app-header';
  const nav = grupos[me.rol].map(([label, destino], i) => Array.isArray(destino) ? `<div class="nav__item"><button class="nav__link" aria-expanded="false" aria-controls="menu-${i}">${esc(label)}${CP.icon('chev')}</button><div class="nav__menu" id="menu-${i}">${destino.map(([t,p]) => `<a href="${url(p)}">${esc(t)}</a>`).join('')}</div></div>` : `<div class="nav__item"><a class="nav__link ${location.href.split('?')[0] === url(destino) ? 'is-active' : ''}" href="${url(destino)}">${esc(label)}</a></div>`).join('');
  header.innerHTML = `<div class="app-header__inner"><a class="brand" href="${url(home(me.rol))}" data-marca aria-label="CreditPyme, inicio"></a><nav class="nav" id="main-nav" aria-label="Navegación principal">${nav}</nav><div class="header-tools"><button type="button" class="icon-btn" id="abrir-ayuda" aria-label="Ayuda de esta pantalla" title="Ayuda">?</button><div class="nav__item user-menu"><button type="button" aria-expanded="false" aria-controls="usuario-menu"><span class="avatar">${esc(me.email.slice(0,2).toUpperCase())}</span><span class="user-menu__name">${esc(me.negocio?.nombre_comercial || me.email)}<small>${esc(me.rol)}</small></span></button><div class="nav__menu" id="usuario-menu"><a href="${url('cambiar-clave.html')}">Cambiar contraseña</a><button type="button" id="cerrar-sesion">Cerrar sesión</button></div></div><button type="button" class="icon-btn nav-toggle" aria-label="Abrir menú" aria-expanded="false" aria-controls="main-nav">${CP.icon('menu')}</button></div></div>`;
  document.body.prepend(header);
  const foot = document.createElement('footer'); foot.className='app-foot'; foot.innerHTML=`<span>© 2026 CreditPyme · Gestión de créditos para pequeños negocios</span><span>${me.rol==='CLIENTE'?'Compras, cuotas, pagos y estados de cuenta':'Clientes, ventas, cobranza y estados de cuenta'}</span>`; document.body.append(foot);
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
// Perfiles de acceso: la elección solo muestra el formulario; el servidor valida la clave y el rol real.
const PERFILES = {
  PLATAFORMA: { icono: 'shield', titulo: 'Plataforma', sub: 'Administración de CreditPyme', h: 'Administrador de plataforma', p: 'Gestiona negocios afiliados, usuarios y accesos.', ayuda: 'Solicita una clave temporal a otro administrador de la plataforma.' },
  NEGOCIO: { icono: 'store', titulo: 'Negocio', sub: 'Administrador del establecimiento', h: 'Administrador del negocio', p: 'Clientes, catálogo, ventas al crédito y cobranza.', ayuda: 'Solicita una clave temporal al administrador de la plataforma.' },
  CLIENTE: { icono: 'users', titulo: 'Cliente', sub: 'Consulta de tu cuenta', h: 'Cliente', p: 'Tus compras, cuotas, pagos y estados de cuenta.', ayuda: 'Solicita una clave temporal al negocio donde compras.' }
};
function acceso() {
  main.className='login'; main.removeAttribute('aria-busy');
  main.innerHTML=`<section class="login__art" aria-label="Presentación de CreditPyme"><a class="brand" href="${url('index.html')}" data-marca aria-label="CreditPyme"></a><div class="login__pitch"><h1>El crédito de tu negocio, <span>claro y bajo control.</span></h1><p>Vende al crédito con límites por cliente, cronogramas de cuotas y cobros a tiempo. Tus clientes consultan su deuda y sus vencimientos cuando quieran.</p></div><div class="login__figure"><img src="${url('assets/ilustracion-login.svg')}" alt="Ilustración: una bodega conectada a su línea de crédito, su calendario de pagos y sus cobros del mes" width="680" height="600"></div><div class="login__facts"><div>${CP.icon('shield')}Límite de crédito validado en cada venta</div><div>${CP.icon('calendar')}Fechas de corte y pago por cliente</div><div>${CP.icon('report')}Listado de pago en cada corte</div></div></section>
<section class="login__side"><div class="login__card">
<div id="panel-perfil"><h2>Bienvenido de nuevo</h2><p>Elige tu tipo de acceso para continuar.</p><div id="mensaje-acceso"></div>
<div class="perfiles" role="group" aria-label="Tipo de acceso">${Object.entries(PERFILES).map(([rol,p])=>`<button type="button" data-perfil="${rol}" aria-pressed="false">${CP.icon(p.icono)}<b>${p.titulo}</b><small>${p.sub}</small></button>`).join('')}</div>
<p class="login__support">La cuenta la crea el administrador de la plataforma o de tu negocio. El perfil se comprueba en el servidor al ingresar.</p></div>
<div id="panel-login" hidden><button type="button" class="btn btn--ghost btn--sm" id="cambiar-perfil">${CP.icon('arrow')}Cambiar tipo de acceso</button><h2 class="mt-16" id="titulo-perfil"></h2><p id="texto-perfil"></p>
<form class="login__form" id="f-login" novalidate>
<div class="alert-bad" id="err-cuenta" role="alert">${CP.icon('alert')}<div><b>No pudimos iniciar sesión.</b> <span id="err-texto"></span></div></div>
<div class="field" id="fl-correo"><label class="field__label" for="correo">Correo electrónico <i data-h="login-correo"></i></label><div class="control">${CP.icon('mail')}<input id="correo" name="email" type="email" autocomplete="username" maxlength="120" placeholder="nombre@negocio.pe" aria-describedby="e-correo"></div><span class="field__error" id="e-correo">${CP.icon('alert')}<span>Ingresa un correo válido, por ejemplo nombre@negocio.pe.</span></span></div>
<div class="field" id="fl-clave"><div class="login__row"><label class="field__label" for="clave">Contraseña <i data-h="login-clave"></i></label><a href="#" id="go-recover">¿Olvidaste tu contraseña?</a></div><div class="control">${CP.icon('lock')}<input id="clave" name="password" type="password" autocomplete="current-password" maxlength="128" placeholder="Tu contraseña" aria-describedby="e-clave"><button type="button" class="control__btn" id="ver-clave" aria-label="Mostrar contraseña">${CP.icon('eye')}</button></div><span class="field__error" id="e-clave">${CP.icon('alert')}<span>Ingresa tu contraseña (mínimo 8 caracteres).</span></span></div>
<p class="login__support">La sesión se conserva solo en esta pestaña y expira automáticamente.</p>
<button class="btn btn--primary btn--lg btn--block" type="submit" id="btn-ingresar">Ingresar ${CP.icon('arrow')}</button>
</form></div>
<div id="panel-recover" hidden><h2>Recupera tu acceso</h2><p>Por seguridad, CreditPyme no envía contraseñas por correo. Un administrador te asigna una clave temporal y, al ingresar con ella, el sistema te pide crear una nueva.</p><div class="alert alert--info" role="status">${CP.icon('info')}<div id="texto-recuperar"></div></div><a href="#" id="go-login" class="btn btn--ghost btn--block mt-16">Volver a iniciar sesión</a></div>
<p class="login__foot">© 2026 CreditPyme · Gestión de créditos para pequeños negocios</p></div></section>`;
  const mensaje=new URLSearchParams(location.search).get('mensaje'); if (mensaje) aviso($('#mensaje-acceso'),mensaje);
  let perfil=null;
  const setError=(id,on)=>{ $('#'+id).classList.toggle('has-error',on); $('input',$('#'+id)).setAttribute('aria-invalid',String(on)); };
  const limpiar=()=>{ setError('fl-correo',false); setError('fl-clave',false); $('#err-cuenta').classList.remove('is-visible'); };
  const mostrar=id=>['panel-perfil','panel-login','panel-recover'].forEach(p=>{ $('#'+p).hidden=p!==id; });
  $('.perfiles').onclick=e=>{
    const b=e.target.closest('[data-perfil]'); if(!b) return;
    perfil=b.dataset.perfil; const p=PERFILES[perfil];
    document.querySelectorAll('.perfiles [data-perfil]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
    $('#titulo-perfil').textContent=p.h; $('#texto-perfil').textContent=p.p; $('#texto-recuperar').textContent=p.ayuda;
    $('#f-login').reset(); $('#clave').type='password'; limpiar(); mostrar('panel-login'); $('#correo').focus();
  };
  $('#cambiar-perfil').onclick=()=>{ perfil=null; $('#f-login').reset(); limpiar(); document.querySelectorAll('.perfiles [data-perfil]').forEach(x=>x.setAttribute('aria-pressed','false')); mostrar('panel-perfil'); $('.perfiles button').focus(); };
  $('#correo').addEventListener('input',limpiar); $('#clave').addEventListener('input',limpiar);
  $('#ver-clave').onclick=function(){ const vis=$('#clave').type==='password'; $('#clave').type=vis?'text':'password'; this.innerHTML=CP.icon(vis?'eyeOff':'eye'); this.setAttribute('aria-label',vis?'Ocultar contraseña':'Mostrar contraseña'); };
  $('#go-recover').onclick=e=>{ e.preventDefault(); mostrar('panel-recover'); $('#go-login').focus(); };
  $('#go-login').onclick=e=>{ e.preventDefault(); mostrar('panel-login'); $('#correo').focus(); };
  const form=$('#f-login'), boton=$('#btn-ingresar');
  form.addEventListener('submit',async e=>{
    e.preventDefault(); if (form.dataset.busy || !perfil) return;
    const email=$('#correo').value.trim().toLowerCase(), password=$('#clave').value;
    const okCorreo=/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email), okClave=password.length>=8;
    setError('fl-correo',!okCorreo); setError('fl-clave',!okClave);
    if (!okCorreo) { $('#correo').focus(); return; }
    if (!okClave) { $('#clave').focus(); return; }
    form.dataset.busy='1'; boton.disabled=true; const original=boton.innerHTML; boton.innerHTML='<span class="spin" aria-hidden="true"></span> Ingresando…';
    try { const s=await api('/auth/login',{method:'POST',body:{email,password,perfil},publico:true}); guardarSesion(s); location.replace(url(s.debe_cambiar_clave ? 'cambiar-clave.html' : home(s.rol))); }
    catch (err) { $('#err-texto').textContent=err.message||'El correo o la contraseña no coinciden con una cuenta activa.'; $('#err-cuenta').classList.add('is-visible'); $('#clave').value=''; delete form.dataset.busy; boton.disabled=false; boton.innerHTML=original; $('#clave').focus(); }
  });
  activar();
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
  else main.innerHTML=`<div class="page-head"><div><h1>Página no encontrada</h1><p>La dirección no corresponde a una pantalla de tu perfil.</p></div></div><div class="card"><div class="card__body"><a class="btn btn--primary" href="${url(home(me.rol))}">Volver al inicio</a></div></div>`;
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
