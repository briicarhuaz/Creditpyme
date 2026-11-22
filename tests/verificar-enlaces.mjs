// Comprueba que todos los enlaces y recursos locales del prototipo existan y que las rutas sean relativas
// (requisito para que funcione en GitHub Pages, que publica el sitio en /Creditpyme/).
// Uso: node tests/verificar-enlaces.mjs [carpeta]   (por defecto prototipo-v3)
import fs from "node:fs";
import path from "node:path";

const raiz = path.resolve(process.argv[2] || "prototipo-v3");
const errores = [];
let revisados = 0;

const archivos = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
  const p = path.join(dir, e.name);
  return e.isDirectory() ? archivos(p) : [p];
});
const externo = (u) => /^(https?:|mailto:|tel:|data:|javascript:|#)/i.test(u) || u.includes("${") || u.includes("' +");
const rel = (p) => path.relative(raiz, p).replaceAll("\\", "/");

function comprobar(desde, url, origen) {
  if (!url || externo(url)) return;
  revisados++;
  if (url.startsWith("/")) { errores.push(`${origen}: ruta absoluta «${url}» (falla en GitHub Pages)`); return; }
  const destino = path.resolve(path.dirname(desde), url.split(/[?#]/)[0]);
  if (!destino.startsWith(raiz)) errores.push(`${origen}: «${url}» sale de la carpeta publicada`);
  else if (!fs.existsSync(destino)) errores.push(`${origen}: no existe «${url}»`);
}

const todos = archivos(raiz);
for (const f of todos.filter((f) => f.endsWith(".html"))) {
  const html = fs.readFileSync(f, "utf8");
  for (const m of html.matchAll(/\s(?:href|src)=["']([^"']+)["']/g)) comprobar(f, m[1], rel(f));
  // data-base: ruta desde la página hasta la raíz, usada por js/layout.js para construir el menú.
  const base = html.match(/data-base=["']([^"']*)["']/);
  if (base) {
    const esperado = "../".repeat(rel(f).split("/").length - 1);
    if (base[1] !== esperado) errores.push(`${rel(f)}: data-base «${base[1]}», se esperaba «${esperado}»`);
  }
}
for (const f of todos.filter((f) => f.endsWith(".css"))) {
  for (const m of fs.readFileSync(f, "utf8").matchAll(/url\(\s*["']?([^"')]+)["']?\s*\)/g)) comprobar(f, m[1], rel(f));
}
// Destinos de navegación escritos en JavaScript (menús por perfil e inicio de sesión), relativos a la raíz.
for (const f of todos.filter((f) => f.endsWith(".js") || f.endsWith("index.html"))) {
  for (const m of fs.readFileSync(f, "utf8").matchAll(/["']((?:negocio|cliente|plataforma)\/[\w-]+\.html)["']/g)) {
    comprobar(path.join(raiz, "x"), m[1], rel(f));
  }
}

console.log(`Carpeta: ${path.basename(raiz)}`);
console.log(`Referencias locales revisadas: ${revisados}`);
if (errores.length) { console.log(`ERRORES (${errores.length}):`); errores.forEach((e) => console.log("  - " + e)); process.exit(1); }
console.log("RESULTADO=OK");
