/* Fase 3C/3D en navegador real. Datos ficticios y reloj del servidor suministrados por pytest. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const cfg = JSON.parse(process.env.CREDITPYME_E2E);
const evidencia = name => path.join(cfg.evidencias, name + '.png');
(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.platform === 'win32' ? { channel: 'msedge' } : {}) });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.setDefaultTimeout(12000);
  const ir = p => page.goto(cfg.base + '/app/' + p);
  const esperar = texto => page.getByText(texto, { exact: false }).first().waitFor({ state: 'visible' });
  const campo = name => page.locator(`[name="${name}"]`);
  const foto = name => page.screenshot({ animations: 'disabled', path: evidencia(name), fullPage: true });
  const fmt = v => page.evaluate(v => new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' }).format(v), v);
  const kpi = label => page.locator('.kpi').filter({ hasText: label }).locator('.kpi__value').innerText();
  const sinDesborde = async () => assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
  const login = async (email, perfil = 'NEGOCIO') => {
    await ir('index.html'); await page.locator(`[data-perfil="${perfil}"]`).click(); await campo('email').fill(email); await campo('password').fill(cfg.clave);
    await page.getByRole('button', { name: 'Ingresar', exact: true }).click();
    await page.waitForURL(/\/(negocio|cliente)\/(panel|portal)\.html/);
  };
  const logout = async () => { await page.locator('.user-menu > button').click(); await page.getByRole('button', { name: 'Cerrar sesión', exact: true }).click(); await page.waitForURL('**/index.html?mensaje=*'); };
  const request = async (p, opts = {}) => page.evaluate(async ({ p, opts }) => {
    const s = JSON.parse(sessionStorage.getItem('creditpyme.sesion'));
    const r = await fetch(window.CREDITPYME_CONFIG.api + p, { ...opts, headers: { Authorization: 'Bearer ' + s.access_token, ...opts.headers } });
    return { status: r.status, body: await r.json().catch(() => null) };
  }, { p, opts });
  const descargar = async nombre => {
    const [d] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Descargar CSV' }).first().click()]);
    const destino = path.join(cfg.descargas, nombre); await d.saveAs(destino);
    return fs.readFileSync(destino, 'utf8');
  };
  try {
    // ---- Administrador: obligaciones vencidas y mora liquidada por el servidor ----
    await login(cfg.admin);
    await esperar('Cobranza');
    await ir(`negocio/pagos.html?cliente=${cfg.titular}`);
    await page.locator('#tabla-obligaciones tr').filter({ hasText: 'Vencida' }).first().waitFor();
    assert.equal(await kpi('Exigible a la fecha'), await fmt(1528.33)); assert.equal(await kpi('Total pendiente del cronograma'), await fmt(1528.33));
    assert.equal(await kpi('Interés moratorio'), await fmt(7.57));
    await esperar('10 días de atraso'); await esperar('obligación(es) vencida(s)');
    const api0 = (await request(`/negocio/clientes/${cfg.titular}/obligaciones`)).body;
    assert.equal(api0.obligaciones.length, 1); assert.equal(api0.totales.total_exigible, '1528.33');
    assert.equal(await kpi('Crédito disponible'), await fmt(api0.credito_disponible));
    await foto('09-obligaciones-mora');

    // ---- Pago parcial: bloqueado en el formulario y rechazado por el servidor ----
    await page.getByRole('button', { name: 'Registrar pago', exact: true }).click();
    await page.locator('#editor').getByText('Total exigible').waitFor();
    assert.equal(await campo('monto_entregado').inputValue(), '1528.33');
    await campo('monto_entregado').fill('1528.32');
    await page.getByRole('button', { name: 'Confirmar pago', exact: true }).click();
    assert.equal(await campo('monto_entregado').evaluate(e => e.validity.valid), false);
    await campo('monto_entregado').evaluate(e => { e.removeAttribute('min'); e.setCustomValidity(''); e.value = '1528.32'; });
    await page.getByRole('button', { name: 'Confirmar pago', exact: true }).click();
    await page.locator('#editor .form-aviso [role=alert]').filter({ hasText: 'no se aceptan pagos parciales' }).waitFor();
    assert.equal((await request(`/negocio/clientes/${cfg.titular}/pagos`)).body.length, 0);

    // ---- Pago completo con vuelto; doble clic sin duplicar ----
    await campo('monto_entregado').fill('1530.00'); await campo('medio_pago').selectOption('TRANSFERENCIA');
    await page.locator('#editor button[type=submit]').evaluate(b => { b.click(); b.click(); });
    await page.locator('#editor').waitFor({ state: 'detached' });
    await page.locator('#aviso-pagina').getByText('registrado').waitFor();
    const aviso = await page.locator('#aviso-pagina').innerText();
    for (const v of [7.57, 20.76, 1500, 1.67]) assert.ok(aviso.includes(await fmt(v)), aviso);
    const pagos = (await request(`/negocio/clientes/${cfg.titular}/pagos`)).body;
    assert.equal(pagos.length, 1); assert.equal(pagos[0].excedente, '1.67'); assert.equal(pagos[0].monto_interes_moratorio, '7.57');
    const api1 = (await request(`/negocio/clientes/${cfg.titular}/obligaciones`)).body;
    assert.equal(api1.totales.total_exigible, '0.00'); assert.equal(Number(api1.credito_utilizado), 0);
    assert.equal(await kpi('Exigible a la fecha'), await fmt(0)); assert.equal(await kpi('Total pendiente del cronograma'), await fmt(0));
    assert.equal(await kpi('Crédito disponible'), await fmt(api1.credito_disponible));
    await page.locator('#tabla-pagos tr').filter({ hasText: 'Transferencia' }).waitFor();
    await page.getByRole('button', { name: 'Pagadas', exact: true }).click();
    await page.locator('#tabla-obligaciones tr').filter({ hasText: 'Pagada' }).waitFor();
    await page.getByRole('button', { name: 'Ver pago', exact: true }).click();
    await page.locator('#editor').getByText('Vuelto devuelto').waitFor();
    await foto('10-pago-registrado');
    await page.locator('#editor [data-close]').click();
    const csvPagos = await descargar('pagos.csv'); assert.ok(csvPagos.includes('1530.00') && csvPagos.includes('TRANSFERENCIA'));

    // ---- Cuenta corriente: movimientos y saldo del servidor ----
    await ir(`negocio/cuenta-corriente.html?cliente=${cfg.titular}`);
    await page.locator('#tabla-movimientos tr').filter({ hasText: 'Interés moratorio' }).waitFor();
    const movs = (await request(`/negocio/clientes/${cfg.titular}/movimientos`)).body;
    assert.equal(await page.locator('#tabla-movimientos tr').count(), movs.length);
    assert.deepEqual(movs.slice(-2).map(m => m.tipo_movimiento), ['INTERES_MORA', 'PAGO']);
    assert.equal(await kpi('Saldo de la cuenta'), await fmt(movs.at(-1).saldo_resultante));
    const csvMovs = await descargar('movimientos.csv'); assert.ok(csvMovs.includes('INTERES_MORA') && csvMovs.includes(movs.at(-1).saldo_resultante));
    await foto('11-cuenta-corriente');

    // ---- Estados de cuenta: corte histórico, idempotencia y detalle ----
    await ir(`negocio/estado-cuenta.html?cliente=${cfg.titular}`);
    await esperar('Historial de cortes');
    await page.getByRole('button', { name: 'Generar cortes vencidos', exact: true }).click();
    await page.locator('#editor').getByRole('button', { name: 'Guardar', exact: true }).click();
    await page.locator('#aviso-pagina').getByText('1 estado(s) nuevo(s)').waitFor();
    await page.getByRole('button', { name: 'Generar cortes vencidos', exact: true }).click();
    await page.locator('#editor').getByRole('button', { name: 'Guardar', exact: true }).click();
    await page.locator('#aviso-pagina').getByText('0 estado(s) nuevo(s), 1 ya existente(s)').waitFor();
    assert.equal(await page.locator('#tabla-estados tr').count(), 1);
    await page.getByRole('button', { name: 'Ver detalle', exact: true }).click();
    await page.locator('#tabla-detalle-estado tr').first().waitFor();
    assert.equal(await kpi('Total a pagar'), await fmt(1520.76));
    const csvEstado = await descargar('estado.csv'); assert.ok(csvEstado.includes('1520.76'));
    await page.evaluate(() => scrollTo(0, 0)); await foto('12-estado-cuenta');
    await page.evaluate(() => { document.body.dataset.imprimir = 'estado'; });
    await page.emulateMedia({ media: 'print' }); await foto('13-estado-cuenta-impresion');
    await page.emulateMedia({ media: 'screen' }); await page.evaluate(() => { delete document.body.dataset.imprimir; });

    // ---- Selector de cliente: otra cuenta del mismo negocio ----
    await ir(`negocio/pagos.html?cliente=${cfg.titular}`); await esperar('Historial de pagos');
    await campo('cliente').selectOption(String(cfg.vecino)); await page.waitForURL(`**/pagos.html?cliente=${cfg.vecino}`);
    await page.locator('#tabla-obligaciones tr').filter({ hasText: 'Pendiente' }).first().waitFor();
    assert.equal(await page.locator('#tabla-obligaciones tr').count(), 6);
    assert.equal(await page.locator('#tabla-pagos .empty-state').count(), 1);
    await page.locator('#abrir-ayuda').click(); await page.locator('#editor').getByText('Solo se admiten pagos completos').waitFor();
    await page.locator('#editor [data-close]').click();
    await logout();

    // ---- Estado histórico con intereses por mora como ítem separado ----
    await login(cfg.admin2);
    await ir(`negocio/estado-cuenta.html?cliente=${cfg.moroso}`); await esperar('Historial de cortes');
    const estados2 = (await request(`/negocio/clientes/${cfg.moroso}/estados-cuenta`)).body;
    const conMora = estados2.find(e => Number(e.total_moratorio) > 0); assert.ok(conMora, JSON.stringify(estados2));
    await page.locator('#tabla-estados tr').filter({ hasText: '#' + conMora.id_estado_cuenta }).getByRole('button', { name: 'Ver detalle' }).click();
    await page.locator('#tabla-mora-estado tr').first().waitFor();
    const det = (await request(`/negocio/estados-cuenta/${conMora.id_estado_cuenta}`)).body;
    const moraDet = det.detalles.filter(d => Number(d.interes_moratorio) > 0);
    assert.equal(await page.locator('#tabla-mora-estado tr').count(), moraDet.length);
    assert.ok((await page.locator('#tabla-mora-estado').innerText()).includes(await fmt(moraDet[0].interes_moratorio)));
    assert.ok((await page.locator('#tabla-mora-estado').innerText()).includes(String(moraDet[0].dias_mora)));
    assert.equal(await kpi('Total a pagar'), await fmt(det.total_pagar));
    await page.evaluate(() => scrollTo(0, 0)); await foto('16-estado-con-mora');
    await logout();

    // ---- Cliente: solo sus operaciones, sin acciones de cobro ----
    await login(cfg.cliente,'CLIENTE'); await esperar('Exigible a la fecha');
    await ir('cliente/obligaciones.html?estado=PAGADA');
    await page.locator('#tabla-obligaciones tr').filter({ hasText: 'Pagada' }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Registrar pago' }).count(), 0);
    await page.locator('#tabla-pagos tr').filter({ hasText: 'Transferencia' }).waitFor();
    const propias = (await request('/cliente/obligaciones')).body;
    assert.equal(propias.length, 1); assert.equal(propias[0].id_cliente, cfg.titular);
    assert.equal((await request(`/cliente/ventas/${cfg.otra}`)).status, 404);
    assert.equal((await request(`/negocio/clientes/${cfg.vecino}/obligaciones`)).status, 403);
    assert.equal((await request(`/negocio/obligaciones/1/pagos`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ monto_entregado: '1.00' }) })).status, 403);
    await ir('cliente/cuenta-corriente.html'); await page.locator('#tabla-movimientos tr').filter({ hasText: 'Pago' }).first().waitFor();
    await ir('cliente/estado-cuenta.html'); await page.getByRole('button', { name: 'Ver detalle', exact: true }).click();
    await page.locator('#tabla-detalle-estado tr').first().waitFor();
    assert.equal(await kpi('Total a pagar'), await fmt(1520.76));

    // ---- Móvil: menú, tablas apiladas y sin desborde horizontal ----
    await page.setViewportSize({ width: 390, height: 844 });
    await ir('cliente/obligaciones.html?estado=PAGADA'); await page.locator('#tabla-obligaciones tr').first().waitFor();
    await sinDesborde(); await foto('14-cliente-obligaciones-movil');
    await page.locator('.nav-toggle').click(); await page.locator('#main-nav').getByRole('button', { name: 'Mi cuenta' }).click();
    await page.locator('#main-nav').getByRole('link', { name: 'Mis estados de cuenta', exact: true }).click();
    await page.getByRole('button', { name: 'Ver detalle', exact: true }).click(); await page.locator('#tabla-detalle-estado tr').first().waitFor();
    await sinDesborde(); await foto('15-cliente-estado-movil');

    // ---- Sesión: aviso previo a la expiración ----
    await page.evaluate(() => { const s = JSON.parse(sessionStorage.getItem('creditpyme.sesion')); s.expira_en = new Date(Date.now() + 60000).toISOString(); sessionStorage.setItem('creditpyme.sesion', JSON.stringify(s)); });
    await page.reload(); await page.locator('.aviso-sesion').waitFor();
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ errores_javascript: errors.length, pagos: pagos.length, mora: pagos[0].monto_interes_moratorio, vuelto: pagos[0].excedente, estado_total: '1520.76', movimientos: movs.length, escritorio: '1440x1000', movil: '390x844', capturas: 8, estado_mora: moraDet[0].interes_moratorio, dias_mora: moraDet[0].dias_mora }));
  } catch (e) { await page.screenshot({ animations: 'disabled', path: evidencia('fallo'), fullPage: true }).catch(() => {}); throw e; }
  finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
