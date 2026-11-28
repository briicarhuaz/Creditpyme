# Informe final, anexos y empaquetado

## 1. Estructura del informe final (Word)

El enunciado pide el informe en Word de la primera parte, con las correcciones si el profesor las observó, y su anexo. **No se modifica el original del Hito 1**: se trabaja sobre una copia.

**Estado (28/11/2026):** en la carpeta local del trabajo final (fuera del repositorio) existen:
- `CreditPyme_Informe_Final_Hito2.docx` y su `.pdf`: copia corregida con la §6.2 de acceso (clave temporal administrativa, sin recuperación por correo), la nueva sección 10 «Sistema de información» (10.1–10.8, con tablas y tres figuras) y el índice actualizado.
- `CreditPyme_Anexos_Tecnicos_Hito2.docx`: anexos A–H generados desde `docs/entrega` y las evidencias.

**Pendiente del equipo:**
- Añadir la fila de la sección 10 en la tabla de responsables (§6.0.1) y actualizar la sección 9 (uso de IA en el Hito 2).
- Revisar la redacción final.

| # | Sección | Acción sobre la copia | Insumo |
|---|---|---|---|
| 1 | Introducción | Actualizar: de diseño a sistema implementado | — |
| 2 | Índice | Regenerar | — |
| 3 | Student Outcome | Mantener; vincular con la rúbrica ABET 1 / ICACIT A, E, L | `matriz-cumplimiento.md` |
| 4 | Definiciones y conceptos | Añadir TCEA y su equivalencia con la TEA sin comisiones | `decisiones.md` §3 |
| 5 | Marco legal y teórico | Mantener; citar Res. SBS 8181-2012 junto a la TCEA | — |
| 6 | Análisis y diseño | Corregir §6.2 (acceso: clave temporal administrativa en lugar del enlace por correo), según la decisión 1 | `decisiones.md` §1 |
| 7 | Algoritmo | Mantener; referir los módulos del motor que lo implementan | `backend/app/finanzas/` |
| 8 | Modelo de base de datos | Mantener E-R; añadir migraciones y respaldos | `arquitectura-y-datos.md` §3 y §4 |
| 9 | Uso de inteligencia artificial | Actualizar: herramientas usadas en el desarrollo y cómo se verificó su trabajo (pruebas, revisión, casos del Hito 1) | Historial del proyecto |
| 10 | **Sistema de información** (nuevo, Hito 2) | a) Conectividad, b) Base de datos, c) Código fuente, d) Ayuda y asistencia técnica, e) Validación y pruebas | Ver abajo |
| 11 | Anexos | Ver §2 | — |
| 12 | Bibliografía | Añadir documentación de FastAPI, PostgreSQL y SQLAlchemy (APA) | — |

Contenido de la sección 10, que corresponde al punto 9 del enunciado:

| Apartado | Contenido | Insumo |
|---|---|---|
| a) Conectividad | Arquitectura, protocolo, autenticación, CORS, despliegue | `arquitectura-y-datos.md` §1–2 |
| b) Base de datos | Tablas, integridad, migraciones, respaldos | `arquitectura-y-datos.md` §3–4 |
| c) Código fuente | Capas, tecnologías, organización de carpetas | `arquitectura-y-datos.md` §5 |
| d) Ayuda y asistencia técnica | Ayuda por campo y por pantalla (`frontend/js/ayudas.js`, `guia.js`), mensajes de error y aviso de sesión | Capturas de ayuda |
| e) Validación y pruebas | Casos del Hito 1, recorridos de navegador, RNF-05 y respaldos | `pruebas.md` |

## 2. Anexos

| Anexo | Contenido | Origen |
|---|---|---|
| A | Matriz de cumplimiento | `docs/entrega/matriz-cumplimiento.md` |
| B | Tabla de pruebas financieras y funcionales | `docs/entrega/pruebas.md` |
| C | Capturas de la aplicación (escritorio y móvil) | `tests/evidencias/3a-3b/`, `3c-3d/`, `verificacion/` |
| D | Resultados de rendimiento | `tests/evidencias/rendimiento/rnf05.json` |
| E | Diagrama E-R y DDL | `database/design/` |
| F | Diagramas de arquitectura y algoritmos | `docs/arquitectura/` |
| G | Manual breve de instalación y uso | `README.md`, `backend/README.md`, `frontend/README.md` |
| H | Decisiones de diseño | `docs/entrega/decisiones.md` |

Las carpetas de evidencias están excluidas de Git: deben copiarse al paquete de entrega.

## 3. Paquete de entrega (archivo comprimido para BB)

| Elemento | Origen | Nota |
|---|---|---|
| Presentación PowerPoint | Preparar con `presentacion-y-video.md` | — |
| Informe Word (copia corregida) | Copia del Hito 1 + §1 de este documento | — |
| Anexos (imágenes) | §2 | — |
| Video (≤ 20 min) | Guion en `presentacion-y-video.md` | Si pesa demasiado para BB, subirlo como enlace |
| **Código fuente comprimido** | `git archive` desde el commit final | Ver abajo |

### Código fuente: qué incluir y qué no

**Incluir.** Es lo que versiona Git:
- `backend/` (sin `.venv/`, `medios/`, `logs/`, cachés)
- `frontend/`, `database/`, `docs/`, `tests/` (sin `evidencias/`), `prototipo-v3/`
- `docker-compose.yml`, `.env.example`, `README.md`, `.gitignore`, `.gitattributes`

**Excluir siempre:**
- `.env`, que tiene contraseñas y secreto JWT.
- `respaldos/`, `backend/logs/`, `backend/medios/` y `.venv/`.
- `CLAUDE.md` local y cualquier archivo de configuración personal.

Comando reproducible. Solo toma archivos versionados, así que no puede incluir `.env` por error:

```powershell
git archive --format=zip --prefix=CreditPyme/ -o CreditPyme_codigo_fuente.zip <commit o rama final>
```

Comprobaciones antes de subir:
- Listar el ZIP y verificar que no contenga `.env`, `.dump` ni `logs`.
- Descomprimirlo en una carpeta nueva y seguir `README.md`: `docker compose up -d`, migraciones, uvicorn y `/app/`.

Las evidencias se empaquetan aparte, dentro de los anexos.
