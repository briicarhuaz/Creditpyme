# Pruebas

## Prototipo (Hito 1)

| Prueba | Qué comprueba | Cómo ejecutarla |
|---|---|---|
| [`verificar-enlaces.mjs`](verificar-enlaces.mjs) | Que todos los enlaces, imágenes, hojas de estilo y scripts del prototipo existan y usen rutas relativas (necesario para GitHub Pages). Solo requiere Node.js. | `node tests/verificar-enlaces.mjs` |
| [`navegacion.js`](navegacion.js) | En un navegador real: las 17 páginas cargan con HTTP 200, logotipo y recursos completos, sin errores de consola; los enlaces internos responden; el inicio de sesión lleva a la pantalla de cada perfil; el menú navega. Usa Playwright CLI (`playwright-cli`). | `playwright-cli open <URL del prototipo>` y luego `playwright-cli --raw run-code --filename=tests/navegacion.js` |

La URL puede ser la del servidor local (`http://127.0.0.1:8731/prototipo-v3/`) o la publicada (`https://briicarhuaz.github.io/Creditpyme/`).

## Hito 2

Las pruebas unitarias del motor financiero están en [`../backend/tests/`](../backend/tests/), junto al código que prueban, y usan como valores esperados los casos verificados del Hito 1. Instrucciones en [`../backend/README.md`](../backend/README.md#ejecutar-las-pruebas). Las pruebas de integración de la API se agregarán en la fase siguiente.
