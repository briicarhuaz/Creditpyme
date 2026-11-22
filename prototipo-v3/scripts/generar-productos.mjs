// Genera las imágenes del catálogo como renders vectoriales originales con un mismo «estudio»:
// fondo verde carbón, luz principal desde arriba a la izquierda, sombra de contacto, brillos especulares y textura de material.
// Son ilustraciones vectoriales (no fotografías). Uso: node prototipo-v3/scripts/generar-productos.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const dir = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "assets", "productos");
const F = "Manrope, Segoe UI, Arial, sans-serif";

// Estudio común (400×400)
const estudio = (id, extraDefs = "") => `
  <defs>
    <radialGradient id="${id}bg" cx=".42" cy=".3" r=".95"><stop offset="0" stop-color="#25403a"/><stop offset=".55" stop-color="#0e1c18"/><stop offset="1" stop-color="#050a08"/></radialGradient>
    <radialGradient id="${id}piso" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#2b4a42" stop-opacity=".75"/><stop offset="1" stop-color="#2b4a42" stop-opacity="0"/></radialGradient>
    <radialGradient id="${id}luz" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#ffffff" stop-opacity=".09"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/></radialGradient>
    <filter id="${id}sombra" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="9"/></filter>
    <filter id="${id}suave" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3"/></filter>
    <filter id="${id}grano" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="7" result="n"/>
      <feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 .22 0" result="a"/>
      <feComposite in="a" in2="SourceGraphic" operator="in" result="g"/>
      <feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="g"/></feMerge>
    </filter>
    ${extraDefs}
  </defs>
  <rect width="400" height="400" fill="url(#${id}bg)"/>
  <ellipse cx="130" cy="70" rx="210" ry="150" fill="url(#${id}luz)"/>
  <ellipse cx="200" cy="330" rx="190" ry="44" fill="url(#${id}piso)"/>`;
const sombra = (id, cx, cy, rx, ry, o = .7) => `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="#000" opacity="${o}" filter="url(#${id}sombra)"/>`;
const brillo = (id, d, o = .55) => `<path d="${d}" fill="#fff" opacity="${o}" filter="url(#${id}suave)"/>`;
const svg = (label, body) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" role="img" aria-label="${label}">${body}\n</svg>\n`;

// Lata cilíndrica reutilizable
function lata(id, x, y, w, h, etiquetaFill, texto, sub) {
  const rx = w / 2, ry = w * .16, cx = x + rx;
  return `
  <g>
    <path d="M${x} ${y}V${y + h}A${rx} ${ry} 0 0 0 ${x + w} ${y + h}V${y}Z" fill="url(#${id}metal)"/>
    <path d="M${x} ${y + h * .2}V${y + h * .86}A${rx} ${ry} 0 0 0 ${x + w} ${y + h * .86}V${y + h * .2}A${rx} ${ry} 0 0 1 ${x} ${y + h * .2}Z" fill="${etiquetaFill}"/>
    <path d="M${x} ${y + h * .2}V${y + h * .86}A${rx} ${ry} 0 0 0 ${x + w} ${y + h * .86}V${y + h * .2}A${rx} ${ry} 0 0 1 ${x} ${y + h * .2}Z" fill="url(#${id}cil)"/>
    <text x="${cx}" y="${y + h * .52}" text-anchor="middle" font-family="${F}" font-size="${w * .2}" font-weight="800" fill="#fff" letter-spacing="1">${texto}</text>
    <text x="${cx}" y="${y + h * .68}" text-anchor="middle" font-family="${F}" font-size="${w * .14}" font-weight="600" fill="#dbeafe">${sub}</text>
    <ellipse cx="${cx}" cy="${y}" rx="${rx}" ry="${ry}" fill="url(#${id}tapa)"/>
    <ellipse cx="${cx}" cy="${y}" rx="${rx * .82}" ry="${ry * .78}" fill="none" stroke="#7d8a92" stroke-width="2"/>
    ${brillo(id, `M${x + w * .16} ${y + h * .06}h${w * .1}v${h * .9}h-${w * .1}Z`, .45)}
  </g>`;
}
const metalDefs = (id) => `
    <linearGradient id="${id}metal" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#6d777e"/><stop offset=".18" stop-color="#e9eef1"/><stop offset=".42" stop-color="#b9c3c9"/><stop offset=".75" stop-color="#8e989f"/><stop offset="1" stop-color="#4f585e"/></linearGradient>
    <linearGradient id="${id}cil" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#000" stop-opacity=".45"/><stop offset=".2" stop-color="#fff" stop-opacity=".12"/><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".5"/></linearGradient>
    <radialGradient id="${id}tapa" cx=".4" cy=".35" r=".8"><stop offset="0" stop-color="#f3f6f8"/><stop offset="1" stop-color="#9aa5ac"/></radialGradient>`;

