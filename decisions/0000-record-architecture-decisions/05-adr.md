---
id: "0000"
title: "Registrar decisiones de arquitectura con dossiers, evidencia y gates humanos"
status: accepted
date: 2026-12-14
deciders: [Equipo de Arquitectura]
systems: []
supersedes: []
superseded_by: []
---

# ADR-0000: Registrar decisiones de arquitectura con dossiers, evidencia y gates humanos

## Contexto y problema

La escuadra de arquitectura (platform enabler) necesita resolver problemas complejos, analizar y desafiar tradeoffs, y producir artefactos defendibles: brief, ADR, RFC y diagramas C4 en Mermaid. Sin un registro estructurado, las decisiones se reconstruyen después de memoria (racionalización retroactiva) y no se puede mostrar el camino que llevó a decidir.

## Conductores de decisión y trazabilidad

| Requisito / conductor | Evidencia | Cómo lo aborda la opción elegida |
|---|---|---|
| Mostrar los pasos que llevaron a una decisión | Este repositorio | Dossier por decisión con `trail.jsonl` append-only, evidencia E#/A#, matriz y rondas de challenge |
| Desafiar los tradeoffs de forma independiente | `AGENTS.md` | Subagentes read-only en contexto fresco (`option-explorer`, `challenger`) y gates humanos |
| Producir diagramas C4 confiables y editables | `scripts/render_c4.py` | Modelo JSON como fuente de verdad; Mermaid (`.md` con bloque embebido + `.mmd`) generado de forma determinística y visualizable inline en GitHub/IDE |
| Mantener `main` limpio | `README.md` | Una rama por dossier (`arch/NNNN-slug`), PR en borrador y merge al aceptar |

## Opciones consideradas

- **A — Status quo (documentos ad hoc por chat/correo):** rápido de arrancar, pero sin trazabilidad ni revisión reproducible. Descartada.
- **B — Dossier versionado con flujo de gates y scripts determinísticos:** elegida. Costo: disciplina de registrar evidencia y gates; se mitiga con comandos y validación automática.
- **C — Herramienta dedicada de ADR/gestión de decisiones:** resuelve el formato pero no el desafío independiente ni la trazabilidad hacia requisitos y diagramas. Descartada por ahora; podría integrarse más adelante.

## Decisión

Toda decisión de arquitectura relevante se registra como un dossier en `decisions/NNNN-slug/` y avanza por las fases intake → frame → diverge → challenge → decide → express, con gates humanos registrados por `scripts/arch.py gate` y validación de integridad por `scripts/arch.py validate`.

## Consecuencias

### Positivas

- El camino hacia la decisión queda registrado en el momento, no reconstruido al final.
- Los diagramas C4 se regeneran desde un modelo, sin coordenadas escritas por el modelo de IA.
- Cualquier persona (o agente) puede retomar el estado con `python3 scripts/arch.py next`.

### Negativas / costos aceptados

- Requiere disciplina: evidencia con fuente, supuestos con dueño y estado, y registrar los gates.
- Los scripts son locales y sin dependencias (Python 3.9+ stdlib); no hay integración con herramientas externas.

## Riesgos y mitigaciones

- **Burocracia excesiva:** mantener los artefactos breves; el `challenger` ataca la sustancia, no el formato.
- **Validación performativa:** el `challenger` corre en contexto fresco y sin permiso de edición; los gates exigen confirmación humana explícita.

## Disenso registrado

No aplica (decisión de arranque del flujo).

## Disparadores de revisión

- Cambios en las herramientas de OpenCode que aflojan el soporte de subagentes read-only o skills.
- Si el flujo deja de usarse en dos decisiones consecutivas.

## Referencias y evidencia

- `AGENTS.md`, `README.md`, `docs/skill-sources.md`
- `scripts/arch.py`, `scripts/render_c4.py`
- `templates/`

## Uso de IA (provenance)

El scaffold inicial fue redactado con asistencia de IA y revisado por el equipo. Las decisiones de arquitectura reales las toman las personas; la IA explora opciones, desafía razonamientos y redacta borradores.
