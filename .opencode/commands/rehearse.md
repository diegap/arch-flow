---
description: Simula la defensa en español (Head of Architecture + ingeniería) y genera 07-defense.md
---

Cargá la skill `architecture-decision`. Dossier objetivo: `$ARGUMENTS` (si está vacío, resolvelo con `python3 scripts/arch.py next`).

1. Ejecutá `python3 scripts/arch.py next <id>` y `python3 scripts/arch.py validate <id>`. La defensa tiene sentido cuando el ADR ya está aceptado (o al menos redactado); si el dossier está en una fase temprana, avisá que la simulación será parcial y preguntá si continuar.
2. Reuní el material: `00-brief.md`, `01-evidence.md`, `02-options/`, `03-tradeoff.json`, `04-challenge/`, `05-adr.md`, `06-rfc.md` si existe, `arch.py trace <id>` y el modelo C4.
3. Lanzá un subagente `challenger` (contexto fresco, read-only) con el rol de **tribunal**: Head of Architecture + parte del equipo de ingeniería, en español profesional neutro (o la variante que pida la persona). Pedile:
   - 10 preguntas difíciles y específicas, ordenadas por dificultad, sobre la decisión, los tradeoffs, la evidencia, las alternativas descartadas, los números de la matriz, la sensibilidad, los riesgos, el costo y lo que no se consideró.
   - Para cada pregunta: qué debe demostrar una buena respuesta y qué señal sería debilidad o hand-waving (anclado en los artefactos).
   - Un guion de 90 segundos «cómo llegamos a esta decisión» a partir de `trail.jsonl`/`trace`, sin inventar pasos.
4. Respondé cada pregunta como si fuera la defensa real, usando sólo evidencia del dossier. Marcá explícitamente las que no podés sostener con evidencia (no las maquilles). Pedile al subagente que evalúe tus respuestas (sólida / parcial / débil) y que señale qué evidencia o análisis falta.
5. Escribí `07-defense.md` en español con: guion de 90 segundos; preguntas y respuestas; evaluación y brechas; mejoras concretas al dossier (sin modificar la decisión ni inventar evidencia); riesgos de la defensa y cómo cubrirlos.
6. Registrá el evento `python3 scripts/arch.py log <id> --phase express --actor ai --summary "Simulación de defensa" --artifacts 07-defense.md` (o fase `decide` si preferís; usá `express`). No cambies gates ni el ADR en este paso.
