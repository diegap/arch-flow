# Procedencia de skills y plantillas

Este repositorio **no instala skills ni plugins de la comunidad en tiempo de ejecución**. Las skills del flujo son propias, versionadas con los templates y los scripts a los que referencian, y se revisan como código.

## Qué es propio y qué es fuente primaria

| Pieza | Origen |
|---|---|
| `.opencode/skills/architecture-decision/` | Propia. El flujo de fases, gates humanos, dossier, reglas de evidencia e independencia es de la escuadra. |
| `.opencode/skills/adr-and-rfc/` | Propia. Estructura MADR (Markdown Architectural Decision Records) y ciclo de vida de ADR de Michael Nygard; formato RFC inspirado en prácticas públicas de RFC técnicos (resumen, motivación, guía, diseño detallado, alternativas, adopción, preguntas abiertas). |
| `.opencode/skills/c4-mermaid/` | Propia. Define el esquema del modelo y las reglas de notación a partir del modelo C4 de Simon Brown (Contexto, Contenedores, Componentes). El renderer genera Mermaid (`.md` con bloque embebido + `.mmd`), visualizable inline en GitHub/IDE sin servicios externos. |
| `templates/` | Propios, basados en las fuentes primarias anteriores. |
| `.opencode/agents/` | Propios (subagentes read-only para explorar opciones, desafiar y revisar artefactos). |
| `scripts/` | Propios, Python 3.9+ stdlib, sin dependencias. |

Fuentes primarias de referencia:

- MADR — <https://adr.github.io/madr/>
- Michael Nygard, «Documenting Architecture Decisions» (2011)
- C4 model — <https://c4model.com/>
- Mermaid — <https://mermaid.js.org/> (sintaxis de flowchart y directivas `subgraph`/`classDef`)

## Skills de la comunidad: qué se miró y por qué no se instalaron

Se relevaron ejemplos públicos (a la fecha de creación de este repo) para contrastar enfoques, sin copiar su contenido:

- **ADR:** `vercel/ai` (`adr-skill`), `skillrecordings/adr-skill`, `Jvdbreemen/adr-skill`, `addyosmani/agent-skills`, `architecture-decision-record/architecture-decision-record`. Están orientadas a que un agente de código registre decisiones mientras programa (formato, lifecycle, guards). Nuestro caso es distinto: dossier con evidencia, challenge independiente, matriz de sensibilidad y gates humanos. Se tomó la idea general de gates de completitud/evidencia, no texto ni código.
- **Excalidraw / Mermaid:** se descartó Excalidraw para diagramas versionados porque requiere abrir un visor externo o mantener SVG/JSON con coordenadas; se optó por Mermaid generado de forma determinística desde `c4.json` (`.md` con bloque embebido + `.mmd`), que se previsualiza inline en GitHub/IDE y es diff-friendly. El layout lo resuelve Mermaid; el modelo sigue siendo la fuente de verdad.
- **C4:** no se usa skill externa; la notación y el esquema del modelo son propios.

## Política para adoptar una skill externa en el futuro

1. Preferir fuente primaria o skill con licencia clara; verificar licencia y procedencia.
2. **Vendorizarla pineada** dentro del repo (copia o commit SHA registrado) y anotar aquí: origen, commit, licencia, motivo y qué se adaptó. Nunca instalar desde `main` en vivo.
3. Revisar el `SKILL.md` y sus scripts antes de commitear: una skill son instrucciones ejecutadas por un agente con acceso al repo.
4. Mantener una sola skill canónica por tema (evitar IDs duplicados y convenciones en conflicto).
5. Si una skill externa sólo aporta una idea, reescribirla en la skill propia y citar la fuente aquí.
