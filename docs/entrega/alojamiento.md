# Alternativas de alojamiento con HTTPS (análisis, sin contratar)

Consulta del 28/11/2026, en fuentes públicas y en las páginas de precios citadas. **Los precios y los planes gratuitos cambian con frecuencia: antes de decidir hay que confirmarlos en la página oficial de cada proveedor.** No se registró ninguna cuenta ni se publicó código.

## Requisitos de CreditPyme para cualquier alojamiento

| Requisito | Por qué importa |
|---|---|
| Un proceso de Python 3.11+ con `uvicorn app.main:crear_app --factory` | Sirve la API y `/app/` desde el mismo origen. Con **un solo worker**, la tarea de cortes no se duplica |
| PostgreSQL 14+ persistente | Variable `DATABASE_URL`; migraciones con `alembic upgrade head` antes de iniciar |
| Imágenes del catálogo persistentes | En disco efímero se perderían al reiniciar. **Desde la migración 0006, en producción se guardan en PostgreSQL (`CREDITPYME_MEDIOS=bd`, tabla `medio_imagen`)**; Cloudinary queda como opción (`CLOUDINARY_URL`) |
| Variables secretas en el panel del proveedor | `CREDITPYME_JWT_SECRETO`, `DATABASE_URL`, `CREDITPYME_ENTORNO=produccion`, `CREDITPYME_CORS_ORIGENES` con el origen HTTPS. Nunca en Git |
| HTTPS | RNF-02 |

## Comparación

| Criterio | A. Render (web) + Neon (PostgreSQL) | B. Railway (plan Hobby) | C. Azure for Students |
|---|---|---|---|
| Costo mensual | $0 en planes gratuitos; Render Starter ≈ $7/mes si se evita la suspensión | $5/mes de suscripción, que incluye $5 de consumo. Prueba con crédito único | $0 con $100 de crédito válido 12 meses (estudiante a tiempo completo, sin tarjeta) |
| HTTPS | Automático (`*.onrender.com`) | Automático (`*.up.railway.app`) | Automático (`*.azurewebsites.net`) |
| PostgreSQL persistente | Neon Free: 1 GB por proyecto y 100 CU-hora/mes, sin vencimiento; se suspende tras 5 min sin uso. **No usar el PostgreSQL gratuito de Render: vence a los 30 días** | Sí, en el mismo proyecto; facturado por uso | Flexible Server B1MS: 750 h, 32 GB y 32 GB de respaldo, gratis 12 meses |
| Imágenes del catálogo | Disco efímero en el plan gratuito: **resuelto guardándolas en Neon** (≤ 2 MiB cada una, normalizadas) | Volúmenes persistentes | App Service conserva `/home` |
| Respaldos | Neon: historial limitado en el plan gratuito. Conviene mantener `respaldo.ps1` contra la URL remota | Revisar la política de respaldos del plan. Mantener pg_dump propio | Respaldos automáticos de Flexible Server incluidos |
| Disponibilidad | Render Free se suspende tras 15 min sin tráfico y tarda ≈ 1 min en despertar; la tarea de cortes no corre mientras duerme (se recupera al iniciar) | Sin suspensión en Hobby | Según el plan de App Service: el F1 gratuito limita la CPU a 60 min/día; B1 se paga con el crédito |
| Facilidad de despliegue | Alta: conectar el repositorio y definir comandos | Alta: proyecto con servicio y base en un panel | Media: más configuración (grupo de recursos, App Service, PostgreSQL, red y firewall) |
| Limitaciones | Arranque en frío (≈ 1 min), dos proveedores | Costo mensual; condiciones del plan gratuito poco claras entre fuentes | Requiere elegibilidad y verificación como estudiante. Al terminar el crédito o los 12 meses se desactiva salvo que se pase a pago por uso. Límites del App Service gratuito |

## Recomendación

1. **Si el equipo es elegible para Azure for Students: alternativa C.**
   - Costo cero durante el curso.
   - PostgreSQL gestionado con respaldos automáticos y disco persistente para las imágenes.
   - Es la opción más sólida para justificar RNF-02 y RNF-07 en la exposición.
   - Usar App Service B1 con cargo al crédito, porque F1 limita la CPU, y confirmar su costo en la calculadora de Azure.
2. **Si no hay elegibilidad o se prioriza la rapidez: alternativa B (Railway Hobby, ≈ $5/mes).**
   - Despliegue más simple, sin suspensión y con volumen para las imágenes.
3. **Alternativa A (Render Free + Neon Free) es la opción preparada en el repositorio, de costo cero y sin tarjeta.** Con la migración 0006 las imágenes ya persisten en Neon; la única limitación es el arranque en frío tras 15 min sin tráfico (abrir la URL un minuto antes de la exposición).

> **Procedimiento vigente, riesgos, ensayo local y reversión:** [`preparacion-despliegue.md`](preparacion-despliegue.md). Esa guía prevalece sobre los pasos resumidos que siguen (por ejemplo, crear Neon con PostgreSQL 16 y verificar `CREDITPYME_SALTOS_PROXY`).

## Pasos de despliegue: Render + Neon (los realiza el equipo con sus cuentas)

Ambas cuentas se crean gratis con «Sign in with GitHub». El asistente no crea cuentas ni maneja credenciales.

1. **Neon** (<https://neon.com>): crear un proyecto (región AWS us-east-1, cercana a Render Virginia) y copiar la *connection string* (`postgresql://…?sslmode=require`).
2. **Render** (<https://dashboard.render.com>): *New → Blueprint*, conectar `briicarhuaz/Creditpyme` y elegir la rama (`main` después del merge del PR). Render lee `render.yaml`.
3. En el formulario del Blueprint completar:
   - `DATABASE_URL`: la cadena de Neon.
   - `CREDITPYME_ADMIN_EMAIL` y `CREDITPYME_ADMIN_CLAVE_INICIAL`: primera cuenta de plataforma (la clave debe cambiarse al ingresar).
   - El secreto JWT lo genera Render. No hace falta Cloudinary.
4. *Apply*. El arranque ejecuta `alembic upgrade head` (migraciones 0001–0006) y crea la cuenta inicial.
5. Comprobar `https://<servicio>.onrender.com/salud` (`{"estado":"ok","base_datos":"ok","version_esquema":"0006"}`) y abrir `https://<servicio>.onrender.com/` (redirige a `/app/`).
6. Ingresar con la cuenta inicial, cambiar la clave y afiliar el primer negocio. Después, borrar `CREDITPYME_ADMIN_CLAVE_INICIAL` del panel.
7. Respaldo de la base remota: `respaldo.ps1 -UrlArchivo <archivo con la URL de Neon, fuera de Git>` (ver `database/README.md`). Los datos de demostración (`sembrar_demo.py`) son solo para una base local.
8. Registrar la URL en el PPT. GitHub Pages sigue publicando solo el prototipo del Hito 1 (`prototipo-v3/`).

## Fuentes

- Render: [límite de 30 días del PostgreSQL gratuito](https://bex.co/blog/2026/09/23/render-free-postgres-30-day-expiry), [plan gratuito](https://hostafrica.co.za/blog/web-development/render-free-tier-hcode/)
- Neon: [límites del plan gratuito](https://neon.com/faqs/free-plan-limits-and-quotas), [precios](https://neon.com/pricing)
- Railway: [planes](https://docs.railway.com/pricing/plans), [precios](https://docs.railway.com/pricing)
- Azure: [Azure for Students](https://azure.microsoft.com/en-us/free/students/)
