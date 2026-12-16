# AGENTS.md — Flujo de decisiones de arquitectura (arch-flow)

Este repositorio es la fuente de verdad del flujo de la escuadra de arquitectura (platform enabler).
Los artefactos se escriben en **español**; los identificadores, claves de frontmatter, nombres de archivo y comandos van en **inglés** (ver «Idioma»).

## Contrato de arranque (leer siempre antes de actuar)

1. **El estado vive en el dossier, no en el chat.** Antes de actuar sobre un dossier ejecutá:
   `python3 scripts/arch.py next <id>` (o `next` a secas si hay un solo dossier activo).
   Seguí la fase, la acción y los `issues` que devuelve. No infieras el estado de memoria ni de la conversación.
2. **Los gates son humanos.** `waiting_human` significa: resumí lo que hay, mostrá las preguntas o decisiones pendientes y **detenete**. Nunca ejecutes `arch.py gate ...` por iniciativa propia; sólo cuando la persona lo pida explícitamente después de revisar. Un «continuá» en un gate no autoriza a decidir: autoriza a mostrar y preguntar.
3. **No inventes evidencia.** Toda afirmación es `E#` (hecho con fuente verificable) o `A#` (supuesto con dueño, estado y validación). Sin fuente = supuesto.
4. **No edites archivos generados** (`diagrams/**/*.md`, `diagrams/**/*.mmd`): se regeneran con `python3 scripts/render_c4.py`.
5. **Git:** una rama por dossier (`arch/NNNN-slug`), un commit por fase, PR en borrador. Nunca hagas `push`, crees repositorios remotos ni abras PRs sin pedido explícito de la persona.
6. Antes de dar una fase por terminada: `python3 scripts/arch.py validate <id>` sin errores.

## Flujo (fases, artefactos, gates)

| Fase | Qué se produce | Quién | Gate humano (`arch.py gate <id> ...`) |
|---|---|---|---|
| `intake` | `00-brief.md` (enunciado, requisitos con IDs literales, criterios, restricciones, atributos de calidad, lectura del diagrama, análisis de intake: hechos/ambigüedades/omisiones con defaults costo/beneficio, cifras derivadas, top 5 preguntas, resumen y preguntas abiertas) + `01-evidence.md` inicial | Agente principal extrae PDF/diagrama y valida; subagente `intake-analyst` (read-only, sin red) analiza; la persona corrige | `brief_confirmed` |
| `frame` | `03-tradeoff.json`: criterios, descripciones y pesos (suman 1.0) en `criteria` | Agente propone; la persona fija pesos y no-objetivos | `frame_confirmed` |
| `diverge` | `02-options/`: al menos 3 hojas de opción, incluida `a-status-quo.md` (`is_status_quo: true`) | Subagentes `option-explorer` en paralelo (contexto fresco, read-only, una lente/opción cada uno); el principal guarda las hojas | — (la persona revisa antes de seguir) |
| `challenge` | `03-tradeoff.json` completo (options, scores 1-5 con rationale + `evidence`, `sensitivity` ≥ 1) y `04-challenge/round-1.md` (+ `dissent.md` si quedan desacuerdos) | Subagente `challenger` en contexto fresco y read-only; el principal responde y corrige la matriz | `challenge_reviewed` |
| `decide` | `05-adr.md` (MADR en español, `status: proposed`); al confirmar el gate el script lo pasa a `accepted` | Agente redacta; la persona decide | `decision_accepted` |
| `express` | `06-rfc.md` (opcional, si afecta a otros equipos) y C4: `models/<system>/c4.json` → `diagrams/<system>/*.md` + `*.mmd` (Mermaid) | Agente edita el modelo y corre el renderer; la persona revisa inline en GitHub/IDE | `artifacts_done` |
| `done` | Opcional: `07-defense.md`, `TRACE.md` | `/rehearse`, `arch.py trace --write` | — |

El estado y la próxima acción los calcula `scripts/arch.py next`; esta tabla es la referencia conceptual. Ante duda, manda `next`.

## Comandos

- `/arch <slug>` inicia un dossier nuevo (si el slug no existe) o continúa uno existente; `/arch continue [id]` avanza según `next`.
- `/challenge <id>` ejecuta la ronda adversarial y completa la matriz.
- `/adr <id>` redacta el ADR en estado `proposed`.
- `/rfc <id>` redacta el RFC opcional.
- `/c4 <system> [indicio de nivel/contenedor]` modela/actualiza C4 y regenera diagramas.
- `/rehearse <id>` simula la defensa en español y genera `07-defense.md`.

