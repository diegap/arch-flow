---
description: Redacta el ADR del dossier (MADR en español, estado proposed)
---

Cargá las skills `architecture-decision` y `adr-and-rfc`. Dossier objetivo: `$ARGUMENTS` (si está vacío, resolvelo con `python3 scripts/arch.py next`).

1. Ejecutá `python3 scripts/arch.py next <id>`. Continuá sólo si la fase es `decide` y el estado es `in_progress` (es decir, el gate `challenge_reviewed` ya está registrado). Si el estado es `waiting_human` con gate `decision_accepted`, informá que el ADR ya está redactado y esperando decisión humana. Si falta un gate previo, informá y detenete.
2. Leé `00-brief.md`, `01-evidence.md`, todas las hojas de `02-options/`, `03-tradeoff.json` y `04-challenge/round-1.md` (+ `dissent.md` si existe). Usá `templates/adr.md` como base: copialo a `decisions/<id>-<slug>/05-adr.md` reemplazando `{{ID}}`, `{{TITLE}}` (título propuesto a partir del brief) y `{{DATE}}` (fecha de hoy, `YYYY-MM-DD`).
3. Completá todas las secciones en español. Reglas:
   - `status: proposed` (no lo cambies; el gate humano lo pasa a `accepted`).
   - `deciders`: pedí a la persona los nombres de quienes deciden si no surgen del brief o del trail; no pongas «IA» como decisor. Si no los tenés, preguntá antes de cerrar el ADR.
   - `systems`: IDs de los sistemas C4 que correspondan (carpetas en `models/<system>/` con `c4.json`), o `[]` si no hay diagramas. Si ponés un sistema cuyo modelo/diagrama no existe, `validate` fallará hasta generarlo en express.
   - Conductores de decisión y trazabilidad: tabla requisito/conductor → evidencia (`E#`/`A#`) → cómo lo aborda la opción elegida. Usá los IDs de requisito literales del brief.
   - Opciones consideradas: todas las hojas con enlace y por qué se descartaron (steelman primero, sin caricaturas).
   - Decisión: la opción elegida según el análisis y la revisión humana registrada; si la persona todavía no eligió, redactá el ADR con la opción recomendada por la matriz y aclarale que el gate `decision_accepted` es donde decide.
   - Consecuencias positivas y negativas, riesgos y mitigaciones, disenso registrado, disparadores de revisión, referencias y uso de IA (provenance) completos. Sin `TODO`.
4. Registrá el evento: `python3 scripts/arch.py log <id> --phase decide --actor ai --summary "Borrador de ADR (propuesto)" --artifacts 05-adr.md`. Corré `python3 scripts/arch.py validate <id>` y `python3 scripts/arch.py next <id>`.
5. El estado debe quedar en `waiting_human` con gate `decision_accepted`. Presentá un resumen breve del ADR y preguntá si acepta la decisión. **No registres el gate ni cambies el status a accepted.** Sólo si la persona lo pide explícitamente: `python3 scripts/arch.py gate <id> decision_accepted --by "<nombre>"`.
