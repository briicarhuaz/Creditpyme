# Backend (Hito 2)

> **Estado:** fase 1 (**motor financiero**) y fase 2A (**persistencia**: PostgreSQL 16 en Docker, modelos SQLAlchemy 2 en `app/db/` y migraciones Alembic en [`../database/migrations/`](../database/migrations/)) implementadas con pruebas automatizadas. La API REST (FastAPI) y la autenticación se implementarán en las fases siguientes. El diseño de la base de datos está explicado en [`../database/README.md`](../database/README.md).

Responsabilidades previstas del backend (ver [`../docs/arquitectura/`](../docs/arquitectura/)):

- Autenticación con usuario y contraseña, y autorización por perfil.
- Gestión de negocios, usuarios, clientes, condiciones de crédito y catálogo.
- Cálculo financiero: conversión TEA/TN, cuota francesa con gracia capitalizada, pago en una sola fecha, interés moratorio y prelación de pagos. **(fase 1, implementado)**
- Registro de ventas y pagos, cuenta corriente y listado de pago del ciclo.
- Tarea programada de corte del ciclo y marcado de obligaciones vencidas.
- Registro de todas las operaciones en la tabla `auditoria`.

Tecnología aprobada: Python 3.11+ con FastAPI, PostgreSQL (Docker en local), SQLAlchemy y Alembic.

## Motor financiero (`app/finanzas/`)

Funciones puras sobre `Decimal`, sin base de datos ni API. Cada módulo corresponde a una fórmula (6.3) y a un algoritmo (7.x) del informe del Hito 1:

| Módulo | Regla del Hito 1 | Contenido |
|---|---|---|
| `periodos.py` | 7.1 | `DiasPeriodo`: año de 360 días y meses de 30 |
| `tasas.py` | 6.3.3–6.3.6, 7.2 | Nominal → efectiva, efectiva → efectiva, tasa para *d* días |
| `fechas.py` | 6.3.7, 7.8 | Convención 30/360, días inexistentes en el mes, ciclo de corte y fecha de pago |
| `gracia.py` | 6.3.7, 7.4 | Gracia total con capitalización única |
| `frances.py` | 6.3.8–6.3.11, 7.5, 7.6 | Cuota francesa vencida ordinaria y cronograma con ajuste único de la última cuota |
| `pago_unico.py` | 6.3.12, 7.7 | Pago en una sola fecha |
| `mora.py` | 6.3.13, 7.9 | Interés moratorio con tasa efectiva o nominal |
| `pagos.py` | 6.3.14, 7.10 | Total exigible, rechazo de pagos parciales, excedente e imputación mora → compensatorio → capital |
| `validaciones.py` | 6.3.2, 7.3, DDL | Límite de crédito, plazo máximo, condición de crédito |
| `operaciones.py` | 6.3.1, 7.11 | Venta al crédito completa (sin persistencia) |
| `redondeo.py` | 4.18, 6.3.15 | Importes a 2 decimales (medio hacia arriba); tasas a precisión completa; rechazo de `float` |

Criterios de precisión: los importes se redondean a dos decimales en los mismos puntos que el pseudocódigo (`Redondear2`); las tasas se mantienen con 34 dígitos significativos (cumple el mínimo de siete decimales) y solo se redondean para mostrarlas.

## Ejecutar las pruebas

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # Windows
# .venv/bin/python -m pip install -r requirements-dev.txt     # Linux / macOS
.venv/Scripts/python -m pytest
```

Las pruebas de integración (`tests/integracion/`, marcador `integracion`) necesitan PostgreSQL (`docker compose up -d` y el archivo `.env`, ver [`../database/README.md`](../database/README.md)); si la base no responde se omiten. Usan la base `creditpyme_pruebas`, que vacían al empezar, y nunca la de desarrollo. Para ejecutar solo el motor: `pytest -m "not integracion"`. Para exigir la integración (fallar si no hay base de datos): `CREDITPYME_INTEGRACION_OBLIGATORIA=1`.

Las pruebas del motor (`tests/`) usan como valores esperados los casos verificados del Hito 1 (`tests/casos_hito1.py`): TEA-01 a TEA-05, TN-01 a TN-04, la tabla 30/360 y los casos límite de fechas FL-1 a FL-6. Comprueban los resultados finales, los pasos intermedios (días, tasas, capital tras la gracia) y cada fila de los cronogramas.
