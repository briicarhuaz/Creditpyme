# Requisitos de CreditPyme

## Perfiles de usuario

| Perfil | Qué hace |
|---|---|
| **Administrador de plataforma** | Afilia y da de baja establecimientos, gestiona usuarios y restablece accesos. |
| **Administrador del negocio** | Registra clientes, define sus condiciones de crédito, mantiene el catálogo, registra ventas al crédito y pagos, consulta cronogramas, cuentas corrientes y el listado de pago del ciclo. |
| **Cliente** | Consulta su deuda, sus cuotas, sus pagos y su estado de cuenta. No accede al catálogo ni a la operación del negocio. |

El perfil lo determina la cuenta con la que se inicia sesión (usuario y contraseña).

## Reglas financieras principales

- Tasa efectiva anual (TEA) o tasa nominal (TN) con su capitalización; las tasas se guardan con 7 decimales.
- Venta en cuotas con **método francés** y período de gracia capitalizado; la última cuota absorbe la diferencia de redondeo.
- Venta con pago en una sola fecha, cobrada en el ciclo asignado.
- La venta se rechaza (y se registra) si supera el crédito disponible del cliente.
- Interés moratorio por días de atraso, cobrado por separado.
- Pago total con prelación: primero mora, luego interés y después capital; un pago menor que el exigible se rechaza.
- En la fecha y hora de corte se genera el listado de pago del ciclo. Si el día configurado no existe en el mes (29, 30 o 31), se usa el último día del mes.
- Toda operación queda registrada en la tabla de auditoría.

## Product Backlog

| ID | Épica | Historia de usuario | Prioridad | Puntos | Sprint |
|---|---|---|---|---|---|
| HU-01 | E1 Seguridad y perfiles | Como usuario quiero iniciar sesión con mi correo y contraseña para acceder solo a las funciones de mi perfil. | Must | 3 | S3 |
| HU-02 | E2 Gestión de negocios | Como administrador de plataforma quiero afiliar un establecimiento con su administrador para que pueda operar en CreditPyme. | Must | 3 | S3 |
| HU-03 | E2 Gestión de negocios | Como administrador de plataforma quiero dar de baja un establecimiento para bloquear su acceso sin perder su información. | Must | 2 | S3 |
| HU-04 | E1 Seguridad y perfiles | Como administrador de plataforma quiero gestionar usuarios y restablecer credenciales para controlar los accesos. | Should | 2 | S3 |
| HU-05 | E3 Catálogo | Como administrador del negocio quiero registrar productos y servicios con imagen, precios y modalidad para venderlos al crédito. | Must | 3 | S3 |
| HU-06 | E4 Clientes y condiciones | Como administrador del negocio quiero registrar clientes para otorgarles crédito. | Must | 2 | S3 |
| HU-07 | E4 Clientes y condiciones | Como administrador del negocio quiero definir las condiciones de crédito de cada cliente (límite, tasas, corte y pago) para aplicarlas a sus compras. | Must | 5 | S3 |
| HU-08 | E5 Ventas y cronograma | Como administrador del negocio quiero registrar una venta en cuotas para que el sistema calcule la cuota francesa con la gracia capitalizada. | Must | 8 | S4 |
| HU-09 | E5 Ventas y cronograma | Como administrador del negocio quiero registrar una venta con pago en una sola fecha para cobrarla en el ciclo asignado. | Must | 5 | S4 |
| HU-10 | E5 Ventas y cronograma | Como administrador del negocio quiero que se rechace una venta que exceda el crédito disponible para no sobreendeudar al cliente. | Must | 2 | S4 |
| HU-11 | E5 Ventas y cronograma | Como administrador del negocio quiero consultar el cronograma de cada operación para informar las cuotas al cliente. | Must | 3 | S4 |
| HU-12 | E6 Pagos, mora y prelación | Como administrador del negocio quiero registrar el pago total de una obligación aplicando la prelación. | Must | 5 | S5 |
| HU-13 | E6 Pagos, mora y prelación | Como administrador del negocio quiero que se calcule el interés moratorio por los días de atraso para cobrarlo por separado. | Must | 3 | S5 |
| HU-14 | E7 Estado de cuenta | Como administrador del negocio quiero ver la cuenta corriente del cliente para conocer su saldo. | Should | 3 | S5 |
| HU-15 | E7 Estado de cuenta | Como administrador del negocio quiero que en la fecha y hora de corte se genere el listado de pago para cobrar el ciclo. | Must | 5 | S5 |
| HU-16 | E7 Estado de cuenta | Como cliente quiero consultar mi deuda, mis cuotas, mis pagos y mi estado de cuenta para planificar mis pagos. | Must | 3 | S5 |
| HU-17 | E8 Ayuda y auditoría | Como usuario quiero una ayuda en cada campo para entender tasas, fechas y montos. | Should | 2 | S2 |

## Criterios de aceptación con valores verificados

Estos valores provienen de los casos de prueba del informe del Hito 1 y servirán como pruebas automáticas del Hito 2.

| Historia | Dato de entrada | Resultado esperado |
|---|---|---|
| HU-08 | TEA 28.5 %, compra de S/ 2,840.00 el 05/09/2026, 6 cuotas | Cuota de S/ 519.67 |
| HU-09 | TEA 24 %, S/ 1,500.00 a 23 días | Monto al vencimiento S/ 1,520.76 |
| HU-10 | Disponible S/ 2,500.00, venta de S/ 3,200.00 | Venta rechazada y registrada |
| HU-11 | Cualquier cronograma | Saldo inicial − amortización = saldo final; saldo final 0 |
| HU-13 | S/ 1,520.76 vencido, 10 días de atraso, 1.5 % efectiva mensual | Mora de S/ 7.57 |

## Diagramas

- Casos de uso: [diag-casos-uso.png](diag-casos-uso.png)
- Proceso de venta al crédito (BPMN): [diag-bpmn.png](diag-bpmn.png)
- Análisis del problema (Ishikawa): [diag-ishikawa.png](diag-ishikawa.png)