const P = {};

P.leche = () => {
  const id = "l";
  return svg("Leche evaporada: caja de 24 latas y latas de 400 g", estudio(id, metalDefs(id) + `
    <linearGradient id="lcaja" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#a77a47"/><stop offset="1" stop-color="#c9985f"/></linearGradient>
    <linearGradient id="lcajaL" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7a5531"/><stop offset="1" stop-color="#94683c"/></linearGradient>
    <linearGradient id="lcajaT" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ddb07a"/><stop offset="1" stop-color="#c79a62"/></linearGradient>
    <linearGradient id="lazul" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1e4f8f"/><stop offset=".5" stop-color="#2f6fc0"/><stop offset="1" stop-color="#173f73"/></linearGradient>`) + `
  ${sombra(id, 200, 322, 150, 16)}
  <g filter="url(#${id}grano)">
    <path d="M86 126 196 100 314 128 204 156Z" fill="url(#lcajaT)"/>
    <path d="M86 126V270L204 300V156Z" fill="url(#lcajaL)"/>
    <path d="M204 156V300L314 270V128Z" fill="url(#lcaja)"/>
    <path d="M140 113l118 28" stroke="#8a6338" stroke-width="5" opacity=".55"/>
  </g>
  <path d="M222 190l72-19v34l-72 19Z" fill="#f2e6cf" opacity=".9"/>
  <text x="229" y="214" font-family="${F}" font-size="17" font-weight="800" fill="#1e4f8f" transform="rotate(-14 229 214)">24 x 400 g</text>
  ${lata(id, 104, 214, 82, 110, "url(#lazul)", "LECHE", "evaporada")}
  ${lata(id, 196, 226, 82, 104, "url(#lazul)", "LECHE", "entera")}`);
};

function saco(id, colores, marca, linea2, sello) {
  const [c0, c1, c2, c3] = colores;
  return estudio(id, `
    <linearGradient id="${id}s" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="${c0}"/><stop offset=".32" stop-color="${c1}"/><stop offset=".68" stop-color="${c2}"/><stop offset="1" stop-color="${c3}"/></linearGradient>
    <linearGradient id="${id}v" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity=".25"/><stop offset=".25" stop-color="#000" stop-opacity="0"/><stop offset=".8" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".35"/></linearGradient>
    <pattern id="${id}tejido" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M0 3.5h7M3.5 0v7" stroke="#000" stroke-opacity=".09" stroke-width="1.2"/></pattern>`) + `
  ${sombra(id, 200, 328, 120, 15)}
  <g filter="url(#${id}grano)">
    <path d="M118 96c26-12 138-12 164 0l10 22c18 54 20 140 6 192-4 14-14 20-28 20H130c-14 0-24-6-28-20-14-52-12-138 6-192Z" fill="url(#${id}s)"/>
    <path d="M118 96c26-12 138-12 164 0l10 22c18 54 20 140 6 192-4 14-14 20-28 20H130c-14 0-24-6-28-20-14-52-12-138 6-192Z" fill="url(#${id}tejido)"/>
    <path d="M118 96c26-12 138-12 164 0l10 22c18 54 20 140 6 192-4 14-14 20-28 20H130c-14 0-24-6-28-20-14-52-12-138 6-192Z" fill="url(#${id}v)"/>
  </g>
  <path d="M112 104c28-12 148-12 176 0" fill="none" stroke="#000" stroke-opacity=".3" stroke-width="3" stroke-dasharray="7 5"/>
  <path d="M120 92c6-14 14-18 22-14M280 92c-6-14-14-18-22-14" fill="none" stroke="${c1}" stroke-width="9" stroke-linecap="round"/>
  <rect x="134" y="150" width="132" height="122" rx="16" fill="${sello.fondo}"/>
  <rect x="134" y="150" width="132" height="34" rx="16" fill="${sello.banda}"/>
  <rect x="134" y="168" width="132" height="16" fill="${sello.banda}"/>
  <text x="200" y="174" text-anchor="middle" font-family="${F}" font-size="19" font-weight="800" fill="${sello.textoBanda}" letter-spacing="1.5">${marca}</text>
  ${sello.icono}
  <text x="200" y="258" text-anchor="middle" font-family="${F}" font-size="17" font-weight="700" fill="${sello.texto}">${linea2}</text>
  <rect x="172" y="284" width="56" height="22" rx="11" fill="${sello.banda}"/>
  <text x="200" y="300" text-anchor="middle" font-family="${F}" font-size="16" font-weight="800" fill="${sello.textoBanda}">50 kg</text>
  ${brillo(id, "M132 120c-10 50-12 120-2 176h12c-8-56-6-124 4-176Z", .3)}`;
}

