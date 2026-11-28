/* CreditPyme v3 — utilidades de interfaz sin dependencias. */
(function () {
  "use strict";

  // Íconos de trazo propio (24×24, stroke=currentColor)
  const P = {
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/><path d="M10 20v-6h4v6"/>',
    users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.3-5.5 6.5-5.5s5.9 1.9 6.5 5.5"/><path d="M16 4.8a3.3 3.3 0 0 1 0 6.4"/><path d="M18.5 14.8c1.7.8 2.8 2.5 3 5.2"/>',
    box: '<path d="M3.5 7.5 12 3l8.5 4.5v9L12 21l-8.5-4.5z"/><path d="M3.5 7.5 12 12l8.5-4.5"/><path d="M12 12v9"/>',
    wallet: '<rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18"/><path d="M16 15h2"/><path d="M6 6V5a2 2 0 0 1 2-2h9"/>',
    calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17"/><path d="M8 3v4M16 3v4"/>',
    file: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 12h6M9 16h6"/>',
    chart: '<path d="M4 20V4"/><path d="M4 20h16"/><path d="M8 16v-4M12 16V8M16 16v-6"/>',
    chev: '<path d="m6 9 6 6 6-6"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4-4"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    checkCircle: '<circle cx="12" cy="12" r="9"/><path d="m8 12.3 2.8 2.8L16.2 9.6"/>',
    alert: '<path d="M12 3.5 2.8 19.5h18.4z"/><path d="M12 10v4.5M12 17.2v.3"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8v.3"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 2"/>',
    edit: '<path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
    eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    eyeOff: '<path d="M3 3l18 18"/><path d="M10.6 5.6A9.9 9.9 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-3.2 3.9M6.4 6.9C3.9 8.6 2.5 12 2.5 12S6 18.5 12 18.5c1.6 0 3-.4 4.2-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
    download: '<path d="M12 4v11"/><path d="m7 10.5 5 5 5-5"/><path d="M4.5 20h15"/>',
    logout: '<path d="M14 4h4.5A1.5 1.5 0 0 1 20 5.5v13a1.5 1.5 0 0 1-1.5 1.5H14"/><path d="M10 16.5 5.5 12 10 7.5M5.5 12H15"/>',
    store: '<path d="M4 9.5 5.5 4h13L20 9.5"/><path d="M4 9.5a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0 2.7 2.7 0 0 0 5.3 0"/><path d="M5.5 11.5V20h13v-8.5"/><path d="M10 20v-4.5h4V20"/>',
    shield: '<path d="M12 3 4.5 6v6c0 4.4 3.2 7.8 7.5 9 4.3-1.2 7.5-4.6 7.5-9V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    percent: '<path d="M19 5 5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>',
    pago: '<rect x="3" y="6" width="18" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.6"/><path d="M6.5 9.5v.01M17.5 14.5v.01"/>',
    venta: '<path d="M3 4h2.2l2.3 11h10.8l2-8H6.3"/><circle cx="9.5" cy="19" r="1.4"/><circle cx="17" cy="19" r="1.4"/>',
    lock: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
    mail: '<rect x="3" y="5.5" width="18" height="13" rx="2.5"/><path d="m4 7 8 6 8-6"/>',
    ban: '<circle cx="12" cy="12" r="8.5"/><path d="m6 6 12 12"/>',
    refresh: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4.5v4h-4"/>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    arrowUp: '<path d="M7 17 17 7M9 7h8v8"/>',
    filter: '<path d="M4 5h16l-6 7.5V19l-4-2v-4.5z"/>',
    image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle cx="9" cy="10" r="1.8"/><path d="m4 17.5 5-4.5 4 3.5 3-2.5 4 3.5"/>',
    bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0"/>',
    tag: '<path d="M3.5 12.5V4.5h8l9 9-8 8z"/><circle cx="8" cy="9" r="1.5"/>',
    truck: '<path d="M3 6.5h11v9H3z"/><path d="M14 9.5h4l3 3v3h-7"/><circle cx="7" cy="17.5" r="1.8"/><circle cx="17.5" cy="17.5" r="1.8"/>',
    report: '<path d="M5 3.5h10l4 4v13H5z"/><path d="M9 16v-3M12 16v-6M15 16v-4"/>',
    cart: '<path d="M3 4h2.2l2.3 11h10.8l2-8H6.3"/><circle cx="9.5" cy="19" r="1.4"/><circle cx="17" cy="19" r="1.4"/>',
    trash: '<path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
    alerta: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.2v.3"/>',
    reloj: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 2"/>',
    corte: '<path d="M4 4v16h16"/><path d="M8 14l3-3 3 2 5-6"/>',
    sparkle: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>'
  };
  function icon(name, cls) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"' +
      (cls ? ' class="' + cls + '"' : "") + ">" + (P[name] || "") + "</svg>";
  }
  function money(v, symbol) {
    const n = Number(v), s = Math.abs(n).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return (n < 0 ? "−" : "") + (symbol === false ? "" : "S/ ") + s;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function badge(text) {
    const map = { "Activo": "ok", "Al día": "ok", "Vigente": "ok", "Pagada": "ok", "Pendiente": "warn", "Por vencer": "warn", "En gracia": "ok", "Vencida": "bad", "Rechazada": "bad", "Inactivo": "info", "Cancelada": "info" };
    return '<span class="badge badge--' + (map[text] || "info") + '">' + esc(text) + "</span>";
  }
  function help(title, text) {
    return '<button type="button" class="help" data-help-title="' + esc(title) + '" data-help="' + esc(text) + '" aria-label="Ayuda: ' + esc(title) + '" aria-expanded="false">?</button>';
  }

  /* ---------- Ayuda contextual ---------- */
  let pop, owner = null, fijada = false;
  function showHelp(btn) {
    if (!pop) { pop = document.createElement("div"); pop.className = "popover"; pop.id = "cp-popover"; pop.setAttribute("role", "tooltip"); document.body.appendChild(pop); }
    pop.innerHTML = "<strong>" + esc(btn.getAttribute("data-help-title")) + "</strong>" + btn.getAttribute("data-help");
    pop.classList.add("is-visible");
    if (owner && owner !== btn) owner.setAttribute("aria-expanded", "false");
    owner = btn; btn.setAttribute("aria-expanded", "true"); btn.setAttribute("aria-describedby", "cp-popover");
    const r = btn.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
    let top = r.bottom + 10; if (top + ph > innerHeight - 12) top = r.top - ph - 10;
    pop.style.left = Math.min(Math.max(12, r.left + r.width / 2 - pw / 2), innerWidth - pw - 12) + "px";
    pop.style.top = Math.max(12, top) + "px";
  }
  function hideHelp() { if (!owner) return; fijada = false; pop.classList.remove("is-visible"); owner.setAttribute("aria-expanded", "false"); owner.removeAttribute("aria-describedby"); owner = null; }

  /* ---------- Aviso ---------- */
  let toastEl, toastT;
  function toast(msg) {
    if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "toast"; toastEl.setAttribute("role", "status"); document.body.appendChild(toastEl); }
    toastEl.innerHTML = icon("checkCircle") + "<span>" + msg + "</span>";
    toastEl.classList.add("is-visible");
    clearTimeout(toastT); toastT = setTimeout(function () { toastEl.classList.remove("is-visible"); }, 3400);
  }

  /* ---------- Panel lateral y modal ---------- */
  let scrim, lastFocus = null;
  const stack = [];
  function open(sel) {
    const el = document.querySelector(sel);
    if (!el) return;
    if (!scrim) { scrim = document.createElement("div"); scrim.className = "scrim"; scrim.addEventListener("click", function () { close(); }); document.body.appendChild(scrim); }
    if (!stack.length) lastFocus = document.activeElement;
    stack.push(el);
    scrim.classList.add("is-open"); scrim.style.zIndex = el.classList.contains("modal") ? 95 : 80;
    el.classList.add("is-open"); el.setAttribute("aria-hidden", "false");
    const f = el.querySelector("[data-autofocus], input, select, textarea, button");
    if (f) setTimeout(function () { f.focus(); }, 180);
  }
  function close(el) {
    el = el || stack[stack.length - 1];
    if (!el) return;
    el.classList.remove("is-open"); el.setAttribute("aria-hidden", "true");
    stack.splice(stack.indexOf(el), 1);
    if (stack.length) { scrim.style.zIndex = stack[stack.length - 1].classList.contains("modal") ? 95 : 80; }
    else { scrim.classList.remove("is-open"); if (lastFocus) lastFocus.focus(); }
  }

  /* ---------- Gráfico de barras (una serie, la primera barra resaltada) ---------- */
  function barChart(el, data, opts) {
    opts = opts || {};
    const W = Math.max(300, Math.min(900, Math.round(el.clientWidth || 640))), H = W < 520 ? 230 : 290;
    const pad = { t: 30, r: 6, b: 34, l: 50 };
    const max = Math.max.apply(null, data.map(function (d) { return d.value; }));
    const step = Math.pow(10, Math.floor(Math.log10(max))) / 2, top = Math.ceil(max / step) * step;
    const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b, bw = Math.min(56, iw / data.length * 0.52);
    let s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(opts.label || "Gráfico") + '"><defs>' +
      '<linearGradient id="bar-strong" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6ee7b7"/><stop offset="1" stop-color="#059669"/></linearGradient>' +
      '<linearGradient id="bar-soft" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="rgba(110,231,183,.42)"/><stop offset="1" stop-color="rgba(16,185,129,.12)"/></linearGradient></defs>';
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + ih - ih * i / 4;
      s += '<line class="grid-line" x1="' + pad.l + '" x2="' + (W - pad.r) + '" y1="' + y + '" y2="' + y + '"/>';
      s += '<g class="axis"><text x="' + (pad.l - 10) + '" y="' + (y + 4) + '" text-anchor="end">' + money(top * i / 4, false).replace(".00", "") + "</text></g>";
    }
    data.forEach(function (d, i) {
      const cx = pad.l + iw * (i + .5) / data.length, h = Math.max(3, ih * d.value / top), x = cx - bw / 2, y = pad.t + ih - h, r = Math.min(8, h / 2);
      s += '<path class="bar' + (i === 0 ? " is-next" : "") + '" data-idx="' + i + '" d="M' + x + "," + (pad.t + ih) + "V" + (y + r) + "Q" + x + "," + y + " " + (x + r) + "," + y + "H" + (x + bw - r) + "Q" + (x + bw) + "," + y + " " + (x + bw) + "," + (y + r) + "V" + (pad.t + ih) + 'Z"/>';
      const narrow = W < 520;
      if (d.label) s += '<text class="bar-label" x="' + (narrow ? x : cx) + '" y="' + (y - 10) + '" text-anchor="' + (narrow ? "start" : "middle") + '">' + (narrow ? d.label.replace("S/ ", "") : d.label) + "</text>";
      s += '<g class="axis"><text x="' + cx + '" y="' + (H - 10) + '" text-anchor="middle">' + esc(narrow ? d.name.split(" ")[0] : d.name) + "</text></g>";
      s += '<rect class="hit" data-idx="' + i + '" x="' + (cx - iw / data.length / 2) + '" y="' + pad.t + '" width="' + (iw / data.length) + '" height="' + ih + '" fill="transparent"/>';
    });
    el.innerHTML = s + "</svg><div class=\"chart-tip\"></div>";
    const tip = el.querySelector(".chart-tip"), svg = el.querySelector("svg");
    el.querySelectorAll(".hit").forEach(function (hit) {
      hit.addEventListener("mouseenter", function () {
        const i = +hit.getAttribute("data-idx"), d = data[i], sr = svg.getBoundingClientRect(), er = el.getBoundingClientRect();
        el.querySelectorAll(".bar").forEach(function (b) { b.classList.toggle("is-dim", +b.getAttribute("data-idx") !== i); });
        tip.innerHTML = "<b>" + esc(d.full || d.name) + "</b><br>" + money(d.value) + (d.detail ? " · " + d.detail : "");
        tip.style.left = (sr.left - er.left + (pad.l + iw * (i + .5) / data.length) * sr.width / W) + "px";
        tip.style.top = (sr.top - er.top + (pad.t + ih - ih * d.value / top) * sr.height / H) + "px";
        tip.classList.add("is-visible");
      });
      hit.addEventListener("mouseleave", function () { tip.classList.remove("is-visible"); el.querySelectorAll(".bar").forEach(function (b) { b.classList.remove("is-dim"); }); });
    });
  }

  /* ---------- Expansión de ayudas <i data-h> e íconos <i data-i> ---------- */
  function expand(scope) {
    (scope || document).querySelectorAll("[data-h]").forEach(function (el) {
      const k = el.getAttribute("data-h"), h = (window.CP_AYUDAS || {})[k];
      if (!h) { console.warn("Ayuda no definida:", k); return; }
      const t = document.createElement("span"); t.innerHTML = help(h[0], h[1]);
      t.firstChild.setAttribute("data-help-id", k); el.replaceWith(t.firstChild);
    });
    (scope || document).querySelectorAll("[data-i]").forEach(function (el) { el.outerHTML = icon(el.getAttribute("data-i")); });
  }

  /* ---------- Delegación global ---------- */
  document.addEventListener("click", function (e) {
    const h = e.target.closest(".help");
    // Clic fija la ayuda (el paso del cursor solo la muestra); un segundo clic la cierra
    if (h) { e.preventDefault(); e.stopPropagation(); if (owner === h && fijada) hideHelp(); else { showHelp(h); fijada = true; } return; }
    if (owner && !e.target.closest(".popover")) hideHelp();
    const o = e.target.closest("[data-open]"); if (o) { e.preventDefault(); open(o.getAttribute("data-open")); return; }
    const c = e.target.closest("[data-close]"); if (c) { e.preventDefault(); close(c.closest(".drawer, .modal")); return; }
    const t = e.target.closest("[data-toast]");
    if (t && !t.disabled) { e.preventDefault(); toast(t.getAttribute("data-toast")); if (t.hasAttribute("data-close-after")) close(t.closest(".drawer, .modal")); return; }
    const tab = e.target.closest("[role=tab]");
    if (tab) {
      tab.closest("[role=tablist]").querySelectorAll("[role=tab]").forEach(function (b) {
        const on = b === tab; b.setAttribute("aria-selected", String(on));
        const p = document.getElementById(b.getAttribute("aria-controls")); if (p) p.hidden = !on;
      });
    }
    const seg = e.target.closest(".segmented button");
    if (seg) {
      seg.parentElement.querySelectorAll("button").forEach(function (b) { b.setAttribute("aria-pressed", String(b === seg)); });
      seg.parentElement.dispatchEvent(new CustomEvent("change", { detail: seg.getAttribute("data-value"), bubbles: true }));
    }
  });
  document.addEventListener("mouseover", function (e) { const h = e.target.closest(".help"); if (h && matchMedia("(hover: hover)").matches) showHelp(h); });
  document.addEventListener("mouseout", function (e) { const h = e.target.closest(".help"); if (h && owner === h && !fijada && matchMedia("(hover: hover)").matches) hideHelp(); });
  document.addEventListener("focusin", function (e) { if (e.target.classList && e.target.classList.contains("help")) showHelp(e.target); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { if (owner) hideHelp(); else close(); } });
  addEventListener("scroll", function () { if (!fijada) hideHelp(); }, { passive: true });
  // Filtro de texto para tablas: <input data-filter="#tbody">
  document.addEventListener("input", function (e) {
    const sel = e.target.getAttribute && e.target.getAttribute("data-filter"); if (!sel) return;
    const q = e.target.value.trim().toLowerCase();
    document.querySelectorAll(sel + " tr").forEach(function (tr) { tr.hidden = q && tr.textContent.toLowerCase().indexOf(q) === -1; });
  });
  // Abre y fija una ayuda por su clave (se usa para las capturas: ?ayuda=clave)
  function pinHelp(id) {
    const b = document.querySelector('[data-help-id="' + id + '"]'); if (!b) return;
    b.scrollIntoView({ block: "center" }); setTimeout(function () { showHelp(b); fijada = true; }, 80);
  }

  window.CP = { icon: icon, money: money, esc: esc, badge: badge, help: help, toast: toast, open: open, close: close, barChart: barChart, expand: expand, showHelp: showHelp, pinHelp: pinHelp,
    openDrawer: open, closeDrawers: function () { while (stack.length) close(); } };
})();
