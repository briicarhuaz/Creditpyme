# Decisiones pendientes y puntos ambiguos

Cada punto distingue la **fuente**, el **estado actual** y las **alternativas**, con una recomendación. Ninguna alternativa se ha aplicado sin autorización del equipo.

## 1. Recuperación de contraseña — **Decidido (28/11/2026): alternativa A**

- **Fuente.** El enunciado exige acceso con login y contraseña, pero no exige recuperación por correo. El informe del Hito 1 (§6.2, pantalla de acceso) la diseñó con «correo de recuperación» y «la recuperación envía un enlace temporal».
- **Estado actual.** El administrador asigna una **clave temporal**: el negocio para sus clientes y la plataforma para las demás cuentas. Al ingresar, el sistema obliga a cambiarla. La operación revoca las sesiones anteriores y queda auditada (`CAMBIO_CLAVE`, `MODIFICACION`).
- **Alternativas.**
  - **A. Mantener la clave temporal administrativa** y corregir el informe final (copia corregida del Hito 1, sección 6.2).
    - Sin dependencias externas.
    - Encaja con el usuario objetivo: clientes de bodega que pueden no tener correo, en un negocio que conoce personalmente al cliente.
  - **B. Implementar el enlace por correo.**
    - Requiere una cuenta SMTP o un servicio de correo transaccional con credenciales.
    - Requiere una tabla de tokens de un solo uso con vencimiento (migración 0006), límites de intentos y respuestas que no revelen si el correo existe, además de sus pruebas.
    - Estimación: 1 día de trabajo más la configuración de credenciales.
- **Recomendación: A.** Cumple el enunciado, ya está probada y evita credenciales externas antes de la entrega. Se documenta como decisión de diseño y B queda como trabajo futuro. Si el profesor la exige, B es viable con las credenciales que proporcione el equipo.

## 2. «Que el usuario se inscriba con un login y password»

- **Fuente.** Enunciado, Hito 2. El punto 1 del enunciado dice que el administrador del sistema da de alta las tiendas «ingresando todas sus credenciales».
- **Estado actual.** No hay autorregistro:
  - La plataforma crea negocios y administradores.
  - El negocio habilita el portal de sus clientes o invita una cuenta existente.
  - Toda cuenta inicia con una clave temporal de cambio obligatorio.
- **Interpretación.** «Inscribirse» se lee como *estar inscrito*, es decir, tener una cuenta con login y contraseña para acceder. El autorregistro de clientes contradiría el control del crédito: es el negocio quien decide a quién otorgarlo, como se diseñó en el Hito 1.
- **Recomendación.** Mantener el diseño y explicarlo en la presentación. Si el profesor espera autorregistro, la alternativa sería un registro de cliente **sin crédito** hasta que un negocio lo vincule (el flujo de invitaciones ya existe).

## 3. Costo o rendimiento efectivo del instrumento (rúbrica ABET) — procedimiento completo en `tcea.md`

- **Fuente.** La rúbrica pide «determinar el costo o rendimiento efectivo del instrumento financiero» e «indicadores de rentabilidad». El Hito 1 no definió un indicador adicional.
- **Análisis.** La Res. SBS 8181-2012 define la TCEA como la tasa que iguala el valor actual de las cuotas con el monto efectivamente recibido, incluyendo comisiones y gastos. CreditPyme **no cobra comisiones, seguros ni gastos**, y la gracia se capitaliza a la misma tasa. Por tanto, la TCEA de cada operación es igual a su TEA, con diferencias solo por redondeo.
- **Verificación numérica.** TIR de los flujos del cliente, base 30/360, hecha fuera del sistema:

  | Caso | TEA pactada | TIR anualizada de los flujos |
  |---|---:|---:|
  | TEA-01 (6 cuotas, 30 días de gracia) | 28.5 % | 28.5008 % |
  | TEA-02 (pago único, 23 días) | 24 % | 24.0036 % |

- **Alternativas.**
  - **A. Documentarlo en el informe y la presentación:** demostración, fórmula y tabla anteriores. Sin cambios en el sistema.
  - **B. Mostrar en el cronograma «TCEA = TEA … % (sin comisiones ni gastos)».** Usa la TEA equivalente que el motor ya calcula.
  - **C. Calcular la TIR de cada operación en el motor.** Es un cálculo nuevo que exige añadir la fórmula al marco conceptual y nuevas pruebas.
- **Recomendación: A.** B es opcional si el equipo quiere verlo en pantalla. C no se recomienda porque no aporta información distinta y agrega riesgo. Conviene confirmar con el profesor si espera otro indicador.

