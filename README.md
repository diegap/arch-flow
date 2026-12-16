# arch-flow

Flujo de decisiones de arquitectura para una escuadra (platform enabler) con OpenCode: brief, análisis de intake asistido, opciones, matriz de tradeoffs, challenge independiente, ADR (MADR), RFC y diagramas C4 en Mermaid.

- **Estado y próximos pasos determinísticos:** `python3 scripts/arch.py next` (sin depender de la memoria del chat).
- **Gates humanos explícitos:** intake → frame → diverge → challenge → decide → express. La IA explora, desafía y redacta; las personas confirman y deciden.
- **Trazabilidad:** `trail.jsonl` append-only, evidencia `E#`/`A#`, `arch.py trace` y un commit por fase.
- **Cero dependencias:** Python 3.9+ stdlib. Sin pip, sin npm, sin red.

## Inicio rápido

```bash
python3 scripts/arch.py validate          # chequeo del scaffold (verde al crear el repo)
python3 scripts/arch.py new mi-decision   # crea decisions/0001-mi-decision/ desde templates
python3 scripts/arch.py next 0001         # muestra fase actual y próxima acción
python3 scripts/render_c4.py              # regenera los diagramas del modelo de ejemplo
python3 scripts/render_c4.py --check      # falla si los diagramas están desactualizados
```

Abrí el repo en OpenCode con un agente que pueda editar (p. ej. Build) y usá los comandos:

| Comando | Para qué |
|---|---|
| `/arch <slug>` / `/arch continue [id]` | Iniciar un dossier o avanzar según `arch.py next` |
| `/challenge <id>` | Ronda adversarial + matriz de tradeoffs + sensibilidad |
| `/adr <id>` | Redactar el ADR (propuesto) |
| `/rfc <id>` | Redactar el RFC opcional |
| `/c4 <system> [...]` | Editar `models/<system>/c4.json` y regenerar diagramas |
| `/rehearse <id>` | Simular la defensa (en español) y generar `07-defense.md` |

También podés escribir en lenguaje natural entre gates («continuá», respuestas a preguntas abiertas, «subí el peso de operación a 0.30»). Las transiciones usan los comandos; el estado siempre lo resuelve `arch.py next`.

## Flujo

```
intake ──[gate brief_confirmed]──▶ frame ──[gate frame_confirmed]──▶ diverge
   ▲                                                                     │
   │                                                                     ▼
   │                                                               challenge
   │                                                                     │
   │                                                                     ▼
   └─────────────────────────── decide ◀──[gate challenge_reviewed]──────┘
                                  │
                          [gate decision_accepted]
                                  ▼
                               express ──[gate artifacts_done]──▶ done
                                                                   │
                                                                   ▼
                                                    /rehearse (opcional)
```

En `waiting_human`, «continuá» significa «mostrame lo que hay y preguntá», no «decidí por mí». Los gates se registran sólo cuando la persona lo pide:

```bash
python3 scripts/arch.py gate 0001 brief_confirmed --by "Nombre Apellido"
```

## Estructura

```
AGENTS.md                       # contrato del flujo para OpenCode (se carga automáticamente)
.opencode/
  commands/                     # /arch /challenge /adr /rfc /c4 /rehearse
  agents/                       # intake-analyst, option-explorer, challenger, artifact-reviewer (read-only)
  skills/
    architecture-decision/      # fases, gates, reglas de evidencia e independencia
    adr-and-rfc/                # MADR, RFC, ciclo de vida
    c4-mermaid/                 # modelar C4 y generar .md + .mmd (Mermaid)
templates/                      # brief, evidence, option-sheet, tradeoff.json, adr, rfc, challenge-round
decisions/
  0000-record-architecture-decisions/   # registro semilla (ADR que describe este flujo)
models/notificaciones/c4.json   # sistema de ejemplo para probar el renderer
diagrams/notificaciones/        # salida generada (.md + .mmd) — no editar a mano
scripts/arch.py                 # estado, gates, trace, validate, new, log
scripts/render_c4.py            # C4 JSON -> Mermaid (.md + .mmd)
scripts/test_arch.py            # pruebas (unittest)
docs/skill-sources.md           # procedencia de skills y plantillas
```

Un dossier nuevo queda así:

```
decisions/NNNN-slug/
  00-brief.md
  01-evidence.md
  02-options/                   # mínimo 3 hojas, incluida a-status-quo.md
  03-tradeoff.json
  04-challenge/round-1.md       # + dissent.md si hay desacuerdos
  05-adr.md
  06-rfc.md                     # opcional
  07-defense.md                 # opcional, generado por /rehearse
  trail.jsonl                   # eventos + gates (append-only)
```

## Mostrar el camino de la decisión

- `python3 scripts/arch.py trace 0001` imprime la línea de tiempo (`trail.jsonl`), la matriz con puntajes ponderados, sensibilidad, cobertura de evidencia `E#`/`A#` y brechas actuales. Con `--write` genera `TRACE.md` en el dossier.
- `git log -- decisions/0001-*` muestra la evolución con un commit por fase (merge con rebase/merge commit, no squash).
- Cada fase deja rastro en el momento; el `challenger` y las respuestas quedan en `04-challenge/`, y los desacuerdos no resueltos en `dissent.md`. Los overrides humanos se registran con el gate y su `--note`.
- El brief conserva los IDs de requisito literales del enunciado; el ADR los mapea a conductores, evidencia y solución.

## Diagramas C4 y Mermaid

1. Editar `models/<system>/c4.json` (personas, sistemas externos, contenedores, componentes y relaciones).
2. Correr `python3 scripts/render_c4.py --system <system>` (genera `.md` + `.mmd` por nivel).
3. Ver o presentar: abrir el `.md` generado en GitHub, VS Code o cualquier visor Markdown con soporte Mermaid; el bloque ` ```mermaid ` se renderiza inline sin links ni servicios externos. El `.mmd` es la fuente Mermaid pura para otros visores.
4. No editar a mano `.md` ni `.mmd`: se regeneran desde `c4.json`. `--check` detecta diagramas desactualizados.

## Ramas y revisión

- `main` = registro canónico. Un dossier en curso va en una rama `arch/NNNN-slug`, con PR en borrador desde el inicio.
- Merge al aceptar con **rebase-and-merge o merge commit** (no squash) para conservar los commits por fase. Borrar la rama después.
- Los números de dossier se reservan creando la carpeta y empujando la rama temprano; `validate` rechaza duplicados.
- En un repo privado de cuenta gratuita la protección de ramas puede no estar disponible: usar convención + CI (ver abajo).

## Pruebas y CI

```bash
python3 -m unittest discover -s scripts -p 'test_*.py' -v
python3 scripts/arch.py validate
```

Un workflow de GitHub Actions opcional (`.github/workflows/validate.yml`) puede correr esas dos líneas en cada PR; se agrega cuando el repo remoto exista, si se quiere.

## Notas para la asignación (defensa en español)

- La fuente original va en `intake/` (ignorada por git); su hash queda en `00-brief.md`.
- Los artefactos y la defensa se escriben en español; IDs y claves en inglés.
- Orden recomendado: leer el PDF completo en intake → análisis `intake-analyst` (hechos/ambigüedades/omisiones con defaults costo/beneficio) → revisar el brief → fijar pesos → opciones → challenge → ADR → C4/RFC → `/rehearse` → merge a `main`.