P.arroz = () => svg("Saco de arroz extra añejo de 50 kg", saco("a", ["#cfc6ae", "#f7f3e8", "#e6ddc7", "#a99f84"], "MOLISUR", "Extra añejo", {
  fondo: "#0f5132", banda: "#10b981", textoBanda: "#04241a", texto: "#ecfdf5",
  icono: `<g fill="#f7f3e8"><ellipse cx="186" cy="214" rx="7" ry="15" transform="rotate(-24 186 214)"/><ellipse cx="200" cy="208" rx="7" ry="15"/><ellipse cx="214" cy="214" rx="7" ry="15" transform="rotate(24 214 214)"/></g>`
}));

P.azucar = () => svg("Saco de azúcar rubia de 50 kg", saco("z", ["#9c7344", "#e3bd86", "#cfa26b", "#7e5a32"], "DULCEMAR", "Azúcar rubia", {
  fondo: "#fbf3e4", banda: "#d97706", textoBanda: "#2a1503", texto: "#5a3a12",
  icono: `<g><path d="M178 214l14-7 14 7-14 7Z" fill="#fff"/><path d="M178 214v16l14 7v-16Z" fill="#ead9bb"/><path d="M206 214v16l-14 7v-16Z" fill="#d4bd95"/><path d="M198 222l14-7 14 7-14 7Z" fill="#fff"/><path d="M198 222v14l14 7v-14Z" fill="#ead9bb"/><path d="M226 222v14l-14 7v-14Z" fill="#d4bd95"/></g>`
}));

P.aceite = () => {
  const id = "o";
  const botella = (tx, s, op) => `
  <g transform="translate(${tx} 0) scale(${s})" opacity="${op}">
    <rect x="-16" y="70" width="32" height="20" rx="5" fill="url(#otapa)"/>
    <rect x="-20" y="88" width="40" height="8" rx="3" fill="#044d36"/>
    <path d="M-15 96h30v14c26 14 38 34 38 58v112c0 14-10 24-24 24h-58c-14 0-24-10-24-24V168c0-24 12-44 38-58Z" fill="url(#oliq)"/>
    <path d="M-15 96h30v14c26 14 38 34 38 58v112c0 14-10 24-24 24h-58c-14 0-24-10-24-24V168c0-24 12-44 38-58Z" fill="url(#ocil)"/>
    <path d="M-53 150h106M-53 296h106" stroke="#000" stroke-opacity=".12" stroke-width="3"/>
    <rect x="-53" y="196" width="106" height="74" fill="url(#olab)"/>
    <text x="0" y="230" text-anchor="middle" font-family="${F}" font-size="19" font-weight="800" fill="#fff" letter-spacing="1">DORAVAL</text>
    <text x="0" y="254" text-anchor="middle" font-family="${F}" font-size="16" font-weight="600" fill="#d1fae5">900 ml</text>
    ${brillo(id, "M-40 160c-2 40-2 90 0 130h9c-2-40-2-90 0-130Z", .6)}
  </g>`;
  return svg("Botellas de aceite vegetal de 900 ml", estudio(id, `
    <linearGradient id="oliq" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#9a6303"/><stop offset=".25" stop-color="#f9c638"/><stop offset=".55" stop-color="#e9a813"/><stop offset="1" stop-color="#7c4f02"/></linearGradient>
    <linearGradient id="ocil" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".18"/><stop offset=".3" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".3"/></linearGradient>
    <linearGradient id="olab" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#03432f"/><stop offset=".35" stop-color="#0f9b6c"/><stop offset="1" stop-color="#03432f"/></linearGradient>
    <linearGradient id="otapa" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#033b29"/><stop offset=".4" stop-color="#0b8a5e"/><stop offset="1" stop-color="#022a1d"/></linearGradient>`) + `
  ${sombra(id, 205, 330, 135, 15)}
  ${botella(150, .86, .92)}
  ${botella(245, 1, 1)}`);
};

