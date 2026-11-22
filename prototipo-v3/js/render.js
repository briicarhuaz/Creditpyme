/* CreditPyme — componentes de presentación compartidos entre pantallas. */
(function () {
  "use strict";
  const D = window.CP_DATA, C = window.CP;

  function cliente(id) { return D.clientes.find(function (c) { return c.id === id; }); }
  function producto(id) { return D.productos.find(function (p) { return p.id === id; }); }
  function operacion(id) { return D.operaciones.find(function (o) { return o.id === id; }); }
  function iniciales(n) { return n.split(" ").filter(Boolean).slice(0, 2).map(function (w) { return w[0]; }).join(""); }

  // Miniatura con la imagen del producto o servicio
  function prodThumb(p) {
    const base = document.body.getAttribute("data-base") || "";
    return '<span class="prod-thumb' + (p.estado !== "Activo" ? " prod-thumb--off" : "") + '" aria-hidden="true"><img src="' + base + "assets/productos/" + (p.img || "sin-imagen") + '.svg" alt=""></span>';
  }

  function personCell(nombre, sub) {
    return '<div class="row" style="flex-wrap:nowrap;gap:10px"><span class="avatar" style="width:32px;height:32px;font-size:11px">' +
      iniciales(nombre) + '</span><div><div class="cell-main">' + C.esc(nombre) + '</div>' + (sub ? '<div class="cell-sub">' + sub + "</div>" : "") + "</div></div>";
  }

  // Fila de operación para tablas de resumen
  function opRow(o, base) {
    const c = cliente(o.cliente);
    const total = o.modalidad === "Pago único" ? (o.montoVenc != null ? C.money(o.montoVenc) : "—") :
      (o.cuota ? o.cuotas + " × " + C.money(o.cuota) : "—");
    return "<tr" + (o.estado === "Rechazada" ? ' class="is-muted"' : "") + ">" +
      '<td class="td-main" data-label="Operación"><a class="mono" href="' + base + "negocio/cronograma.html?op=" + o.id + '">' + o.id + '</a><div class="cell-sub">' + o.fecha + "</div></td>" +
      '<td data-label="Cliente">' + C.esc(c.nombre) + "</td>" +
      '<td data-label="Modalidad"><span class="tag">' + (o.modalidad === "Cuotas" ? o.cuotas + " cuotas" : "Pago único") + "</span></td>" +
      '<td class="num" data-label="Monto (P)">' + C.money(o.capital) + "</td>" +
      '<td class="num" data-label="Cuota / al vencimiento">' + total + "</td>" +
      '<td data-label="Estado">' + C.badge(o.estado) + "</td></tr>";
  }

  function clienteOptions(selected, soloActivos) {
    return D.clientes.filter(function (c) { return !soloActivos || c.estado === "Activo"; }).map(function (c) {
      return '<option value="' + c.id + '"' + (c.id === selected ? " selected" : "") + ">" + C.esc(c.nombre) + " · DNI " + c.doc + "</option>";
    }).join("");
  }

  function cronogramaRows(opId) {
    return (D.cronogramas[opId] || []).map(function (r, i, arr) {
      const last = i === arr.length - 1;
      return "<tr>" +
        '<td class="td-main" data-label="N.º"><b>Cuota ' + r[0] + "</b>" + (last ? ' <span class="tag" title="La última cuota absorbe el ajuste por redondeo">ajuste final</span>' : "") + "</td>" +
        '<td data-label="Vencimiento">' + r[1] + "</td>" +
        '<td class="num" data-label="Saldo inicial">' + C.money(r[2], false) + "</td>" +
        '<td class="num" data-label="Interés">' + C.money(r[3], false) + "</td>" +
        '<td class="num" data-label="Amortización">' + C.money(r[4], false) + "</td>" +
        '<td class="num" data-label="Cuota"><b>' + C.money(r[5], false) + "</b></td>" +
        '<td class="num" data-label="Saldo final">' + C.money(r[6], false) + "</td>" +
        '<td data-label="Estado">' + C.badge(i === 0 ? "Por vencer" : "Programada") + "</td></tr>";
    }).join("");
  }
  function cronogramaTotales(opId) {
    const rows = D.cronogramas[opId] || [];
    const sum = function (k) { return rows.reduce(function (a, r) { return a + r[k]; }, 0); };
    return { interes: sum(3), amort: sum(4), cuotas: sum(5) };
  }

  window.CPR = { cliente: cliente, producto: producto, operacion: operacion, prodThumb: prodThumb, personCell: personCell, opRow: opRow, clienteOptions: clienteOptions, cronogramaRows: cronogramaRows, cronogramaTotales: cronogramaTotales, iniciales: iniciales };
})();
