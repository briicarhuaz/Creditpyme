/*
 * CreditPyme v3 — armazón común: cabecera, menú por perfil, menú de usuario y pie.
 * Cada página declara en <body>: data-role (negocio | cliente | plataforma), data-page y data-base (ruta a la raíz).
 * Cada perfil solo ve su propio menú; el perfil lo determina la cuenta con la que se inició sesión.
 */
(function () {
  "use strict";
  const body = document.body, role = body.getAttribute("data-role") || "negocio", page = body.getAttribute("data-page"), base = body.getAttribute("data-base") || "";
  const D = window.CP_DATA, I = window.CP.icon;
  const NAV = {
    negocio: [
      { label: "Inicio", href: "negocio/panel.html", page: "panel" },
      { label: "Clientes", children: [
        ["Clientes", "Registro, estado y acceso al portal", "negocio/clientes.html", "clientes"],
        ["Condiciones de crédito", "Límite, tasas, corte y pago por cliente", "negocio/condiciones.html", "condiciones"]] },
      { label: "Catálogo", href: "negocio/productos.html", page: "productos" },
      { label: "Ventas", children: [
        ["Nueva venta al crédito", "Valida el crédito disponible", "negocio/venta.html", "venta"],
        ["Cronogramas", "Cuotas por operación", "negocio/cronograma.html", "cronograma"]] },
      { label: "Cobranza", children: [
        ["Registrar pago", "Importe exigible, mora y prelación", "negocio/pagos.html", "pagos"],
        ["Cuentas corrientes", "Movimientos y saldo por cliente", "negocio/cuenta-corriente.html", "cuenta-corriente"]] },
      { label: "Reportes", href: "negocio/estado-cuenta.html", page: "estado-cuenta" }
    ],
    cliente: [
      { label: "Resumen", href: "cliente/portal.html", page: "portal" },
      { label: "Mis cuotas", href: "cliente/cuotas.html", page: "cuotas" },
      { label: "Pagos y estado de cuenta", href: "cliente/estado-cuenta.html", page: "estado-cuenta-cliente" }
    ],
    plataforma: [
      { label: "Resumen", href: "plataforma/panel.html", page: "panel-plataforma" },
      { label: "Negocios", href: "plataforma/negocios.html", page: "negocios" },
      { label: "Usuarios y accesos", href: "plataforma/usuarios.html", page: "usuarios" }
    ]
  };
  const ROLES = {
    negocio: { nombre: D.negocio.admin.nombre, sub: D.negocio.nombre, correo: D.negocio.admin.correo, ini: D.negocio.admin.iniciales, perfil: "Administrador del negocio", home: "negocio/panel.html" },
    cliente: { nombre: "Rosa María Quispe", sub: "Cliente de " + D.negocio.nombre, correo: "rosa.quispe@correo.pe", ini: "RQ", perfil: "Cliente", home: "cliente/portal.html" },
    plataforma: { nombre: "Equipo CreditPyme", sub: "Administración de la plataforma", correo: "soporte@creditpyme.pe", ini: "CP", perfil: "Administrador de plataforma", home: "plataforma/panel.html" }
  };
  const me = ROLES[role];

  function navHtml() {
    return NAV[role].map(function (it, i) {
      if (it.href) return '<div class="nav__item"><a class="nav__link' + (it.page === page ? " is-active" : "") + '" href="' + base + it.href + '"' + (it.page === page ? ' aria-current="page"' : "") + ">" + it.label + "</a></div>";
      const act = it.children.some(function (c) { return c[3] === page; });
      return '<div class="nav__item"><button type="button" class="nav__link' + (act ? " is-active" : "") + '" aria-expanded="false" aria-controls="m' + i + '">' + it.label + I("chev") + '</button><div class="nav__menu" id="m' + i + '">' +
        it.children.map(function (c) { return '<a href="' + base + c[2] + '"' + (c[3] === page ? ' aria-current="page" style="background:rgba(52,211,153,.08)"' : "") + "><strong>" + c[0] + "</strong><small>" + c[1] + "</small></a>"; }).join("") + "</div></div>";
    }).join("");
  }
  const header = document.createElement("header");
  header.className = "app-header";
  header.innerHTML = '<div class="app-header__inner">' +
    '<a class="brand" href="' + base + me.home + '" data-marca aria-label="CreditPyme, inicio"></a>' +
    '<nav class="nav" id="main-nav" aria-label="Navegación principal">' + navHtml() + "</nav>" +
    '<div class="header-tools">' +
      (role === "negocio" ? '<button type="button" class="icon-btn hide-sm" aria-label="Notificaciones" title="Notificaciones" data-toast="Sin notificaciones nuevas desde el último ingreso.">' + I("bell") + "</button>" : "") +
      '<div class="nav__item user-menu"><button type="button" aria-expanded="false" aria-controls="um"><span class="avatar">' + me.ini + '</span><span class="user-menu__name">' + me.nombre + "<small>" + me.sub + "</small></span></button>" +
        '<div class="nav__menu" id="um"><span class="is-soon" style="color:var(--text);cursor:default"><strong>' + me.nombre + "</strong><small>" + me.perfil + " · " + me.correo + '</small></span><a href="' + base + 'index.html"><strong>Cerrar sesión</strong><small>Volver al inicio de sesión</small></a></div></div>' +
      '<button type="button" class="icon-btn nav-toggle" aria-label="Abrir menú" aria-expanded="false" aria-controls="main-nav">' + I("menu") + "</button>" +
    "</div></div>";
  body.insertBefore(header, body.firstChild);
  const foot = document.createElement("footer");
  foot.className = "app-foot";
  foot.innerHTML = "<span>© 2026 CreditPyme · Gestión de créditos para pequeños negocios</span><span>Montos en soles (S/) · " + D.fechaSistema + "</span>";
  body.appendChild(foot);

  function closeMenus(except) {
    header.querySelectorAll(".nav__item.is-open").forEach(function (n) { if (n !== except) { n.classList.remove("is-open"); n.querySelector(":scope > button").setAttribute("aria-expanded", "false"); } });
  }
  header.addEventListener("click", function (e) {
    const b = e.target.closest(".nav__item > button");
    if (b) { const it = b.parentElement, o = !it.classList.contains("is-open"); closeMenus(it); it.classList.toggle("is-open", o); b.setAttribute("aria-expanded", String(o)); }
    const t = e.target.closest(".nav-toggle");
    if (t) { const n = document.getElementById("main-nav"), o = !n.classList.contains("is-open"); n.classList.toggle("is-open", o); t.setAttribute("aria-expanded", String(o)); t.innerHTML = I(o ? "close" : "menu"); body.style.overflow = o ? "hidden" : ""; }
  });
  document.addEventListener("click", function (e) { if (!e.target.closest(".app-header .nav__item")) closeMenus(null); });
  addEventListener("resize", function () { if (innerWidth > 980) { document.getElementById("main-nav").classList.remove("is-open"); body.style.overflow = ""; } });

  window.CP_MARCA.pintar();
  window.CP.expand();
  const q = new URLSearchParams(location.search);
  if (q.get("ayuda")) addEventListener("load", function () { window.CP.pinHelp(q.get("ayuda")); });
})();