P.fideos = () => {
  const id = "f";
  const paquete = (tx, rot, s) => {
    let hebras = "";
    for (let i = 0; i < 13; i++) hebras += `M${-42 + i * 7} -118V118`;
    return `
  <g transform="translate(${tx} 205) rotate(${rot}) scale(${s})">
    <rect x="-50" y="-130" width="100" height="260" rx="16" fill="url(#fpasta)"/>
    <path d="${hebras}" stroke="#b7791f" stroke-opacity=".55" stroke-width="2.2"/>
    <rect x="-50" y="-130" width="100" height="260" rx="16" fill="url(#fbolsa)"/>
    <path d="M-50 -130h100v24h-100Z" fill="#dfe6ee" opacity=".6"/>
    <path d="M-44 -118h88" stroke="#94a3b8" stroke-width="2.5" stroke-dasharray="4 4"/>
    <rect x="-50" y="18" width="100" height="78" fill="url(#fband)"/>
    <text x="0" y="50" text-anchor="middle" font-family="${F}" font-size="18" font-weight="800" fill="#fff" letter-spacing="1">PASTANOR</text>
    <text x="0" y="74" text-anchor="middle" font-family="${F}" font-size="16" font-weight="600" fill="#fde68a">spaghetti 500 g</text>
    ${brillo(id, "M-38 -100c-3 60-3 140 0 190h10c-3-50-3-130 0-190Z", .55)}
  </g>`;
  };
  return svg("Paquetes de fideos spaghetti de 500 g", estudio(id, `
    <linearGradient id="fpasta" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#d69e2e"/><stop offset=".35" stop-color="#fbd38d"/><stop offset=".7" stop-color="#f6ad55"/><stop offset="1" stop-color="#b7791f"/></linearGradient>
    <linearGradient id="fbolsa" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".05"/><stop offset=".25" stop-color="#fff" stop-opacity=".35"/><stop offset=".5" stop-color="#fff" stop-opacity=".06"/><stop offset="1" stop-color="#000" stop-opacity=".25"/></linearGradient>
    <linearGradient id="fband" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1e3a8a"/><stop offset=".4" stop-color="#2563eb"/><stop offset="1" stop-color="#1e3a8a"/></linearGradient>`) + `
  ${sombra(id, 200, 332, 130, 14)}
  ${paquete(150, -12, .9)}
  ${paquete(240, 7, 1)}`);
};

P.gaseosa = () => {
  const id = "g";
  const bot = (tx, s, op) => `
  <g transform="translate(${tx} 0) scale(${s})" opacity="${op}">
    <rect x="-15" y="52" width="30" height="20" rx="5" fill="url(#gtapa)"/>
    <path d="M-13 72h26v10c24 12 32 30 32 52v26c-6 8-6 18 0 26v118c0 14-10 22-22 22h-46c-12 0-22-8-22-22V186c6-8 6-18 0-26v-26c0-22 8-40 32-52Z" fill="url(#gliq)"/>
    <path d="M-13 72h26v10c24 12 32 30 32 52v26c-6 8-6 18 0 26v118c0 14-10 22-22 22h-46c-12 0-22-8-22-22V186c6-8 6-18 0-26v-26c0-22 8-40 32-52Z" fill="url(#gcil)"/>
    <rect x="-45" y="200" width="90" height="62" fill="url(#glab)"/>
    <text x="0" y="230" text-anchor="middle" font-family="${F}" font-size="17" font-weight="800" fill="#fff" letter-spacing=".5">REFRESCA</text>
    <text x="0" y="252" text-anchor="middle" font-family="${F}" font-size="16" font-weight="700" fill="#fee2e2">3 L</text>
    ${brillo(id, "M-34 120c-4 50-4 130 0 200h8c-3-70-3-150 0-200Z", .5)}
    <path d="M-30 300h60M-24 316h48" stroke="#fff" stroke-opacity=".08" stroke-width="4" stroke-linecap="round"/>
  </g>`;
  return svg("Pack de botellas de gaseosa de 3 litros", estudio(id, `
    <linearGradient id="gliq" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1a0904"/><stop offset=".3" stop-color="#6b2a12"/><stop offset=".55" stop-color="#3f170a"/><stop offset="1" stop-color="#140603"/></linearGradient>
    <linearGradient id="gcil" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".2"/><stop offset=".25" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".3"/></linearGradient>
    <linearGradient id="glab" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7f1d1d"/><stop offset=".4" stop-color="#e11d48"/><stop offset="1" stop-color="#7f1d1d"/></linearGradient>
    <linearGradient id="gtapa" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7f1d1d"/><stop offset=".45" stop-color="#ef4444"/><stop offset="1" stop-color="#5f1414"/></linearGradient>`) + `
  ${sombra(id, 200, 334, 150, 15)}
  ${bot(126, .88, .9)}
  ${bot(274, .88, .9)}
  ${bot(200, 1, 1)}
  <path d="M90 300c70 10 150 10 220 0" fill="none" stroke="#fff" stroke-opacity=".14" stroke-width="7" stroke-linecap="round"/>`);
};

