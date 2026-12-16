---
name: adr-and-rfc
description: Plantillas y reglas para redactar ADR (MADR en español) y RFC del dossier, con trazabilidad y ciclo de vida
---

# ADR y RFC

Usá esta skill junto con `architecture-decision` al redactar `05-adr.md` o `06-rfc.md`.

## ADR — Registro de Decisión de Arquitectura

Plantilla: `templates/adr.md`. Un ADR por dossier en `decisions/NNNN-slug/05-adr.md`. Es la decisión y su fundamento, no el acta de la reunión.

### Frontmatter (claves en inglés; valores controlados)

```yaml
---
id: "0001"                  # igual al número de la carpeta
title: "..."                # en español
status: proposed            # proposed | accepted | rejected | superseded | deprecated
date: 2026-12-14            # YYYY-MM-DD
deciders: [Nombre, Nombre]  # personas reales; nunca "IA"
systems: []                 # IDs de sistemas C4 con diagrama (models/<system>/c4.json) o []
supersedes: []              # IDs de ADR reemplazados
superseded_by: []           # IDs de ADR que lo reemplazan
---
```

Ciclo de vida:

- Se escribe con `status: proposed`.
- Sólo pasa a `accepted` cuando la persona pide registrar el gate `decision_accepted`; `scripts/arch.py gate` actualiza el status. No editar `status` a mano (el validator detecta inconsistencias).
- Un ADR aceptado es inmutable en su fondo: si cambia la decisión, se crea un ADR nuevo con `supersedes: [0001]` y se actualiza el anterior con `status: superseded` y `superseded_by` (en una rama nueva).
- `rejected` y `deprecated` existen para decisiones no adoptadas o retiradas; el gate no los pone automáticamente.

### Secciones (MADR en español)

1. **Contexto y problema** — fuerzas, restricciones, por qué hay que decidir ahora.
2. **Conductores de decisión y trazabilidad** — tabla `requisito/conductor | evidencia (E#/A#) | cómo lo aborda la opción elegida`; usar los IDs literales del brief.
3. **Opciones consideradas** — todas las hojas de `02-options/` con enlace y por qué se descartaron; steelman primero, sin caricaturizar.
4. **Decisión** — la opción elegida, en presente y en una frase.
5. **Consecuencias** — positivas y negativas/costos aceptados (técnicos, operativos, económicos, organizacionales).
6. **Riesgos y mitigaciones** — riesgos concretos, con señal temprana y mitigación.
7. **Disenso registrado** — qué dijo el challenger y por qué se decide igual (o qué cambió).
8. **Disparadores de revisión** — métrica, evento o fecha que obliga a revisar la decisión.
9. **Referencias y evidencia** — brief, evidencia, matriz, challenge, modelos/diagramas, RFC.
10. **Uso de IA (provenance)** — fases asistidas, herramienta/modelo y verificación humana.

### Checklist de calidad

- Sin `TODO`; sin afirmaciones sin evidencia o supuesto identificado.
- Cada requisito crítico del brief aparece en la trazabilidad.
- Un lector que no participó puede entender por qué se eligió y por qué no las otras.
- Las consecuencias negativas son reales (no «podría ser un poco más complejo»).
- El disenso no está edulcorado.
- `systems` sólo lista sistemas con modelo C4; `python3 scripts/arch.py validate <id>` pasa.

## RFC — Request for Comments (opcional)

Plantilla: `templates/rfc.md`. Archivo `decisions/NNNN-slug/06-rfc.md`. Usalo cuando el cambio afecta a otros equipos, requiere coordinación o necesita un nivel de detalle de diseño mayor que el ADR; si la decisión es local, no es obligatorio.

Frontmatter: `id`, `title`, `status: draft` (`draft | review | accepted`), `date`, `adr: "<id del dossier>"` (el validator exige coincidencia), `authors` con nombres reales.

Secciones: Resumen, Motivación (enlaza requisitos/evidencia), Guía de alto nivel, Diseño detallado, Diagramas C4 (Mermaid: `.md` con bloque embebido + `.mmd`), Alternativas y drawbacks, Estrategia de adopción y migración (fases, compatibilidad, rollback, comunicación), Preguntas abiertas, Referencias.

Reglas:

- El RFC desarrolla la decisión del ADR; no la contradice. Si al escribirlo aparece una decisión distinta, hay que volver al ADR (nuevo dossier o supersesión).
- Los diagramas Mermaid se referencian desde `diagrams/<system>/` (`.md` para vista previa inline y `.mmd` como fuente); no se duplican a mano.
- Lo que no está respaldado por evidencia va como pregunta abierta o supuesto, no como afirmación.

## Fuentes primarias

Ver `docs/skill-sources.md`: MADR (<https://adr.github.io/madr/>), Michael Nygard «Documenting Architecture Decisions», prácticas públicas de RFC técnicos y C4 model (<https://c4model.com/>). Esta skill es propia; no instala skills de la comunidad.
