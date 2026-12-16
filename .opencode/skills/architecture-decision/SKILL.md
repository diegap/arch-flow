---
name: architecture-decision
description: Flujo de decisiones de arquitectura por fases con dossier, evidencia, challenge independiente, gates humanos y trazabilidad (usar al iniciar o continuar un dossier)
---

# Flujo de decisión de arquitectura

Usá esta skill siempre que se cree, continúe o revise un dossier en `decisions/NNNN-slug/`. El contrato completo vive en `AGENTS.md`; esta skill lo operacionaliza.

## Principio central

El estado está en el dossier. Antes de cualquier acción:

```bash
python3 scripts/arch.py next <id>
```

Eso devuelve la fase, el estado (`in_progress` / `waiting_human` / `done`), la próxima acción, los `issues` bloqueantes y el comando de gate cuando corresponde. Seguilo; no infieras la fase desde la conversación.

- `in_progress`: producí/arreglá lo que falta y volvé a correr `next`.
- `waiting_human`: resumí, mostrá preguntas y **detenete**. No registres gates.
- `gate` sólo se ejecuta cuando la persona lo pide explícitamente, con su nombre en `--by`.

## Fases y artefactos

### 1. intake — leer la fuente y encuadrar
- Crear dossier: `python3 scripts/arch.py new <slug> --title "..."` (si no existe). Crear rama `arch/NNNN-<slug>`.
- Fuente original en `intake/` (ignorada por git); registrar nombre y SHA-256 en `00-brief.md`.
- Leer el documento completo; si es PDF, leer texto y páginas como imagen para los diagramas. Si el render del diagrama es ilegible, pedir captura al humano en lugar de suponer.
- Lanzar el subagente `intake-analyst` (contexto fresco, read-only, sin red) pasándole el texto completo y la transcripción/páginas del diagrama. El analista **no evalúa alternativas ni recomienda**; entrega hechos, ambigüedades y omisiones con fuente, valor por defecto propuesto/rango con justificación costo/beneficio, impacto, opciones afectadas, disparador y destino (pregunta o `A#`). Para precios/capacidades AWS deja `no verificado` y lo valida el principal con documentación oficial.
- `00-brief.md` en español: enunciado, requisitos con IDs literales, criterios de evaluación, restricciones/no-objetivos, atributos de calidad (escenarios), lectura del diagrama (transcripción ≠ interpretación), `Análisis de intake — hechos, ambigüedades y omisiones` (tabla con IDs descriptivos `hecho-`/`ambiguedad-`/`omision-`), `Cifras derivadas`, `Top 5 preguntas que cambian la decisión`, `Resumen de lo no resuelto`, preguntas abiertas. Sin `TODO`.
- `01-evidence.md`: cada hecho `E#` con fuente y fecha; cada supuesto `A#` con dueño, estado (`abierto`) y validación. Los supuestos declarados en el triage se registran aquí.
- Al terminar, `log` + `validate` + `next` → `waiting_human` (`brief_confirmed`). Presentar el brief y las preguntas. No avanzar.

### 2. frame — criterios y pesos
- Proponer en `03-tradeoff.json` ≥2 criterios con `name`, `description`, `weight` > 0 y suma 1.0. Derivarlos de requisitos y atributos de calidad. No cargar puntajes si todavía no hay opciones.
- Explicar la propuesta y las tensiones entre criterios. El humano confirma con `frame_confirmed`.

### 3. diverge — opciones en paralelo e independientes
- Lanzar subagentes `option-explorer` en paralelo (contexto fresco, read-only), cada uno con una lente/opción y sin ver las demás. Incluir siempre una lente status quo y al menos una de build/buy/adapt, operación/costo, seguridad/cumplimiento, equipo/Conway según el problema.
- Pasar a cada uno: brief, evidencia y lente. Pedir hoja markdown + supuestos nuevos + preguntas.
- El agente principal escribe `02-options/a-status-quo.md`, `b-<enfoque>.md`, `c-<enfoque>.md`, ... con `templates/option-sheet.md` (`option: A/B/C`, `title`, `is_status_quo`). Mantener el steelman de cada una; no suavizar críticas.
- Agregar supuestos nuevos a `01-evidence.md` como `A#` (`abierto`, con dueño y validación). No inventar evidencia.
- Al terminar, informar y detenerse para revisión humana (no hay gate; `next` pasa a `challenge` cuando las hojas están listas).