P.reparto = () => {
  const id = "r";
  return svg("Servicio de reparto a domicilio: moto con caja de entrega", estudio(id, `
    <linearGradient id="rcuerpo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4be3aa"/><stop offset="1" stop-color="#04694a"/></linearGradient>
    <linearGradient id="rcaja" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fbf8f1"/><stop offset="1" stop-color="#bdb5a1"/></linearGradient>
    <radialGradient id="rrueda" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#3a4448"/><stop offset="1" stop-color="#0b0f10"/></radialGradient>
    <radialGradient id="rllanta" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#e5eaec"/><stop offset="1" stop-color="#7c878c"/></radialGradient>`) + `
  ${sombra(id, 205, 322, 160, 14)}
  <g stroke="#6ee7b7" stroke-width="6" stroke-linecap="round" opacity=".35"><path d="M30 196h52M18 226h66M38 256h40"/></g>
  <g filter="url(#${id}grano)">
    <rect x="96" y="132" width="100" height="84" rx="12" fill="url(#rcaja)"/>
  </g>
  <path d="M96 158h100" stroke="#a8a08b" stroke-width="3"/>
  <path d="M132 132v26M160 132v26" stroke="#10b981" stroke-width="7"/>
  <text x="146" y="198" text-anchor="middle" font-family="${F}" font-size="16" font-weight="800" fill="#4b5563">ENTREGA</text>
  <path d="M96 252c14-26 46-32 82-28l52 4 24-52h26l-18 46c26 4 42 18 50 38H96Z" fill="url(#rcuerpo)"/>
  ${brillo(id, "M112 246c16-16 40-20 70-18l50 4-4 8-48-4c-28-2-50 2-64 14Z", .4)}
  <path d="M262 172l34-10" stroke="#1f3c33" stroke-width="9" stroke-linecap="round"/>
  <rect x="166" y="218" width="68" height="12" rx="6" fill="#0b1915"/>
  <circle cx="134" cy="286" r="38" fill="url(#rrueda)"/><circle cx="134" cy="286" r="17" fill="url(#rllanta)"/><circle cx="134" cy="286" r="6" fill="#1f2a2e"/>
  <circle cx="290" cy="286" r="38" fill="url(#rrueda)"/><circle cx="290" cy="286" r="17" fill="url(#rllanta)"/><circle cx="290" cy="286" r="6" fill="#1f2a2e"/>
  <circle cx="300" cy="222" r="8" fill="#fef3c7"/>
  ${brillo(id, "M292 214h18v16h-18Z", .7)}
  <g transform="translate(316 86)"><path d="M0 66C-24 36-30 22-30 6a30 30 0 0 1 60 0c0 16-6 30-30 60Z" fill="#fbbf24"/><circle cx="0" cy="6" r="11" fill="#2a1f05"/></g>`);
};

P["sin-imagen"] = () => {
  const id = "s";
  return svg("Sin imagen", estudio(id) + `
  <g fill="none" stroke="#6ee7b7" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" opacity=".7">
    <rect x="116" y="126" width="168" height="148" rx="22"/><circle cx="166" cy="176" r="17"/><path d="m122 254 52-44 40 34 30-24 36 32"/>
  </g>`);
};

for (const [nombre, fn] of Object.entries(P)) fs.writeFileSync(path.join(dir, nombre + ".svg"), fn());
console.log("IMAGENES=" + Object.keys(P).length + " en " + path.relative(process.cwd(), dir));