Scripts (Python 3.9+, sólo stdlib, sin red):

```
python3 scripts/arch.py new <slug> [--title "..."]
python3 scripts/arch.py next [<id>] [--json]
python3 scripts/arch.py log <id> --phase P --actor A --summary "..." [--artifacts a,b]
python3 scripts/arch.py gate <id> <gate> --by "Nombre" [--note "..."]
python3 scripts/arch.py trace <id> [--write]
python3 scripts/arch.py validate [<id>]
python3 scripts/render_c4.py [--system NAME] [--check]
```

Registrá un evento en `trail.jsonl` (`arch.py log`) cada vez que produzcas o cambies un artefacto de fase: resumen breve, en español, de qué hiciste y por qué cambió (o por qué no). La persona registra los gates; el agente principal puede ejecutar `arch.py gate` **sólo** cuando la persona lo pida explícitamente, con el nombre que ella indique en `--by`.

## Estructura de un dossier

```
decisions/NNNN-slug/
  00-brief.md
  01-evidence.md            # tablas E# (4 columnas) y A# (5 columnas)
  02-options/a-status-quo.md, b-*.md, c-*.md
  03-tradeoff.json
  04-challenge/round-1.md, dissent.md (opcional), round-2.md ...
  05-adr.md                 # estado: proposed -> accepted (+ rejected, superseded, deprecated)
  06-rfc.md (opcional)
  07-defense.md (opcional)
  trail.jsonl               # append-only: eventos + gates
  TRACE.md (generado por trace --write)
```

Los IDs `E#`/`A#` no se reutilizan ni renumeran. Los IDs de requisito se conservan tal como aparecen en el enunciado (no se traducen ni renumeran). `0000-record-architecture-decisions` es el registro semilla que describe el flujo; no se avanza.

## Independencia y subagentes

- `option-explorer`, `challenger` e `intake-analyst` corren como subagentes en **contexto fresco** y con permisos read-only (sin edición, sin shell, sin red, sin subagentes). El agente principal es el único que escribe en el dossier.
- `intake-analyst` recibe del agente principal el texto completo y las páginas/transcripción del diagrama; no evalúa alternativas ni recomienda soluciones. El principal valida contra la fuente y consulta documentación oficial para precios/capacidades (`no verificado` si no se confirma).
- Al `challenger` se le pasan los artefactos (brief, evidencia, opciones, matriz) y **no** la opción preferida del autor ni su razonamiento. Su salida se registra sin suavizarla; los desacuerdos no resueltos van a `04-challenge/dissent.md`.
- Al lanzar `option-explorer` en paralelo, cada instancia recibe una lente distinta (p. ej. status quo, build/buy/adapt, operación y costo, seguridad/cumplimiento, equipo/Conway). No deben ver las opciones de las otras antes de escribir la suya.
- Vos (agente principal) respondés al challenge: si un puntaje no se sostiene, corregilo y registrá el cambio en `trail.jsonl`.

## Idioma

- `artifact_language: es` — brief, hojas de opción, narrativa de la matriz, ADR, RFC, challenge, `07-defense.md` y etiquetas/descripciones de diagramas en español.
- `identifier_language: en` — claves de frontmatter, valores enum (`proposed`, `accepted`, `superseded`; `abierto`, `en_validacion`, `validado`, `refutado`), nombres de archivo, IDs de elemento C4, comandos, nombres de skills/agentes en inglés (kebab-case).
- Los subagentes responden en español salvo indicación contraria.
- En la defensa: español profesional neutro (o la variante regional que pida la persona).

## Evidencia, tradeoffs y challenge

- **Convención de IDs**: `R#` requisito literal del brief, `E#` evidencia verificable, `A#` supuesto con dueño/estado/validación, `C#` criterio de evaluación, letras A–E opciones. En el triage de intake se usan IDs descriptivos con prefijo (`hecho-<slug>`, `ambiguedad-<slug>`, `omision-<slug>`) para no depender de códigos crípticos. `E#`/`A#` no se reutilizan ni renumeran.
- Cada puntaje de la matriz: `score` 1-5 (5 = mejor cumplimiento del criterio), `rationale` breve y `evidence` con al menos un `E#`/`A#` existente. Pesos > 0 y suma 1.0.
- La matriz debe incluir al menos una entrada de `sensitivity` (p. ej. «peso de operación +20%» o «si A3 es falso») y qué opción gana o cambia.
- Cada hoja de opción escribe su *steelman*: el mejor argumento contra sí misma. El status quo es una opción real, no un espantapájaros.
- Prohibido inventar fuentes, citas, métricas o URLs. Si falta un dato: preguntar o registrarlo como supuesto `abierto` con dueño y validación.

