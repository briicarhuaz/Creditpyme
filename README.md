# CreditPyme

**Control de créditos y cuentas corrientes para pequeños establecimientos.** Proyecto del curso *Finanzas e Ingeniería Económica* (SI642, 2026-20).

**Prototipo en línea:** https://briicarhuaz.github.io/Creditpyme/

> **Estado actual (28/11/2026, rama `hito2-auditoria-continuacion`):** aplicación del Hito 2 completa en [`frontend/`](frontend/), con FastAPI y PostgreSQL (esquema **0006**): acceso real por perfil, administración de plataforma, clientes, condiciones, catálogo con imágenes, ventas y cronogramas, pagos con mora, cuenta corriente, cortes y estados de cuenta. Abrir **http://127.0.0.1:8000/app/** con el backend en ejecución. El estado verificable, las correcciones de la auditoría independiente y los pendientes están en [`docs/entrega/estado-actual.md`](docs/entrega/estado-actual.md). GitHub Pages sigue mostrando el **prototipo simulado del Hito 1**, no la aplicación conectada.

Uso y configuración: [`frontend/README.md`](frontend/README.md), [`backend/README.md`](backend/README.md) y [plan de integración](docs/arquitectura/plan-integracion-frontend.md). No hay cuentas de demostración ni contraseñas reales embebidas en el frontend. Las secciones del prototipo que siguen conservan la referencia de lo entregado en el Hito 1.

## El problema

En el Perú, las micro, pequeñas y medianas empresas representan el 99 % de las empresas y el 85 % del empleo (OECD, 2025). Entre ellas hay pequeños establecimientos que venden productos o servicios al crédito y necesitan controlar las compras de sus clientes, los saldos pendientes y las condiciones de financiamiento; con frecuencia este control se lleva de forma manual, como en un cuaderno de fiado.

CreditPyme es una aplicación web genérica, para múltiples negocios, que gestiona las cuentas corrientes generadas por esos créditos:

- Registra por cliente la moneda, la tasa de interés (efectiva o nominal), el límite de crédito, el plazo máximo y las fechas de corte y de pago.
- Permite ventas con pago único o en cuotas mensuales por el **método francés vencido ordinario** (meses de 30 días), con período de gracia total capitalizado cuando corresponde.
- Valida que las compras no excedan el crédito disponible y no admite pagos parciales del importe exigible.
- Calcula los intereses compensatorios y moratorios y genera en cada fecha de corte el listado de pago del cliente.
- El cliente consulta en línea su deuda, sus cuotas y su estado de cuenta.

## Perfiles de usuario

| Perfil | Qué puede hacer |
|---|---|
| **Administrador de plataforma** | Afiliar y dar de baja establecimientos; gestionar usuarios y accesos. |
| **Administrador del negocio** | Clientes, condiciones de crédito, catálogo, ventas al crédito, cronogramas, pagos, cuentas corrientes y listado de pago del ciclo. |
| **Cliente** | Consultar su deuda, sus cuotas, sus pagos y su estado de cuenta. |

## Cómo revisar el prototipo

1. Abrir https://briicarhuaz.github.io/Creditpyme/.
2. En la pantalla de inicio de sesión, usar el bloque **«Acceso de revisión por perfil»** o escribir una de estas cuentas ficticias (contraseña `revision2026`):

| Cuenta | Perfil | Pantalla inicial |
|---|---|---|
| `admin@santarosa.pe` | Administrador del negocio | Panel del negocio |
| `rosa.quispe@correo.pe` | Cliente | Resumen del cliente |
| `soporte@creditpyme.pe` | Administrador de plataforma | Resumen de la plataforma |

3. Cada campo de los formularios tiene un botón **«?»** con su ayuda.
4. La guía de identidad visual (logotipo y colores) está en [`identidad.html`](https://briicarhuaz.github.io/Creditpyme/identidad.html).

### Ejecutarlo localmente

No necesita instalación ni compilación. Basta con abrir `prototipo-v3/index.html` con doble clic, o servirlo desde la raíz del repositorio:

```bash
python -m http.server 8731
# abrir http://localhost:8731/prototipo-v3/
```

## Funcionalidades: diseñadas, simuladas e implementadas

| Funcionalidad | Diseñada (Hito 1) | Simulada en el prototipo | Implementada |
|---|---|---|---|
| Inicio de sesión por perfil | Sí | Compara con 3 cuentas locales; sin servidor ni sesión real | Hito 2 |
| Afiliación y baja de negocios, usuarios | Sí | Formularios con confirmación; no se guarda | Hito 2 |
| Clientes y condiciones de crédito (TEA/TN, límite, corte y pago) | Sí | Formularios con validación y confirmación; no se guarda | Hito 2 |
| Catálogo de productos con imagen | Sí | Alta, edición y baja en memoria; se pierden al recargar | Hito 2 |
| Venta al crédito y rechazo por exceso de crédito | Sí | Compara el monto con el crédito disponible; no se guarda | Hito 2 |
| Cronograma (método francés con gracia) | Sí | Muestra cifras de casos de prueba verificados; no calcula | Hito 2 |
| Pagos con mora y prelación | Sí | Muestra cifras verificadas; no calcula ni guarda | Hito 2 |
| Cuenta corriente y listado de pago del ciclo | Sí | Datos ficticios | Hito 2 |
| Portal del cliente | Sí | Datos ficticios | Hito 2 |
| Ayuda en cada campo | Sí | **Funciona** (51 campos) | Hito 1 |
| Auditoría de operaciones | Sí (tabla `auditoria`) | — | Hito 2 |

Todos los nombres, documentos, RUC y correos del prototipo son ficticios.

## Estructura del repositorio

```text
Creditpyme/
├── README.md
├── docs/
│   ├── hito-1/          resumen de lo entregado en el Hito 1
│   ├── requisitos/      perfiles, reglas financieras, Product Backlog, casos de uso y BPMN
│   └── arquitectura/    arquitectura por capas y flujo de los algoritmos
├── prototipo-v3/        prototipo aprobado (HTML, CSS y JavaScript) — publicado en GitHub Pages
├── frontend/            aplicación web funcional del Hito 2 (tres perfiles, cobranza y estados de cuenta)
├── backend/             API REST y motor financiero del Hito 2
├── database/
│   ├── design/          modelo entidad-relación y script DDL de PostgreSQL
│   └── migrations/      migraciones Alembic del Hito 2 (0001–0006)
├── tests/               pruebas de enlaces y navegación del prototipo
└── .github/workflows/   publicación automática del prototipo en GitHub Pages
```

## Hito 2: qué se implementará

- **Frontend** funcional a partir del prototipo, conservando su diseño.
- **Backend**: API REST con autenticación por usuario y contraseña, cálculo financiero, pagos, cortes y control de acceso por perfil.
- **Base de datos PostgreSQL** con las 12 tablas del modelo y registro de **todas las operaciones** en la tabla de auditoría.
- **Pruebas** del cálculo financiero con los casos verificados del Hito 1.
- **Despliegue** de la aplicación en un servicio de hosting con HTTPS.

Detalle por componente: [`frontend/`](frontend/), [`backend/`](backend/), [`database/`](database/), [`tests/`](tests/).
