# Guion detallado del video (máximo 20 minutos)

## Preparación

1. **Base de demostración.** Se usa una base aparte, `creditpyme_demo`, con datos ficticios. No se usan `creditpyme` (desarrollo) ni `creditpyme_pruebas`.
   - Recrearla el mismo día de la grabación: la mora cambia cada día.
   - Desde `backend/`:

     ```powershell
     $env:CREDITPYME_DEMO_CLAVE = '<contraseña de demostración>'   # la del archivo local de credenciales, fuera de Git
     .\.venv\Scripts\python.exe ..\database\scripts\sembrar_demo.py --recrear
     Remove-Item Env:CREDITPYME_DEMO_CLAVE
     powershell -ExecutionPolicy Bypass -File ..\database\scripts\iniciar_demo.ps1
     ```

   - Abrir `http://127.0.0.1:8001/app/`.
   - Al iniciar, el log muestra `Cortes programados: N nuevos…`: la tarea automática recuperó los cortes vencidos.
2. **Cuentas.** Las tres usan la misma contraseña de demostración:
   - Plataforma: `plataforma@demo.creditpyme.test`
   - Negocio: `bodega@demo.creditpyme.test`
   - Cliente: `maria.quispe@demo.creditpyme.test`
3. **Pantalla.** 1440×900. Ocultar marcadores y notificaciones. Para la parte móvil, usar las herramientas de desarrollo del navegador con 390×844.
4. **Narración.** Cada integrante narra la parte que desarrolló: el enunciado evalúa el dominio individual.

## Datos de la demostración

Generados por la API con fechas pasadas.

| Cliente | Condición | Operaciones | Qué mostrar |
|---|---|---|---|
| María Quispe | TEA 28.5 %, mora TEM 1.5 %, límite 6 500 | 05/09: cocina S/ 2 840 en 6 cuotas (caso TEA-01). 03/11: pago de la cuota 1 con S/ 520, vuelto 0.33. 20/11: 2 balones de gas en pago único | Cronograma idéntico al Hito 1, pago con vuelto, cuenta corriente, portal |
| José Huamán | TNA 24 % cap. mensual, mora TNA 12 % cap. mensual | 10/09: televisor S/ 2 000 en 4 cuotas (caso TN-01). 05/11: cuota 1 pagada | Tasa nominal con capitalización |
| Rosa Torres | TEA 24 %, mora TEM 1.5 % | 12/09: víveres S/ 1 500 en pago único (caso TEA-02); **sin pagar** | Mora acumulada al día de la grabación. El 27/11 eran 52 días, S/ 39.76 de mora y exigible S/ 1 560.52 |
| Pedro Salas | Sin condiciones | — | Intento de venta rechazado: no tiene condición vigente |

## Escenas

| Min. | Escena | Acciones | Narración clave |
|---|---|---|---|
| 0:00–1:30 | Presentación | Diapositivas 1–3 | Problema del cuaderno de fiados y los tres perfiles |
| 1:30–3:00 | Plataforma | Ingresar como plataforma → Negocios → ver «Bodega La Esquina (demo)» y su administrador → Usuarios | Punto 1 del enunciado: alta y baja de tiendas con sus credenciales |
| 3:00–4:00 | Seguridad | Botón «?» de la cabecera; cerrar sesión; ingresar como negocio | Contraseñas con Argon2id, perfiles, auditoría, clave temporal administrativa |
| 4:00–5:30 | Clientes y condiciones | Clientes: crédito utilizado y disponible → Condiciones de José (TNA con capitalización) → ayuda «?» de un campo | Punto 3: tasa nominal o efectiva, moneda, límite, plazo, corte y pago |
| 5:30–6:30 | Catálogo | Productos y servicio, precios, modalidad | Punto 2 |
| 6:30–8:30 | Venta en cuotas | Nueva venta para María → «Calcular y validar» → mostrar el cronograma calculado **sin confirmar**. Luego abrir Ventas y cronogramas → venta #1 | Punto 4: 30 días de gracia capitalizados, capital 2 899.97 y cuota 519.67, igual que el Hito 1 |
| 8:30–9:30 | Rechazos | Venta para Pedro (sin condición) y venta que excede el disponible | Punto 5: no se permiten compras que excedan el límite |
| 9:30–12:30 | Cobranza y mora | Obligaciones de Rosa: 52 días de atraso (o los que correspondan), mora y exigible → «Registrar pago» → intentar un monto menor (rechazo de pago parcial) → **cancelar**. Mostrar el pago de María (Pagadas → «Ver pago»: imputación y vuelto) | Punto 5 y Anexo A: mora por días de atraso y prelación mora → interés → capital |
| 12:30–13:30 | Cuenta corriente | María: cargos, abonos, saldo → Descargar CSV | Trazabilidad de la cuenta |
| 13:30–15:30 | Estados de cuenta | Estados de Rosa y María: detalle con compras ordenadas, intereses por mora como ítem → «Imprimir o guardar PDF» → «Generar cortes vencidos» (no duplica) | Punto 6: el listado se genera en la fecha de corte; tarea automática cada 15 min |
| 15:30–17:00 | Portal del cliente (móvil) | Ingresar como María en 390×844: resumen, obligaciones, estados | El cliente solo ve sus datos |
| 17:00–18:30 | Calidad | Terminal: resumen de `pytest` (725 aprobadas), `respaldos/respaldo.log` y tarea programada | RNF-05 medido, respaldos verificados |
| 18:30–20:00 | Cierre | Diapositivas de arquitectura, herramientas, alojamiento y trabajo futuro | Conclusiones |

**Recomendación:** no registrar el pago de Rosa durante la grabación, para poder repetir la toma. Si se registra, hay que recrear la base de demostración antes de la siguiente toma.

## Capturas de referencia

Están en la carpeta local `Trabajo Final/Demo_video/capturas/`, fuera del repositorio:
- 01 acceso, 02 panel, 03 clientes, 04 condición nominal, 05 catálogo
- 06 cronograma TEA-01, 07 mora de Rosa, 08 obligaciones de María
- 09 cuenta corriente, 10 estado de Rosa, 11–12 portal móvil

Sirven como respaldo si una escena falla durante la grabación.