## 4. Respaldo diario (RNF-07) — **Activado en desarrollo (28/11/2026)**

Tarea «CreditPyme - respaldo diario» del Programador de tareas: diaria a las 12:30 (o al estar disponible el equipo), cuenta del usuario sin contraseña almacenada ni privilegios elevados, una sola instancia, límite de 30 min. Registro en `respaldos/respaldo.log` (OK, ERROR u OMITIDO). Primera ejecución verificada (14 tablas iguales). Lo que sigue documenta el diseño.


- **Estado.** Implementado y probado en `database/scripts/respaldo.ps1` y `restaurar.ps1`:
  - pg_dump en formato personalizado con SHA-256.
  - Verificación por restauración, comparando filas en todas las tablas (14 hasta la migración 0005; 15 desde 0006).
  - Retención de 14 días.
  - Restauración solo en bases nuevas.
- **Programación (vigente).** La tarea «CreditPyme - respaldo diario» está instalada en el equipo de desarrollo (comprobado el 28/11/2026: estado *Ready*, última ejecución con resultado 0, próxima a las 12:30). La orden equivalente, para instalarla en otro equipo, es:

  ```powershell
  schtasks /Create /SC DAILY /ST 02:00 /TN "CreditPyme - respaldo diario" /TR "powershell -NoProfile -ExecutionPolicy Bypass -File \"<ruta del repositorio>\database\scripts\respaldo.ps1\""
  ```

  En un despliegue, el equivalente es el respaldo automático del servicio de PostgreSQL gestionado, o el mismo script con `cron`.

## 5. Cortes automáticos — **Activado en desarrollo (28/11/2026)**

`CREDITPYME_CORTES_INTERVALO_SEGUNDOS=900` en el `.env` local (excluido de Git; copia previa del `.env` guardada fuera del repositorio), un solo proceso de uvicorn, ejecución visible en el log al iniciar. La base de desarrollo aún no tiene operaciones, por lo que las ejecuciones informan 0 estados; recuperación y ausencia de duplicados están probadas en `creditpyme_pruebas`.


- **Estado.** Implementado y desactivado por defecto (`CREDITPYME_CORTES_INTERVALO_SEGUNDOS=0`).
- **Validado:**
  - Sin duplicados con ejecuciones simultáneas.
  - Reinicio tardío sin alterar los históricos y con la mora calculada a la fecha de cada corte.
  - Una transacción por negocio, con aislamiento de fallos.
  - Visible en el log `creditpyme.cortes`.
  - Impacto medido: consultas durante una recuperación de seis meses con un máximo de 70 ms; peor espera de un pago del mismo negocio, 585 ms.
- **Recomendación.** En desarrollo y en la demostración, con un solo proceso de uvicorn, añadir `CREDITPYME_CORTES_INTERVALO_SEGUNDOS=900` al `.env` y reiniciar la API. Con varios procesos: activarlo en uno solo, o desactivarlo y programar `python -m app.cli corte`.

## 6. Alojamiento HTTPS (RNF-02 y presentación) — análisis detallado en `alojamiento.md`

- **Estado.** No hay despliegue público. La aplicación ya está preparada:
  - Un solo origen sirve la API y `/app/`.
  - CORS con orígenes explícitos y `entorno=produccion`, que oculta `/docs`.
  - Variables de entorno sin secretos en Git.
- **Alternativas (ninguna contratada).**

  | Opción | HTTPS | PostgreSQL | Observaciones |
  |---|---|---|---|
  | PaaS (Render, Railway, Fly.io u otro) | Automático | Gestionado por el servicio | Despliegue simple desde el repositorio. Revisar límites del plan gratuito: suspensión por inactividad y vencimiento de la base |
  | VPS con Docker y Caddy | Automático (Let's Encrypt) | Contenedor propio | Más control; requiere dominio y administración del servidor |
  | Demostración local | No (`http://127.0.0.1`) | Docker local | Sin costo. No satisface RNF-02 ni el campo «dirección web» del PPT |

- **Recomendación.** Una PaaS con PostgreSQL gestionado y HTTPS automático, configurada por el equipo con sus credenciales antes de la semana 15. Si no se autoriza, presentar la demostración local e indicar en el PPT que la aplicación no está desplegada.

## 7. Rendimiento (RNF-05)

- **Medición.** `test_rendimiento.py` (ver `pruebas.md`). Cumple con margen tras dos correcciones:
  - Crédito de clientes en una sola consulta.
  - Listado de ventas con carga anticipada.
- **Riesgo residual.** El listado de ventas devuelve cronogramas completos y crece con el número de ventas. La paginación queda como trabajo futuro.
