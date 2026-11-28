# Arquitectura de CreditPyme

La preparación actual del Hito 2 y el mapeo de pantallas a endpoints están en el [plan de integración del frontend](plan-integracion-frontend.md). Las secciones siguientes conservan el diseño de referencia del Hito 1; la API y PostgreSQL 0005 ya están implementados y validados.

![Arquitectura por capas](diag-arquitectura.png)

El **Hito 1** implementa solo la capa de presentación: páginas HTML independientes con CSS y JavaScript, una por pantalla, que usan datos simulados en el navegador ([`prototipo-v3/`](../../prototipo-v3/)). La API, la base de datos y las tareas programadas se construirán en el **Hito 2**.

| Componente | Responsabilidad | Tecnología prevista | Carpeta |
|---|---|---|---|
| Frontend web | Pantallas por perfil, validaciones y ayuda por campo. | HTML, CSS y JavaScript: prototipo multipágina en el Hito 1; conectado a la API en el Hito 2. | `prototipo-v3/` → `frontend/` |
| API / servicio de negocio | Reglas del crédito, cálculo financiero, pagos, listados y control de acceso por perfil. | Servicio REST con autenticación por token (se define en el Hito 2). | `backend/` |
| Base de datos | Persistencia de las 12 tablas y de la auditoría. | PostgreSQL 15 o superior. | `database/` |
| Tareas programadas | Corte del ciclo y marcado de obligaciones vencidas. | Planificador del servidor. | `backend/` |
| Hosting | Publicación con HTTPS. | Proveedor en la nube (se define en el Hito 2). | — |

## Flujo de los algoritmos financieros

![Flujo de los algoritmos](diag-flujo-algoritmos.png)

## Modelo de datos

El modelo entidad-relación y el script DDL están en [`database/design/`](../../database/design/).