### 4. challenge — desafío adversarial y matriz
- Lanzar un subagente `challenger` (contexto fresco, read-only) con los artefactos; **no** pasarle preferencia ni razonamiento del autor. Guardar su informe en `04-challenge/round-1.md` sin suavizarlo; agregar «Respuesta del autor» si corresponde.
- Completar `03-tradeoff.json`: `criteria`, `options` (con `file` e `is_status_quo`), `scores` (1-5, `rationale`, `evidence` con `E#`/`A#` existentes), `sensitivity` (≥1 entrada `{change, result}`). Si un puntaje no se sostiene, corregirlo y registrar el cambio en el trail.
- Desacuerdos sin resolver → `04-challenge/dissent.md` (punto, postura, respuesta, estado). Si no hay, no crear el archivo.
- `log` + `validate` + `next` → `waiting_human` (`challenge_reviewed`). Presentar líder, puntajes, sensibilidad, puntos del challenger y disenso. No registrar el gate.

### 5. decide — ADR
- Copiar `templates/adr.md` a `05-adr.md`, reemplazando `{{ID}}`, `{{TITLE}}`, `{{DATE}}`; `status: proposed`; `deciders` con nombres reales; `systems` con los IDs de sistemas C4 que correspondan o `[]`.
- Completar en español: contexto, conductores y trazabilidad (requisito → evidencia → cómo lo aborda), opciones con enlaces y steelman, decisión, consecuencias (positivas y negativas/costos aceptados), riesgos y mitigaciones, disenso, disparadores de revisión, referencias, uso de IA. Sin `TODO`.
- `log` + `validate` + `next` → `waiting_human` (`decision_accepted`). Sólo el pedido explícito del humano dispara `arch.py gate <id> decision_accepted --by "<nombre>"`, que además cambia el status a `accepted`.

### 6. express — RFC y C4
- RFC opcional (`/rfc`): `06-rfc.md` desde `templates/rfc.md`.
- C4 (`/c4`): editar `models/<system>/c4.json` (fuente de verdad), correr `python3 scripts/render_c4.py --system <system>` y `--check`. Nunca editar a mano `.md`/`.mmd` generados (Mermaid; `.md` con bloque embebido + `.mmd` fuente). Ver la skill `c4-mermaid`.
- `log` + `validate` + `next` → `waiting_human` (`artifacts_done`). El humano decide cuándo registrar el gate, con `--note` si omitió RFC o diagramas.

### 7. done — defensa y publicación
- `/rehearse <id>` genera `07-defense.md`; `arch.py trace <id> --write` genera `TRACE.md`.
- Commit por fase en la rama del dossier; PR en borrador; merge con rebase/merge commit (no squash) al aceptar. Nada de push/PR sin pedido explícito.

## Evidencia y calidad

- `E#`: afirmación verificable con fuente y fecha. `A#`: supuesto con dueño, estado (`abierto`, `en_validacion`, `validado`, `refutado`) y validación. Sin fuente = supuesto.
- Los IDs de requisito del brief se conservan literales (no se traducen ni renumeran).
- Cada score cita evidencia; la sensibilidad muestra si la ganadora cambia al mover pesos o supuestos críticos.
- El objetivo del challenge no es aprobar el documento: es encontrar dónde se rompe antes de la defensa.

## Idioma

- Artefactos y comunicación con la persona: español. Claves de frontmatter, enums, nombres de archivo, IDs C4 y comandos: inglés/kebab-case.

## Errores frecuentes a evitar

- Escribir un ADR «aceptado» a mano sin gate humano (validator lo rechaza).
- Suavizar el informe del challenger o saltear la independencia (pasarle la opción preferida).
- Opciones strawman o sin status quo; puntajes sin rationale/evidencia; sensibilidad decorativa.
- Commitear el PDF fuente en `intake/` sin autorización; inventar fuentes.
- Reconstruir el trail al final en lugar de registrar eventos y gates cuando ocurren.
