/* Playwright usa el navegador instalado. Datos ficticios suministrados por pytest. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const cfg = JSON.parse(process.env.CREDITPYME_E2E);
const temporal = 'Temporal-Integracion-2026', personal = 'Personal-Integracion-2026';
const admin = `negocio.${cfg.token}@integracion.test`, cliente = `cliente.${cfg.token}@integracion.test`;
const negocio = 'Bodega Integración ' + cfg.token;
const evidencia = name => path.join(cfg.evidencias, name + '.png');
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.platform === 'win32' ? { channel: 'msedge' } : {}) });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.setDefaultTimeout(12000);
  const ir = p => page.goto(cfg.base + '/app/' + p);
  const esperar = texto => page.getByText(texto, { exact: false }).first().waitFor({ state: 'visible' });
  const campo = name => page.locator(`[name="${name}"]`);
  // El estado se comprueba en la insignia de la fila: los filtros de la tabla también contienen «Inactivo» (opción oculta).
  const estadoFila = (tbody, texto, estado) => page.locator(tbody + ' tr').filter({ hasText: texto }).locator('.badge', { hasText: new RegExp('^' + estado + '$') }).waitFor({ state: 'visible' });
  const guardar = async () => { await page.locator('#editor').getByRole('button', { name: 'Guardar', exact: true }).click(); await page.locator('#editor').waitFor({ state: 'detached' }); };
  const login = async (email, password, cambiar = false, perfil = 'NEGOCIO') => {
    await ir('index.html'); await page.locator(`[data-perfil="${perfil}"]`).click(); await campo('email').fill(email); await campo('password').fill(password);
    await page.getByRole('button', { name: 'Ingresar', exact: true }).click();
    await page.waitForURL(cambiar ? '**/cambiar-clave.html' : /\/(plataforma|negocio|cliente)\/(panel|portal)\.html/);
    if (cambiar) { await campo('clave_actual').fill(password); await campo('clave_nueva').fill(personal); await campo('confirmacion').fill(personal); await page.getByRole('button', { name: 'Cambiar contraseña', exact: true }).click(); await page.waitForURL(/\/(negocio|cliente)\/(panel|portal)\.html/); }
  };
  const logout = async () => { await page.locator('.user-menu > button').click(); await page.getByRole('button', { name: 'Cerrar sesión', exact: true }).click(); await page.waitForURL('**/index.html?mensaje=*'); };
  const request = async (p, opts = {}) => page.evaluate(async ({p,opts}) => {
    const s=JSON.parse(sessionStorage.getItem('creditpyme.sesion'));
    const r=await fetch(window.CREDITPYME_CONFIG.api+p,{...opts,headers:{Authorization:'Bearer '+s.access_token,...opts.headers}});
    return {status:r.status,body:await r.json().catch(()=>null)};
  }, {p,opts});
  try {
    await ir('index.html'); await page.screenshot({animations:'disabled', path:evidencia('01-acceso-escritorio'), fullPage:true });
    // Acceso real: elegir un perfil solo muestra el formulario, vacío; no hay cuentas ni claves precargadas.
    assert.equal(await page.locator('#f-login').isVisible(),false);
    assert.equal(await page.getByText(/demo|revisi[oó]n|3 cuentas/i).count(),0);
    await page.locator('[data-perfil="PLATAFORMA"]').click();
    assert.equal(await campo('email').inputValue(),''); assert.equal(await campo('password').inputValue(),'');
    await campo('email').fill(cfg.plataforma); await campo('password').fill(cfg.clave);
    await page.locator('#cambiar-perfil').click(); await page.locator('[data-perfil="CLIENTE"]').click();
    assert.equal(await campo('email').inputValue(),''); assert.equal(await campo('password').inputValue(),'');
    // Clave correcta con un perfil que no es el de la cuenta: sin sesión y con mensaje claro.
    await campo('email').fill(cfg.plataforma); await campo('password').fill(cfg.clave);
    await page.getByRole('button', { name: 'Ingresar', exact: true }).click();
    await page.locator('#err-cuenta').getByText('no corresponde al perfil').waitFor();
    assert.equal(await page.evaluate(()=>sessionStorage.getItem('creditpyme.sesion')),null);
    // Recuperación: explica el procedimiento real (clave temporal asignada por un administrador).
    await page.locator('#go-recover').click(); await page.getByText('clave temporal al negocio donde compras').waitFor(); await page.locator('#go-login').click();
    await login(cfg.plataforma,cfg.clave,false,'PLATAFORMA'); await esperar('Últimas afiliaciones'); await esperar('Usuarios por perfil');
    await ir('plataforma/negocios.html'); await page.getByRole('button',{name:'Afiliar negocio',exact:true}).click();
    for(const [k,v] of Object.entries({nombre_comercial:negocio,ruc:cfg.ruc,rubro:'Bodega',representante:'Responsable de prueba',email:admin,password:temporal})) await campo(k).fill(v);
    await guardar(); await esperar(negocio);
    const filaNegocio=()=>page.locator('#tabla-datos tr').filter({hasText:negocio});
    await filaNegocio().getByRole('button',{name:'Editar',exact:true}).click(); await campo('rubro').fill('Minimarket'); await guardar();
    await filaNegocio().getByRole('button',{name:'Dar de baja',exact:true}).click(); await guardar();
    await filaNegocio().getByRole('button',{name:'Reactivar',exact:true}).click(); await guardar();
    await page.screenshot({animations:'disabled',path:evidencia('02-plataforma-negocios'),fullPage:true});
    await ir('plataforma/usuarios.html');await page.getByRole('button',{name:'Crear usuario',exact:true}).click();
    const auxiliar=`auxiliar.${cfg.token}@integracion.test`;
    await campo('email').fill(auxiliar);await campo('password').fill(temporal);await guardar();
    const filaUsuario=()=>page.locator('#tabla-datos tr').filter({hasText:auxiliar});
    await filaUsuario().getByRole('button',{name:'Desactivar',exact:true}).click();await guardar();
    await filaUsuario().getByRole('button',{name:'Reactivar',exact:true}).click();await guardar();
    await filaUsuario().getByRole('button',{name:'Restablecer clave',exact:true}).click();await campo('password').fill(temporal);await guardar();
    // Alta de otro administrador de PLATAFORMA desde la interfaz: rol correcto, primer acceso, permisos y desactivación.
    const otroAdmin=`plataforma.${cfg.token}@integracion.test`;
    await page.getByRole('button',{name:'Crear usuario',exact:true}).click();
    await campo('email').fill(otroAdmin); await campo('rol').selectOption('PLATAFORMA'); await campo('password').fill(temporal); await guardar();
    const filaOtro=()=>page.locator('#tabla-datos tr').filter({hasText:otroAdmin});
    await filaOtro().getByText('Administrador de plataforma').waitFor(); await filaOtro().getByText('Toda la plataforma').waitFor();
    await page.locator('select[data-tabla-filtro="perfil"]').selectOption('PLATAFORMA');
    assert.ok(await filaOtro().isVisible()); assert.equal(await filaUsuario().isVisible(),false);
    await page.locator('select[data-tabla-filtro="perfil"]').selectOption('');
    await logout(); await ir('index.html'); await page.locator('[data-perfil="PLATAFORMA"]').click(); await campo('email').fill(otroAdmin); await campo('password').fill(temporal);
    await page.getByRole('button',{name:'Ingresar',exact:true}).click(); await page.waitForURL('**/cambiar-clave.html');
    await campo('clave_actual').fill(temporal); await campo('clave_nueva').fill(personal); await campo('confirmacion').fill(personal);
    await page.getByRole('button',{name:'Cambiar contraseña',exact:true}).click(); await page.waitForURL('**/plataforma/panel.html');
    await ir('negocio/clientes.html'); await page.waitForURL('**/plataforma/panel.html');      // sin acceso a pantallas de negocio
    await ir('plataforma/negocios.html'); await esperar(negocio);
    await logout(); await login(cfg.plataforma,cfg.clave,false,'PLATAFORMA'); await ir('plataforma/usuarios.html');
    await filaOtro().getByRole('button',{name:'Desactivar',exact:true}).click(); await guardar(); await estadoFila('#tabla-datos',otroAdmin,'Inactivo');
    await logout(); await ir('index.html'); await page.locator('[data-perfil="PLATAFORMA"]').click();
    await campo('email').fill(otroAdmin); await campo('password').fill(personal); await page.getByRole('button',{name:'Ingresar',exact:true}).click();
    await page.locator('#err-cuenta.is-visible').waitFor(); assert.equal(await page.evaluate(()=>sessionStorage.getItem('creditpyme.sesion')),null);
    await login(cfg.plataforma,cfg.clave,false,'PLATAFORMA');
    await logout(); await login(admin,temporal,true);
    // Negocio recién creado: el panel calcula con PostgreSQL y muestra estados vacíos reales (sin cifras predeterminadas).
    await page.locator('#k-cartera').getByText('0.00').waitFor(); await esperar('Aún no hay ventas registradas'); await esperar('Sin cuotas por vencer');
    assert.equal(await page.locator('#k-clientes').innerText(),'0');
    await ir('negocio/clientes.html'); await page.getByRole('button',{name:'Registrar cliente',exact:true}).click();
    for(const [k,v] of Object.entries({nombres:'Cliente Integración '+cfg.token,documento_identidad:String(parseInt(cfg.token,16)).slice(0,8),telefono:'999555444',email:cliente})) await campo(k).fill(v);
    await guardar(); await esperar('Cliente Integración '+cfg.token);
    await page.getByRole('button',{name:'Editar',exact:true}).click(); await campo('telefono').fill('999555445'); await guardar();
    await page.getByRole('button',{name:'Desactivar',exact:true}).click(); await guardar(); await estadoFila('#tabla-datos','Cliente Integración '+cfg.token,'Inactivo');
    // Filtro por estado del listado de clientes (prototipo): el inactivo se ve solo con «Inactivo» o «Todos».
    await page.locator('select[data-tabla-filtro="estado"]').selectOption('ACTIVO'); assert.equal(await page.locator('#tabla-datos tr:not([hidden])').count(),0);
    await page.locator('select[data-tabla-filtro="estado"]').selectOption('INACTIVO'); assert.equal(await page.locator('#tabla-datos tr:not([hidden])').count(),1);
    await page.locator('select[data-tabla-filtro="estado"]').selectOption('');
    await page.getByRole('button',{name:'Reactivar',exact:true}).click(); await guardar();
    await page.getByRole('button',{name:'Portal',exact:true}).click(); await campo('password').fill(temporal); await guardar(); await esperar('Portal: activo');
    let clientes=await request('/negocio/clientes'); assert.equal(clientes.body.length,1); const idCliente=clientes.body[0].id_cliente;
    assert.equal((await request('/negocio/clientes/'+cfg.otro_cliente)).status,404);
    await ir('negocio/condiciones.html?cliente='+idCliente); await page.getByRole('button',{name:'Registrar condiciones',exact:true}).click();
    await campo('limite_credito').fill('6500.00'); await campo('plazo_maximo_meses').fill('12');
    await campo('compensatoria.tipo').selectOption('NOMINAL'); await campo('compensatoria.valor').fill('24'); await campo('compensatoria.periodo').selectOption('ANUAL'); await campo('compensatoria.capitalizacion').selectOption('MENSUAL');
    await campo('moratoria.valor').fill('1.5'); await campo('moratoria.periodo').selectOption('MENSUAL');
    // La recarga tardía debe completarse antes de permitir abrir otra versión.
    const historialUrl=`**/negocio/clientes/${idCliente}/condiciones`;
    await page.route(historialUrl,async r=>{if(r.request().method()==='GET')await new Promise(resolve=>setTimeout(resolve,300));await r.continue();});
    await guardar();await page.unroute(historialUrl);
    await page.getByRole('button',{name:'Registrar condiciones',exact:true}).click(); await campo('limite_credito').fill('7000.00'); await guardar();
    assert.equal((await request(`/negocio/clientes/${idCliente}/condiciones`)).body.length,2);
    await ir('negocio/productos.html'); await page.getByRole('button',{name:'Registrar producto o servicio',exact:true}).click();
    for(const [k,v] of Object.entries({codigo:'INTEG-01',descripcion:'Producto de prueba',unidad_medida:'Unidad',marca:'Marca de prueba',proveedor:'Proveedor de prueba',precio_contado:'90.00',precio_credito:'100.00'})) await campo(k).fill(v);
    await guardar(); await esperar('Producto de prueba');
    await page.getByRole('button',{name:'Editar',exact:true}).click(); await campo('precio_credito').fill('125.00'); await campo('detalle').fill('Datos persistidos desde el navegador.'); await guardar();
    // P05a (AUD-10): detalle del producto con sus datos reales.
    await page.getByRole('button',{name:'Detalle',exact:true}).click();
    await page.locator('#editor').getByText('Precio para crédito').waitFor(); await page.locator('#editor').getByText('Proveedor de prueba').waitFor();
    await page.locator('#editor [data-close]').click(); await page.locator('#editor').waitFor({state:'hidden'}).catch(()=>{});
    await page.getByRole('button',{name:'Imagen',exact:true}).click(); await campo('archivo').setInputFiles(cfg.imagen); await guardar();
    await page.locator('#tabla-productos img').first().evaluate(img=>img.complete || new Promise(resolve=>{img.onload=resolve;}));
    await page.getByRole('button',{name:'Dar de baja',exact:true}).click(); await guardar(); await estadoFila('#tabla-productos','Producto de prueba','Inactivo');
    // Filtros del catálogo: tipo (segmentado) y estado; el contador refleja las filas visibles.
    await page.locator('.segmented[data-tabla-filtro="tipo"]').getByRole('button',{name:'Servicios',exact:true}).click();
    assert.equal(await page.locator('#tabla-productos tr:not([hidden])').count(),0); assert.match(await page.locator('[data-cuenta="#tabla-productos"]').textContent(),/^0 de 1 /);
    await page.locator('.segmented[data-tabla-filtro="tipo"]').getByRole('button',{name:'Todos',exact:true}).click();
    await page.locator('select[data-tabla-filtro="estado"]').selectOption('INACTIVO'); assert.equal(await page.locator('#tabla-productos tr:not([hidden])').count(),1);
    await page.locator('select[data-tabla-filtro="estado"]').selectOption('');
    await page.getByRole('button',{name:'Reactivar',exact:true}).click(); await guardar(); await estadoFila('#tabla-productos','Producto de prueba','Activo');
    await page.screenshot({animations:'disabled',path:evidencia('03-catalogo-imagen'),fullPage:true});
    const productos=(await request('/negocio/productos')).body; const idProducto=productos[0].id_producto;
    await ir('negocio/venta.html'); await campo('id_cliente').selectOption(String(idCliente)); await campo('modalidad').selectOption('CUOTAS'); await campo('numero_cuotas').fill('6'); await campo('producto').selectOption(String(idProducto)); await campo('cantidad').fill('1000');
    await page.getByRole('button',{name:'Agregar producto',exact:true}).click(); await page.getByRole('button',{name:'Calcular y validar',exact:true}).click();
    await page.locator('#error-venta [role=alert]').waitFor(); assert.equal(await page.locator('#confirmar-venta').isDisabled(),true);
    await page.locator('[data-cantidad="0"]').fill('2');
    // Una respuesta tardía no debe habilitar la confirmación de un formulario cambiado.
    await page.route('**/negocio/ventas/simulacion',async r=>{await new Promise(resolve=>setTimeout(resolve,250));await r.continue();});
    await page.locator('#simular').click(); await page.locator('[data-cantidad="0"]').fill('3');
    await page.waitForFunction(()=>!document.querySelector('#simular').disabled);
    assert.equal(await page.locator('#confirmar-venta').isDisabled(),true);
    await page.unroute('**/negocio/ventas/simulacion'); await page.locator('[data-cantidad="0"]').fill('2');
    await page.locator('#simular').click(); await page.waitForFunction(()=>!document.querySelector('#confirmar-venta').disabled);
    await page.screenshot({animations:'disabled',path:evidencia('04-venta-validada'),fullPage:true});
    await page.locator('#confirmar-venta').evaluate(b=>{b.click();b.click();}); await page.waitForURL('**/cronograma.html?venta=*&registrada=1');
    await page.locator('#tabla-cronograma tr').first().waitFor(); await page.reload();
    await esperar('Condiciones originales de la operación'); assert.equal(await page.locator('#tabla-cronograma tr').count(),6);
    const ventas=(await request('/negocio/ventas')).body; assert.equal(ventas.length,1); assert.equal(ventas[0].monto_venta,'250.00');
    await page.screenshot({animations:'disabled',path:evidencia('05-cronograma-persistido'),fullPage:true});
    // Cobranza sobre la venta creada desde la interfaz: pago de la cuota 1, saldo, cuenta corriente y cortes.
    const antesPago=(await request(`/negocio/clientes/${idCliente}/obligaciones`)).body;
    assert.equal(antesPago.obligaciones.length,6);
    await ir('negocio/pagos.html?cliente='+idCliente); await page.locator('#tabla-obligaciones tr').first().waitFor();
    await page.getByRole('button',{name:'Registrar pago',exact:true}).first().click();
    await page.locator('#editor').getByText('Total exigible').waitFor();
    await page.getByRole('button',{name:'Confirmar pago',exact:true}).click(); await page.locator('#editor').waitFor({state:'detached'});
    await page.locator('#aviso-pagina').getByText('registrado').waitFor();
    const trasPago=(await request(`/negocio/clientes/${idCliente}/obligaciones`)).body;
    assert.equal(trasPago.obligaciones.length,5); assert.ok(Number(trasPago.credito_utilizado)<Number(antesPago.credito_utilizado));
    assert.ok(Number(trasPago.credito_disponible)>Number(antesPago.credito_disponible));
    await page.screenshot({animations:'disabled',path:evidencia('05b-pago-cuota'),fullPage:true});
    await ir('negocio/cuenta-corriente.html?cliente='+idCliente); await page.locator('#tabla-movimientos tr').filter({hasText:'Pago'}).waitFor();
    await ir('negocio/estado-cuenta.html?cliente='+idCliente); await page.getByRole('button',{name:'Generar cortes vencidos',exact:true}).click(); await guardar();
    await page.locator('#aviso-pagina').getByText('Cortes procesados').waitFor();
    await logout(); await login(cliente,temporal,true,'CLIENTE'); await esperar('Hola, Cliente Integración');
    await ir('cliente/obligaciones.html?estado=PAGADA'); await page.locator('#tabla-obligaciones tr').filter({hasText:'Pagada'}).waitFor();
    assert.equal(await page.getByRole('button',{name:'Registrar pago'}).count(),0);
    await ir('cliente/cuotas.html?venta='+ventas[0].id_venta); await esperar('Condiciones originales de la operación');
    assert.equal(await page.locator('#tabla-cronograma tr').count(),6); assert.equal((await request('/negocio/clientes')).status,403);
    await ir('negocio/clientes.html'); await page.waitForURL('**/cliente/portal.html');
    const old=await page.evaluate(()=>JSON.parse(sessionStorage.getItem('creditpyme.sesion')).access_token);
    await logout(); assert.equal((await fetch(cfg.base+'/auth/yo',{headers:{Authorization:'Bearer '+old}})).status,401);
    await page.setViewportSize({width:390,height:844}); await login(cliente,personal,false,'CLIENTE'); await esperar('Hola, Cliente Integración');
    await page.locator('.nav-toggle').click(); await page.locator('#main-nav').getByRole('link',{name:'Mis compras y cuotas',exact:true}).click();
    await page.getByRole('button',{name:'Ver cronograma',exact:true}).click(); await esperar('Condiciones originales de la operación');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
    await page.screenshot({animations:'disabled',path:evidencia('06-cliente-movil'),fullPage:true});
    await page.evaluate(()=>{const s=JSON.parse(sessionStorage.getItem('creditpyme.sesion'));s.expira_en='2000-01-01T00:00:00Z';sessionStorage.setItem('creditpyme.sesion',JSON.stringify(s));});
    await page.reload(); await page.waitForURL('**/index.html?mensaje=*');
    assert.equal(await page.evaluate(()=>sessionStorage.getItem('creditpyme.sesion')),null);
    assert.equal(await page.evaluate(()=>localStorage.getItem('creditpyme.sesion')),null);
    assert.equal(await page.evaluate(()=>typeof window.CP_DATA),'undefined');
    await page.screenshot({animations:'disabled',path:evidencia('07-acceso-movil'),fullPage:true});
    await login(admin,personal);await ir('negocio/productos.html');await page.getByRole('button',{name:'Registrar producto o servicio',exact:true}).click();
    for(const [k,v] of Object.entries({codigo:'SERV-01',descripcion:'Servicio de prueba móvil',unidad_medida:'Sesión',precio_credito:'80.00'}))await campo(k).fill(v);
    await campo('tipo').selectOption('SERVICIO');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
    await page.locator('#editor .drawer__body').evaluate(e=>e.scrollTop=0);await page.screenshot({animations:'disabled',path:evidencia('08-formulario-servicio-movil'),fullPage:true});await guardar();
    const servicio=page.locator('#tabla-productos tr').filter({hasText:'Servicio de prueba móvil'});
    await servicio.getByRole('button',{name:'Dar de baja',exact:true}).click();await guardar();
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({perfiles:3,errores_javascript:errors.length,negocio:negocio,venta:ventas[0].id_venta,cuotas:6,ventas_duplicadas:0,escritorio:'1440x1000',movil:'390x844',persistencia:'PostgreSQL con commits reales',capturas:9,pago_cuota:1}));
  } catch(e) { await page.screenshot({animations:'disabled',path:evidencia('fallo'),fullPage:true}).catch(()=>{}); throw e; }
  finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exit(1);});
