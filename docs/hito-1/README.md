# Hito 1 — Análisis y diseño del ciclo de vida financiero

El Hito 1 (semana 7) corresponde al análisis y diseño de CreditPyme. El informe completo en Word/PDF, el video y la presentación se entregan por el Aula Virtual del curso; no se publican aquí porque contienen datos personales de los integrantes.

## Qué se diseñó

| Entregable del informe | Dónde verlo en este repositorio |
|---|---|
| Problema, perfiles y requisitos (Product Backlog) | [`docs/requisitos/`](../requisitos/) |
| Arquitectura del sistema | [`docs/arquitectura/`](../arquitectura/) |
| Diseño de la interfaz (16 pantallas) y ayuda en cada campo | [`prototipo-v3/`](../../prototipo-v3/) y su [versión publicada](https://briicarhuaz.github.io/Creditpyme/) |
| Modelo entidad-relación, diccionario y DDL | [`database/design/`](../../database/design/) |
| Marco conceptual, algoritmos y datos de prueba | Informe del Hito 1 (resumen de los criterios en [`docs/requisitos/`](../requisitos/)) |

## Estado al cierre del Hito 1

- **Diseñado:** reglas financieras (TEA/TN, método francés, gracia, mora, prelación, cortes), modelo de datos de 12 tablas y arquitectura por capas.
- **Simulado:** el prototipo navegable muestra los tres perfiles con datos ficticios y cifras tomadas de los casos de prueba verificados; no calcula ni guarda información.
- **Implementado:** solo la capa de presentación (HTML, CSS y JavaScript) con la ayuda contextual en los 51 campos de los formularios.