## Intake de PDF (asignaciones, enunciados)

- La fuente original se guarda en `intake/` (ignorada por git; se registra nombre y SHA-256 en el brief). Leer el PDF completo (texto y páginas como imagen para diagramas).
- **Rol `intake-analyst` (previo a `frame`, sin evaluar alternativas ni recomendar soluciones)**:
  1. Leer el documento completo y el diagrama; anotar qué dice el diagrama que el texto no dice, y al revés.
  2. Extraer con fuente (sección/página): **HECHOS**, **AMBIGÜEDADES** (más de una lectura) y **OMISIONES** (datos necesarios para decidir que faltan).
  3. Para cada ambigüedad/omisión: impacto (alto/medio/bajo), qué opciones o enfoques cambian, valor por defecto propuesto con rango y justificación costo/beneficio (crítico, pragmático, mínimo mecanismo que cumple el requisito; si favorece a una opción, marcarlo), disparador de revisión y si es pregunta al interlocutor o supuesto declarado (`A#`).
  4. Calcular cifras derivadas (eventos/mes, TPS promedio y pico con factores, 10% Canary en TPS, costo relativo); para precios/capacidades AWS consultar documentación oficial y marcar `no verificado` lo no confirmado (el analista no tiene red; el principal valida).
  5. Preferir pocos supuestos bien elegidos a una lista exhaustiva; los que no cambian ninguna decisión no van o quedan con impacto bajo.
- **Salida obligatoria en `00-brief.md`**: sección `Análisis de intake — hechos, ambigüedades y omisiones` con tabla `ID | Tema | Tipo | Fuente | Valor propuesto / rango | Justificación costo-beneficio | Impacto | Opciones afectadas | Disparador | Destino (A# / pregunta)`, `Cifras derivadas`, `Top 5 preguntas que más cambian la decisión` y `Resumen de lo no resuelto`. Usar IDs descriptivos (`hecho-<slug>`, `ambiguedad-<slug>`, `omision-<slug>`); los supuestos van también a `01-evidence.md` como `A#` y las preguntas a la sección de preguntas abiertas.
- Separar **transcripción** de **interpretación** en la lectura del diagrama; listar ambigüedades como preguntas o supuestos.
- Al terminar el intake, **detenerse** y pedir revisión humana del brief. No pasar a `frame` sin `brief_confirmed`.

## C4 y Mermaid

- Fuente de verdad: `models/<system>/c4.json`. Salida generada: `diagrams/<system>/<system>-c4-<nivel>[-<contenedor>].md` (bloque `mermaid` embebido para GitHub/IDE) y `.mmd` (fuente Mermaid pura).
- Editar el modelo JSON (etiquetas en español, IDs kebab en inglés, una relación por par origen→destino y nivel) y correr `python3 scripts/render_c4.py --system <system>`; `--check` detecta diagramas desactualizados.
- Los `.md` se visualizan inline en GitHub, VS Code y visores compatibles, sin servicios externos ni links. No editar a mano `.md`/`.mmd`: se regeneran desde el JSON.
- Detalles y limitaciones en la skill `c4-mermaid`.

## Git y ramas

- `main` contiene sólo el registro canónico (decisiones aceptadas y scaffold). Un dossier en curso vive en una rama `arch/NNNN-slug` creada al inicio; commits por fase: `arch(NNNN): intake`, `arch(NNNN): frame`, `arch(NNNN): diverge`, `arch(NNNN): challenge r1`, `arch(NNNN): adr`, `arch(NNNN): c4`, `arch(NNNN): rfc`, `arch(NNNN): rehearse`.
- Abrir PR en borrador temprano (cuando la persona lo pida); merge al aceptar con rebase-and-merge o merge commit (no squash, para conservar el historial de fases). Una rama por iniciativa; no una por fase ni por opción.
- `intake/` está en `.gitignore`; no commitear PDFs fuente salvo indicación expresa.

## IA: transparencia

- Registrar en `trail.jsonl` y en el ADR («Uso de IA») qué fases usaron IA, qué modelo/herramienta y qué verificó una persona.
- No presentar razonamiento interno del modelo como evidencia; se guardan artefactos y fundamentos verificables. Las decisiones y la firma son humanas.
