// Exporta el logotipo aprobado (concepto 1) en sus variantes de uso, y el registro de los tres conceptos.
// Uso: node prototipo-v3/scripts/generar-logos.mjs
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const raiz = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const M = createRequire(import.meta.url)(path.join(raiz, "js", "marca.js"));
const dirLogo = path.join(raiz, "assets", "logo");
const dirConceptos = path.join(raiz, "assets", "logos");
fs.mkdirSync(dirLogo, { recursive: true });
fs.mkdirSync(dirConceptos, { recursive: true });
const n = M.APROBADO;
const salida = {
  "creditpyme-horizontal-oscuro.svg": M.horizontalSvg(n, "oscuro"),
  "creditpyme-horizontal-claro.svg": M.horizontalSvg(n, "claro"),
  "creditpyme-simbolo-oscuro.svg": M.simboloSvg(n, "oscuro"),
  "creditpyme-simbolo-claro.svg": M.simboloSvg(n, "claro"),
  "favicon.svg": M.iconoSvg()
};
for (const [f, svg] of Object.entries(salida)) fs.writeFileSync(path.join(dirLogo, f), svg + "\n");
for (const c of [1, 2, 3]) for (const fondo of ["oscuro", "claro"]) {
  fs.writeFileSync(path.join(dirConceptos, `concepto-${c}-simbolo-${fondo}.svg`), M.simboloSvg(c, fondo) + "\n");
  fs.writeFileSync(path.join(dirConceptos, `concepto-${c}-horizontal-${fondo}.svg`), M.horizontalSvg(c, fondo) + "\n");
}
console.log("LOGO_APROBADO=concepto " + n + " · variantes=" + Object.keys(salida).length + " · registro de conceptos=12");
