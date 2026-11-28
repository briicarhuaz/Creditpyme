/*
 * CreditPyme — conceptos de identidad (propuestas para elección; ninguno adoptado aún).
 * Cada símbolo se dibuja en una cuadrícula de 64×64 con dos tintas:
 *   A = esmeralda (marca)   B = tinta de contraste (blanco cálido sobre oscuro, carbón sobre claro)
 * Este archivo lo usan las pantallas y scripts/generar-logos.mjs (que exporta los SVG editables).
 */
(function (root) {
  "use strict";
  var CONCEPTOS = {
    1: {
      nombre: "Toldo ascendente",
      idea: "Crecimiento económico y pequeños negocios",
      texto: "Las franjas del toldo de una bodega cuelgan de una barra que sube: cada franja es más larga que la anterior y forma, a la vez, un gráfico de crecimiento. Une la imagen del comercio de barrio con la evolución de su negocio.",
      simbolo: function (A, B) {
        return '<path d="M6 29V46a5.5 5.5 0 0 0 11 0V24.8Z" fill="' + A + '"/>' +
          '<path d="M19.5 23.8V46a5.5 5.5 0 0 0 11 0V19.6Z" fill="' + B + '"/>' +
          '<path d="M33 18.6V46a5.5 5.5 0 0 0 11 0V14.4Z" fill="' + A + '"/>' +
          '<path d="M46.5 13.4V46a5.5 5.5 0 0 0 11 0V9.2Z" fill="' + B + '"/>' +
          '<path d="M5 26.4 59 5.6" stroke="' + B + '" stroke-width="4.5" stroke-linecap="round"/>' +
          '<path d="M6 58.5H57.5" stroke="' + B + '" stroke-width="3.5" stroke-linecap="round" opacity=".55"/>';
      }
    },
    2: {
      nombre: "Ciclo de crédito",
      idea: "Flujo financiero, crédito y control",
      texto: "Un ciclo casi cerrado representa el recorrido del crédito: compra, corte y pago. El punto que completa el anillo es el pago que llega a tiempo, y el trazo interior es la verificación: control y orden sobre cada cuenta.",
      simbolo: function (A, B) {
        return '<path d="M48.38 20.53A20 20 0 1 0 48.38 43.47" fill="none" stroke="' + A + '" stroke-width="7" stroke-linecap="round"/>' +
          '<circle cx="53" cy="32" r="4.6" fill="' + B + '"/>' +
          '<path d="M23.5 33.5 29.5 39.5 40.5 25.5" fill="none" stroke="' + B + '" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>';
      }
    },
    3: {
      nombre: "Monograma CP",
      idea: "Monograma de las letras C y P",
      texto: "La C esmeralda abraza a la P, y el lazo de la P sale por la abertura de la C. Las dos letras quedan entrelazadas en un solo trazo continuo: el crédito (C) que sostiene al pequeño negocio (P).",
      simbolo: function (A, B) {
        return '<path d="M40.73 19.27A18 18 0 1 0 40.73 44.73" fill="none" stroke="' + A + '" stroke-width="7" stroke-linecap="round"/>' +
          '<path d="M30 53V22H40.5a9 9 0 0 1 0 18H30" fill="none" stroke="' + B + '" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>';
      }
    }
  };
  var TINTAS = { oscuro: { A: "#34d399", B: "#f4f1ea", T: "#f4f1ea", P: "#34d399" }, claro: { A: "#059669", B: "#0c1a16", T: "#0c1a16", P: "#059669" } };

  function simboloSvg(n, fondo, extra) {
    var t = TINTAS[fondo || "oscuro"];
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" ' + (extra || 'role="img" aria-label="CreditPyme"') + ">" + CONCEPTOS[n].simbolo(t.A, t.B) + "</svg>";
  }
  function horizontalSvg(n, fondo) {
    var t = TINTAS[fondo || "oscuro"];
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 268 64" role="img" aria-label="CreditPyme">' +
      CONCEPTOS[n].simbolo(t.A, t.B) +
      '<text x="78" y="42.5" font-family="Manrope, Segoe UI, Arial, sans-serif" font-size="29" font-weight="800" letter-spacing="-1.1" fill="' + t.T + '">Credit<tspan font-weight="500" fill="' + t.P + '">Pyme</tspan></text></svg>';
  }
  // Logotipo aprobado por el usuario: concepto 1, «Toldo ascendente». Los conceptos 2 y 3 se conservan solo como registro.
  var APROBADO = 1;
  function activo() { return APROBADO; }
  // Ícono de aplicación y favicon: símbolo sobre baldosa verde carbón
  function iconoSvg() {
    var t = TINTAS.oscuro;
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="CreditPyme">' +
      '<defs><linearGradient id="t" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#173a30"/><stop offset="1" stop-color="#08130f"/></linearGradient></defs>' +
      '<rect width="64" height="64" rx="15" fill="url(#t)"/><g transform="translate(9 9) scale(.72)">' + CONCEPTOS[APROBADO].simbolo(t.A, t.B) + "</g></svg>";
  }
  function pintar(scope) {
    var n = activo();
    (scope || document).querySelectorAll("[data-marca]").forEach(function (el) {
      var fondo = el.getAttribute("data-fondo") || "oscuro";
      el.innerHTML = '<span class="brand__mark">' + simboloSvg(n, fondo, 'aria-hidden="true"') + '</span><span class="brand__word">Credit<b>Pyme</b></span>';
    });
  }
  root.CP_MARCA = { CONCEPTOS: CONCEPTOS, TINTAS: TINTAS, APROBADO: APROBADO, simboloSvg: simboloSvg, horizontalSvg: horizontalSvg, iconoSvg: iconoSvg, activo: activo, pintar: pintar };
  if (typeof module !== "undefined") module.exports = root.CP_MARCA;
})(typeof window !== "undefined" ? window : globalThis);
