# Pruebas

## Prototipo (Hito 1)

| Prueba | Qué comprueba | Cómo ejecutarla |
|---|---|---|
| [`verificar-enlaces.mjs`](verificar-enlaces.mjs) | Que todos los enlaces, imágenes, hojas de estilo y scripts del prototipo existan y usen rutas relativas (necesario para GitHub Pages). Solo requiere Node.js. | `node tests/verificar-enlaces.mjs` |
| [`navegacion.js`](navegacion.js) | En un navegador real: las 17 páginas cargan con HTTP 200, logotipo y recursos completos, sin errores de consola; los enlaces internos responden; el inicio de sesión lleva a la pantalla de cada perfil; el menú navega. Usa Playwright CLI (`playwright-cli`). | `playwright-cli open <URL del prototipo>` y luego `playwright-cli --raw run-code --filename=tests/navegacion.js` |

La URL puede ser la del servidor local (`http://127.0.0.1:8731/prototipo-v3/`) o la publicada (`https://briicarhuaz.github.io/Creditpyme/`).

## Hito 2

Las pruebas unitarias del motor financiero y las pruebas PostgreSQL/API están en [`../backend/tests/`](../backend/tests/). Usan la base aislada `creditpyme_pruebas`; `CREDITPYME_INTEGRACION_OBLIGATORIA=1` evita omisiones si falta conectividad. Nunca se ejecutan fixtures destructivas sobre desarrollo.

### Aplicación funcional 3A y 3B

`test_contratos_frontend.py` valida los ajustes de API. `test_frontend_navegador.py` inicia Uvicorn local y ejecuta [`frontend-e2e.cjs`](frontend-e2e.cjs) con Node, Playwright y Edge en Windows (Chromium en otros sistemas). Usa cuentas ficticias, commits reales y comprobación posterior en otra conexión SQL. No utiliza credenciales de desarrollo.

Node debe poder resolver `playwright`. En Codex se usa el paquete ya incluido en el runtime: declarar `NODE_PATH` con la ruta de paquetes obtenida mediante `load_workspace_dependencies`, sin instalar dependencias. Fuera de Codex se usa la instalación de Playwright del entorno de pruebas. Si Node no lo resuelve, `NODE_PATH` puede apuntar a una carpeta `node_modules` existente que ya contenga `playwright` (por ejemplo, la caché de `npx` del MCP de Playwright), sin instalar dependencias.

```powershell
# Desde backend/, con Node y Playwright disponibles:
$env:CREDITPYME_INTEGRACION_OBLIGATORIA='1'
$env:CREDITPYME_EVIDENCIAS=(Join-Path (Resolve-Path ..) 'tests\evidencias\3a-3b')
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
```

Sin `CREDITPYME_EVIDENCIAS`, las capturas quedan en el directorio temporal de pytest. Con esa configuración se conservan ocho capturas y `resultado.json`, excluidos de Git. Si falta Node/Playwright o no inicia el navegador, el test falla; no informa un recorrido omitido como aprobado.

### Cobranza y estados de cuenta 3C y 3D

`test_frontend_cobranza.py` ejecuta [`frontend-cobranza.cjs`](frontend-cobranza.cjs) con el mismo mecanismo, un reloj fijo inyectado en la API y datos ficticios con commits reales. Con `CREDITPYME_EVIDENCIAS_3C` conserva ocho capturas y `resultado.json` en `tests/evidencias/3c-3d/` (excluidas de Git). `test_cortes_programados.py` valida la tarea periódica de cortes.
