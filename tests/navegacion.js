// Prueba básica de navegación del prototipo en un navegador real (Playwright).
// La URL base es la de la página abierta antes de ejecutar el script, por lo que sirve
// tanto para el servidor local como para GitHub Pages:
//   playwright-cli open http://127.0.0.1:8731/prototipo-v3/        (o https://briicarhuaz.github.io/Creditpyme/)
//   playwright-cli --raw run-code --filename=tests/navegacion.js
async page => {
  const B = page.url().replace(/[^/]*$/, "");
  const res = []; let fallas = 0;
  const ok = (c, m) => { if (!c) fallas++; res.push((c ? "OK    " : "FALLA ") + m); };
  const errs = [], rotos = [];
  page.on("pageerror", e => errs.push(String(e)));
  page.on("console", m => { if (m.type() === "error") errs.push(m.text()); });
  page.on("response", r => { if (r.url().startsWith(B) && r.status() >= 400) rotos.push(r.status() + " " + r.url().slice(B.length)); });
  page.on("requestfailed", r => { if (r.url().startsWith(B)) rotos.push("fallo " + r.url().slice(B.length)); });

  const PAGS = ["index.html", "identidad.html",
    "negocio/panel.html", "negocio/clientes.html", "negocio/condiciones.html", "negocio/productos.html", "negocio/venta.html",
    "negocio/cronograma.html", "negocio/pagos.html", "negocio/cuenta-corriente.html", "negocio/estado-cuenta.html",
    "cliente/portal.html", "cliente/cuotas.html", "cliente/estado-cuenta.html",
    "plataforma/panel.html", "plataforma/negocios.html", "plataforma/usuarios.html"];
  const enlaces = new Set();

  // 1. Cada pantalla carga sin errores, con su logotipo, imágenes y menú.
  for (const r of PAGS) {
    errs.length = 0; rotos.length = 0;
    const resp = await page.goto(B + r, { waitUntil: "networkidle" });
    const info = await page.evaluate(() => ({
      titulo: document.title,
      // identidad.html dibuja los logotipos en sus propias láminas en lugar de la cabecera.
      marca: !!document.querySelector(location.pathname.endsWith("identidad.html") ? "svg" : "[data-marca] svg, .brand__mark svg, .brand svg"),
      // Las imágenes sin src (detalle y vista previa del catálogo) se rellenan al seleccionar un producto.
      imgsRotas: [...document.images].filter(i => i.getAttribute("src") && i.complete && i.naturalWidth === 0).length,
      links: [...document.querySelectorAll("a[href]")].map(a => a.href)
    }));
    info.links.filter(u => u.startsWith(B) && !u.includes("#")).forEach(u => enlaces.add(u.split("?")[0]));
    ok(resp && resp.status() === 200, `${r}: HTTP ${resp && resp.status()} «${info.titulo}»`);
    ok(info.marca, `${r}: logotipo visible`);
    ok(info.imgsRotas === 0 && rotos.length === 0, `${r}: recursos completos${rotos.length ? " → " + rotos.join(", ") : ""}`);
    ok(errs.length === 0, `${r}: sin errores de consola${errs.length ? " → " + errs.join(" | ") : ""}`);
  }

  // 2. Todos los enlaces internos encontrados en las pantallas responden.
  let malos = [];
  for (const u of enlaces) { const s = (await page.request.get(u)).status(); if (s !== 200) malos.push(s + " " + u.slice(B.length)); }
  ok(malos.length === 0, `enlaces internos: ${enlaces.size} revisados${malos.length ? " → " + malos.join(", ") : ""}`);

  // 3. El inicio de sesión lleva a la pantalla de cada perfil.
  for (const [correo, destino] of [["admin@santarosa.pe", "negocio/panel.html"], ["rosa.quispe@correo.pe", "cliente/portal.html"], ["soporte@creditpyme.pe", "plataforma/panel.html"]]) {
    await page.goto(B + "index.html", { waitUntil: "networkidle" });
    await page.fill("#correo", correo); await page.fill("#clave", "revision2026");
    await page.click("#btn-ingresar");
    await page.waitForURL("**/" + destino, { timeout: 5000 }).catch(() => {});
    ok(page.url().endsWith(destino), `login ${correo} → ${destino}`);
  }

  // 4. Navegación por el menú del administrador del negocio.
  await page.goto(B + "negocio/panel.html", { waitUntil: "networkidle" });
  await page.click(".app-header a[href$='productos.html']");
  await page.waitForURL("**/negocio/productos.html", { timeout: 5000 }).catch(() => {});
  ok(page.url().endsWith("negocio/productos.html"), "menú: Inicio → Catálogo");

  return `BASE=${B}\n` + res.join("\n") + `\nCOMPROBACIONES=${res.length} FALLAS=${fallas}\nRESULTADO=${fallas ? "FALLA" : "OK"}`;
}
