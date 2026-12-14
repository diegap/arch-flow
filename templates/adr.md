---
id: "{{ID}}"
title: "{{TITLE}}"
status: proposed
date: {{DATE}}
deciders: []
systems: []
supersedes: []
superseded_by: []
---

# ADR-{{ID}}: {{TITLE}}

<!--
Guía:
- Reemplazar {{ID}}, {{TITLE}}, {{DATE}} y los TODO.
- status arranca en "proposed". Sólo cambia a "accepted" cuando se registra el gate humano decision_accepted
  (scripts/arch.py gate {{ID}} decision_accepted --by "Nombre"). No editarlo a mano.
- systems: IDs de sistemas con diagramas C4 en models/<system>/c4.json (vacío si no aplica).
- deciders: personas que deciden (no el modelo de IA).
-->

## Contexto y problema

TODO: Fuerzas en juego, restricciones y por qué hay que decidir ahora.

## Conductores de decisión y trazabilidad

| Requisito / conductor | Evidencia | Cómo lo aborda la opción elegida |
|---|---|---|
| TODO | TODO | TODO |

## Opciones consideradas

TODO: Una entrada por opción con enlace a su hoja en 02-options/ y por qué se descartó (steelman primero).

- **A — Status quo** (`02-options/a-status-quo.md`): TODO
- **B — TODO** (`02-options/b-....md`): TODO
- **C — TODO** (`02-options/c-....md`): TODO

## Decisión

TODO: La opción elegida, en una frase clara y en presente.

## Consecuencias

### Positivas

TODO

### Negativas / costos aceptados

TODO

## Riesgos y mitigaciones

TODO

## Disenso registrado

TODO: Resumen del desacuerdo del challenger y por qué se decidió igual (o qué cambió).

## Disparadores de revisión

TODO: Qué evento, métrica o fecha obliga a revisar esta decisión.

## Referencias y evidencia

TODO: Enlaces a 00-brief.md, 01-evidence.md, 03-tradeoff.json, 04-challenge/, modelos y diagramas.

## Uso de IA (provenance)

TODO: Qué fases usaron IA (exploración de opciones, challenge, redacción), qué verificó una persona y qué modelo/herramienta se usó.
