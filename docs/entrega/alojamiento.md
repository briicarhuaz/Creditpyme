# Alternativas de alojamiento con HTTPS (análisis, sin contratar)

Consulta del 28/11/2026, en fuentes públicas y en las páginas de precios citadas. **Los precios y los planes gratuitos cambian con frecuencia: antes de decidir hay que confirmarlos en la página oficial de cada proveedor.** No se registró ninguna cuenta ni se publicó código.

## Requisitos de CreditPyme para cualquier alojamiento

| Requisito | Por qué importa |
|---|---|
| Un proceso de Python 3.11+ con `uvicorn app.main:crear_app --factory` | Sirve la API y `/app/` desde el mismo origen. Con **un solo worker**, la tarea de cortes no se duplica |
| PostgreSQL 14+ persistente | Variable `DATABASE_URL`; migraciones con `alembic upgrade head` antes de iniciar |
| Disco persistente o almacenamiento de objetos para las imágenes del catálogo (`CREDITPYME_DIR_MEDIOS`) | Hoy las imágenes se guardan en disco. **En un sistema de archivos efímero se pierden al reiniciar o redesplegar** |
| Variables secretas en el panel del proveedor | `CREDITPYME_JWT_SECRETO`, `DATABASE_URL`, `CREDITPYME_ENTORNO=produccion`, `CREDITPYME_CORS_ORIGENES` con el origen HTTPS. Nunca en Git |
| HTTPS | RNF-02 |

## Comparación

| Criterio | A. Render (web) + Neon (PostgreSQL) | B. Railway (plan Hobby) | C. Azure for Students |
|---|---|---|---|
| Costo mensual | $0 en planes gratuitos; Render Starter ≈ $7/mes si se evita la suspensión | $5/mes de suscripción, que incluye $5 de consumo. Prueba con crédito único | $0 con $100 de crédito válido 12 meses (estudiante a tiempo completo, sin tarjeta) |
| HTTPS | Automático (`*.onrender.com`) | Automático (`*.up.railway.app`) | Automático (`*.azurewebsites.net`) |
| PostgreSQL persistente | Neon Free: 1 GB por proyecto y 100 CU-hora/mes, sin vencimiento; se suspende tras 5 min sin uso. **No usar el PostgreSQL gratuito de Render: vence a los 30 días** | Sí, en el mismo proyecto; facturado por uso | Flexible Server B1MS: 750 h, 32 GB y 32 GB de respaldo, gratis 12 meses |
| Imágenes del catálogo | **Disco efímero en el plan gratuito**: requiere disco persistente de pago o almacenamiento externo | Volúmenes persistentes | App Service conserva `/home` |
| Respaldos | Neon: historial limitado en el plan gratuito. Conviene mantener `respaldo.ps1` contra la URL remota | Revisar la política de respaldos del plan. Mantener pg_dump propio | Respaldos automáticos de Flexible Server incluidos |
| Disponibilidad | Render Free se suspende tras 15 min sin tráfico y tarda ≈ 1 min en despertar; la tarea de cortes no corre mientras duerme (se recupera al iniciar) | Sin suspensión en Hobby | Según el plan de App Service: el F1 gratuito limita la CPU a 60 min/día; B1 se paga con el crédito |
| Facilidad de despliegue | Alta: conectar el repositorio y definir comandos | Alta: proyecto con servicio y base en un panel | Media: más configuración (grupo de recursos, App Service, PostgreSQL, red y firewall) |
| Limitaciones | Arranque en frío, imágenes efímeras, dos proveedores | Costo mensual; condiciones del plan gratuito poco claras entre fuentes | Requiere elegibilidad y verificación como estudiante. Al terminar el crédito o los 12 meses se desactiva salvo que se pase a pago por uso. Límites del App Service gratuito |

## Recomendación

1. **Si el equipo es elegible para Azure for Students: alternativa C.**
   - Costo cero durante el curso.
   - PostgreSQL gestionado con respaldos automáticos y disco persistente para las imágenes.
   - Es la opción más sólida para justificar RNF-02 y RNF-07 en la exposición.
   - Usar App Service B1 con cargo al crédito, porque F1 limita la CPU, y confirmar su costo en la calculadora de Azure.
2. **Si no hay elegibilidad o se prioriza la rapidez: alternativa B (Railway Hobby, ≈ $5/mes).**
   - Despliegue más simple, sin suspensión y con volumen para las imágenes.
3. **La alternativa A solo sirve para una demostración puntual de costo cero**, aceptando el arranque en frío y que las imágenes del catálogo no persisten.

## Pasos de despliegue (cuando se autorice)

1. Crear la cuenta y los recursos con las credenciales del equipo. Lo hace el equipo, no el asistente.
2. Definir las variables de entorno en el panel.
3. Ejecutar `alembic upgrade head` contra la base remota.
4. Crear el administrador de plataforma con `python -m app.cli crear-admin-plataforma --email …`, que pide la contraseña de forma interactiva.
5. Iniciar con un solo worker y comprobar `/salud`, `/app/` y un recorrido corto.
6. Programar el respaldo contra la base remota.
7. Registrar la URL en el PPT.

## Fuentes

- Render: [límite de 30 días del PostgreSQL gratuito](https://bex.co/blog/2026/09/23/render-free-postgres-30-day-expiry), [plan gratuito](https://hostafrica.co.za/blog/web-development/render-free-tier-hcode/)
- Neon: [límites del plan gratuito](https://neon.com/faqs/free-plan-limits-and-quotas), [precios](https://neon.com/pricing)
- Railway: [planes](https://docs.railway.com/pricing/plans), [precios](https://docs.railway.com/pricing)
- Azure: [Azure for Students](https://azure.microsoft.com/en-us/free/students/)
