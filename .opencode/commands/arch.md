---
description: Inicia o continúa un dossier de arquitectura según arch.py next (con gates humanos)
---

Cargá la skill `architecture-decision` y seguí sus reglas. Argumentos recibidos: `$ARGUMENTS`

1. Ejecutá `python3 scripts/arch.py validate` (scaffold sano) y después `python3 scripts/arch.py next` para ver el estado real.
2. Interpretá los argumentos:
   - **Vacíos**, o `continue` (con o sin id): ejecutá `python3 scripts/arch.py next <id>` (sin id si no se indicó) y seguí exactamente la fase, acción e `issues` que devuelva. No infieras la fase de memoria.
   - **Slug nuevo** (kebab-case que no corresponde a ningún dossier existente): ejecutá `python3 scripts/arch.py new <slug>` (con `--title "..."` si lo pasaron), creá la rama `arch/NNNN-<slug>` si no existe (`git switch -c ...`; no hagas commit, push ni PR sin pedido explícito) y arrancá la fase `intake`: ubicá la fuente en `intake/` o pedí la ruta; leé el documento completo (si es PDF, texto y páginas como imagen para los diagramas); calculá el SHA-256 (`shasum -a 256 <archivo>`) y registralo en el brief; archivá/verificá que el original esté en `intake/`; lanzá el subagente `intake-analyst` (read-only, sin red) con el texto completo y la transcripción/páginas del diagrama para obtener hechos, ambigüedades y omisiones con defaults costo/beneficio, cifras derivadas y top 5 preguntas; validá la salida contra la fuente y consultá documentación oficial para precios/capacidades (`no verificado` si no se confirma); completá `00-brief.md` (incluyendo las secciones de análisis de intake) y `01-evidence.md` en español, con requisitos literales e IDs preservados, lectura del diagrama separando transcripción de interpretación y preguntas abiertas. Reemplazá todos los `TODO`.
   - **Id o slug existente**: ejecutá `python3 scripts/arch.py next <id>` y continuá ese dossier.
   - Cualquier otra cosa: explicá el uso y detenete.
3. Ejecutá **sólo** la fase que indique `next`:
   - `intake` (preparar/revisar brief): según el punto anterior. Si falta la fuente o hay ambigüedades bloqueantes, preguntá antes de inventar.
   - `frame`: proponé en `03-tradeoff.json` al menos 2 criterios con descripción y pesos que sumen 1.0, derivados de los requisitos/atributos de calidad del brief; explicá la propuesta en español. No inventes puntajes todavía si no hay opciones.
   - `diverge`: lanzá subagentes `option-explorer` en paralelo (contexto fresco, read-only), cada uno con una lente/opción distinta y sin ver las de los otros (incluí siempre una lente status quo). Pasales el brief, la evidencia y la lente; pediles la hoja markdown de la opción y supuestos/evidencia nuevos propuestos. Escribí vos las hojas en `02-options/` (`a-status-quo.md`, `b-<enfoque>.md`, `c-<enfoque>.md`, ...) usando `templates/option-sheet.md`; agregá a `01-evidence.md` los supuestos nuevos como `A#` con dueño y estado (`abierto`); no suavices el steelman. Al terminar, informá y detenete para revisión humana (diverge no tiene gate: la persona revisa antes del challenge).
   - `challenge`: seguí el procedimiento del comando `/challenge <id>`.
   - `decide`: seguí el procedimiento de `/adr <id>`.
   - `express`: seguí `/rfc <id>` y/o `/c4 ...` según corresponda; recordá que el gate `artifacts_done` es humano.
   - `done`: informá que el dossier está completo y sugerí `/rehearse <id>` si aplica.
4. Después de escribir o modificar artefactos: registrá un evento en el trail con `python3 scripts/arch.py log <id> --phase <fase> --actor <ai|subagent:nombre|human> --summary "..." --artifacts <rutas separadas por coma>`, corré `python3 scripts/arch.py validate <id>` y volvé a correr `python3 scripts/arch.py next <id>`.
5. Si `next` queda en `waiting_human`: resumí en español qué debe revisar la persona, mostrá las preguntas/decisiones abiertas y el comando exacto del gate. **No registres el gate ni avances.** Sólo si la persona pide explícitamente registrar el gate, ejecutá `python3 scripts/arch.py gate <id> <gate> --by "<nombre que ella indique>"` (con `--note` si lo pide). Un «continuá» en un gate no es autorización para decidir.
6. Si la persona responde preguntas o pide cambios en un gate: actualizá los artefactos correspondientes, registrá el cambio en el trail y volvé a mostrar el estado; no registres el gate hasta que lo pida.
