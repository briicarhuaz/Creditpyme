# Dirección visual v3 — fintech premium oscuro

## 1. Análisis breve de la v2 (auditada con Playwright)

Sin errores de consola ni desbordes en 1440/834/390 px. Los problemas son de diseño:
- fondo gris plano;
- tablas pequeñas y centradas;
- logotipo de «C en un cuadrado»;
- inicio de sesión con mucho vacío;
- panel correcto pero sin jerarquía ni personalidad;
- catálogo sin imágenes.

## 2. Dirección

- **Profundidad en lugar de cajas:** fondos verde-carbón con iluminación esmeralda discreta. Las superficies se separan por luz y borde translúcido.
- **Esmeralda con intención:** el verde luminoso solo marca acciones y el dato clave (capital por cobrar, precio para crédito, próximo vencimiento).
- **Tipografía:** Manrope para títulos y cifras grandes, Inter para la interfaz. Números tabulares.
- **Componentes:** campos de 48 px con foco luminoso y estados de error, botones con relieve suave, paneles laterales y modales con desenfoque de fondo, ayudas «?» accesibles con teclado.
- **Movimiento:** solo microinteracciones; se respeta «reducir movimiento».

Guía completa con muestras vivas: `../identidad.html`. Tokens: `../css/tokens.css`.

## 3. Requisitos del enunciado que cubre cada pantalla

| Pantalla | Requisitos representados |
|---|---|
| Inicio de sesión | Acceso de los tres perfiles; permisos por cuenta autenticada; recuperación de contraseña; ayudas en los campos |
| Panel del negocio | Capital por cobrar, cobros próximos, clientes activos, obligaciones vencidas; vencimientos del método francés por mes y por cliente; **fechas de corte y pago de cada cliente** (no se asume una fecha común); mora cobrada como concepto separado; rechazo por límite en la actividad |
| Catálogo | Productos **y servicios**; imagen; descripción; marca; unidad; proveedor; precio al contado y **para crédito**; modalidad (pago único, cuotas, ambas); estado y baja; ayudas por campo. Sin inventario ni impuestos |

## 4. Decisiones abiertas para el usuario

1. Concepto de logotipo (1, 2 o 3).
2. Aprobar la dirección oscura para extenderla a las 13 pantallas restantes.
3. Ilustraciones vectoriales propias para los productos (frente a fotografías con licencia que el usuario aporte).
