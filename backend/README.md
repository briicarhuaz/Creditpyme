# Backend (Hito 2)

> **Estado:** no implementado.

En el Hito 2 esta carpeta contendrá la API REST de CreditPyme, conectada a PostgreSQL. Responsabilidades previstas (ver [`../docs/arquitectura/`](../docs/arquitectura/)):

- Autenticación con usuario y contraseña, y autorización por perfil.
- Gestión de negocios, usuarios, clientes, condiciones de crédito y catálogo.
- Cálculo financiero: conversión TEA/TN, cuota francesa con gracia capitalizada, pago en una sola fecha, interés moratorio y prelación de pagos.
- Registro de ventas y pagos, cuenta corriente y listado de pago del ciclo.
- Tarea programada de corte del ciclo y marcado de obligaciones vencidas.
- Registro de todas las operaciones en la tabla `auditoria`.

El lenguaje, el framework y el proveedor de hosting se definirán al iniciar el Hito 2.
