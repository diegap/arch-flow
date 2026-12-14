---
description: Ejecuta la ronda de challenge independiente y completa la matriz de tradeoffs con sensibilidad
---

Cargá la skill `architecture-decision` y seguí sus reglas. Dossier objetivo: `$ARGUMENTS` (si está vacío, resolvelo con `python3 scripts/arch.py next`).

1. Ejecutá `python3 scripts/arch.py next <id>`. Continuá sólo si la fase es `challenge` y el estado es `in_progress`. Si el estado es `waiting_human`, no avances: mostrá el gate pendiente. Si faltan gates previos (`brief_confirmed`, `frame_confirmed`) o artefactos, informá qué falta y detenete.
2. Verificá que existan `00-brief.md` confirmado, `01-evidence.md`, al menos 3 hojas en `02-options/` (incluida `a-status-quo.md`) y `03-tradeoff.json` con criterios y pesos confirmados. Leé todo antes de lanzar el challenge.
3. Lanzá **un subagente `challenger`** (contexto fresco, read-only) pasándole el contenido de `00-brief.md`, `01-evidence.md`, las hojas de opción, la matriz actual y `templates/challenge-round.md`. **No le indiques tu opción preferida ni tu razonamiento previo.** Pedile el informe completo con: supuestos atacados, premortem, evidencia faltante/débil, contraargumentos por opción (incluida la líder), ataques a los puntajes, preguntas difíciles del Head of Architecture y qué cambió tras la ronda. Si el subagente viene con sesgo o demasiado genérico, pedile una segunda pasada más específica.
4. Guardá el informe del challenger en `04-challenge/round-1.md` (en español). No suavices sus conclusiones; podés agregar al final una sección «Respuesta del autor» con tus respuestas punto por punto.
5. Completá o corregí `03-tradeoff.json` en español:
   - `criteria`: al menos 2, con `id`, `name`, `description`, `weight` (> 0; la suma debe ser 1.0).
   - `options`: una entrada por hoja (`id`, `name`, `file`, `is_status_quo` coherente); incluí el status quo.
   - `scores`: para cada opción y cada criterio: `score` 1-5 (5 = mejor), `rationale` breve y concreto, `evidence` con al menos un `E#`/`A#` existente en `01-evidence.md`. Si un puntaje no se sostiene tras el challenge, corregilo (y registrá el cambio en el trail).
   - `sensitivity`: al menos una entrada `{ "change": "...", "result": "..." }`; por ejemplo variar el peso de un criterio ±20% o asumir que un supuesto crítico es falso, e indicar si cambia la opción ganadora.
   - Si el challenge revela supuestos nuevos, agregalos a `01-evidence.md` como `A#` con dueño, estado (`abierto`) y validación. No inventes evidencia: si falta un dato, queda como supuesto abierto o pregunta.
6. Si quedan desacuerdos sin resolver, creá `04-challenge/dissent.md` con: punto, postura del challenger, respuesta del autor, estado (resuelto / aceptado como riesgo / abierto). Si no quedan, no lo crees.
7. Registrá en el trail: `python3 scripts/arch.py log <id> --phase challenge --actor ai --summary "..." --artifacts 03-tradeoff.json,04-challenge/round-1.md` (y los archivos que correspondan). Corré `python3 scripts/arch.py validate <id>` y `python3 scripts/arch.py next <id>`.
8. El resultado debe quedar en `waiting_human` con gate `challenge_reviewed`. Presentá en español: opción que lidera la matriz, puntajes ponderados, qué mostró la sensibilidad, los 3-5 puntos más fuertes del challenger y los desacuerdos. **No registres el gate.**
