# Cómo se construyó esta propuesta — process brief

**Dossier 0002 · Comunicación asíncrona multi-región con EventBridge para pagos** · Fecha: 2026-12-16 · Documento presentacional derivado; el registro auditable es `trail.jsonl` / `TRACE.md`.

## TL;DR

La propuesta no salió de una respuesta única del modelo, sino de un proceso por fases con **artefactos verificables, exploración independiente y puertas de decisión humanas**. Primero se separaron los hechos de los supuestos y se calcularon las cifras del problema. Después se fijaron criterios y pesos con una persona, se exploraron cinco opciones en paralelo con contexto fresco, un revisor independiente cuestionó el resultado sin conocer la preferencia del autor, y la decisión se redactó como ADR y se expresó como RFC y diagramas C4.

La conclusión es deliberadamente condicional: la matriz da un **empate técnico** (Active Routing 3,60 / Híbrido 3,55) y la decisión es una **Fase 1 de un roadmap**, no una victoria robusta. Los supuestos abiertos, los desacuerdos y las correcciones posteriores a la simulación de defensa quedaron registrados; no se presentan como hechos validados.

## Flujo seguido

```mermaid
flowchart TD
    A["Intake: documento fuente y diagrama"] --> B["Brief y evidencia<br/>hechos, ambigüedades, omisiones y supuestos"]
    B --> G1{{"Gate humano: brief_confirmed"}}
    G1 --> C["Frame: criterios y pesos"]
    C --> G2{{"Gate humano: frame_confirmed"}}
    G2 --> D["Diverge: cinco opciones en paralelo"]
    D --> E["Challenge independiente<br/>informe y dissent"]
    E --> F["Matriz de trade-offs<br/>30 puntajes y 13 sensibilidades"]
    F --> G3{{"Gate humano: challenge_reviewed"}}
    G3 --> G["Decide: ADR y roadmap C → E → D"]
    G --> G4{{"Gate humano: decision_accepted"}}
    G4 --> H["Express: RFC, C4 Mermaid y presentación"]
    H --> G5{{"Gate humano: artifacts_done"}}
    G5 --> I["Defensa simulada y ajustes de consistencia"]
```

| Fase | Qué se hizo | Qué quedó como evidencia | Gate humano |
|---|---|---|---|
| **Intake** | Se leyó el documento fuente (4 páginas y diagrama), se transcribió el diagrama por separado de su interpretación y un analista read-only sin red extrajo hechos, ambigüedades, omisiones, valores por defecto costo/beneficio, cifras derivadas y las cinco preguntas que más cambian la decisión. El agente principal contrastó contra la fuente y dejó precios y capacidades de AWS como **no verificados**. | Brief, evidencia inicial, 16 evidencias y 18 supuestos abiertos. | `brief_confirmed` (2026-12-16 17:45 UTC) |
| **Frame** | Se propusieron seis criterios con descripciones neutrales y pesos que suman 1,00: resiliencia/RPO-RTO 0,25; consistencia e idempotencia 0,25; costo total y simplicidad operativa 0,15; desacoplamiento y experiencia de desarrollo 0,15; observabilidad y gobernanza 0,10; evolutividad y migración 0,10. Sin evaluar opciones todavía. | Criterios y pesos confirmados y rúbrica de puntaje 1–5. | `frame_confirmed` (17:47 UTC) |
| **Diverge** | Cinco exploradores independientes, read-only y en paralelo, escribieron una hoja por enfoque: status quo, Dual Publish, Active Routing/Global Endpoints, Cell/Home e Híbrido. Cada uno tuvo una lente propia, no vio las hojas de los demás y escribió el mejor argumento contra su propia opción (steelman). | Cinco hojas de opción; 32 supuestos nuevos. | Revisión previa a la matriz |
| **Challenge** | Un revisor adversarial en contexto fresco y read-only examinó brief, evidencia, opciones y matriz sin conocer la preferencia del autor. Su informe se guardó sin suavizar y los desacuerdos no resueltos fueron a `dissent.md`. El autor respondió, corrigió puntajes y agregó sensibilidades. | Informe de challenge, dissent, matriz completa (5 opciones × 6 criterios) y 13 sensibilidades; supuesto adicional sobre qué significa RPO 0 por nivel. | `challenge_reviewed` (18:14 UTC) |
| **Decide** | Se redactó el ADR con la opción propuesta y su trazabilidad. Antes del gate de decisión se ajustó el planteo para presentar la opción como etapa inicial de una arquitectura evolutiva: Fase 0 de fundamentos, Fase 1 Active Routing, Fase 2 Híbrido, Fase 3 Cell/Home con ownership por clave. | ADR en estado `accepted` con disparadores, consecuencias, riesgos y disenso. | `decision_accepted` (18:30 UTC) |
| **Express** | Se escribió el RFC canónico, se embebieron cinco diagramas C4 en Mermaid generados desde un modelo JSON, se validó el dossier y el renderer, y se prepararon versiones presentacionales autocontenidas para revisión externa. | RFC canónico (`draft`), modelo C4, diagramas Mermaid, RFC presentacional y este process brief. | `artifacts_done` (18:46 UTC) |
| **Defensa y ajustes** | Una simulación de defensa con rol de tribunal adversarial hizo 10 preguntas y evaluó las respuestas. Sin cambiar la decisión aceptada se corrigieron inconsistencias: estado del ADR, frontera entre fases, lag objetivo, referencias, rúbrica y sensibilidades simétricas. La defensa actualizada queda en `07-defense.md` (local). | Informe de brechas y correcciones registradas en el trail. | No requiere un gate nuevo |

## Reglas que se siguieron

- **Hecho o supuesto, nunca mezcla**: cada afirmación relevante es evidencia con fuente verificable o supuesto con dueño, estado y forma de validación. Sin fuente, es supuesto. No se inventaron citas, métricas, precios ni URLs.
- **Fuente original preservada**: el PDF y su diagrama se leyeron completos; la transcripción del diagrama se separó de la interpretación. El documento fuente está en `intake/` (ignorado por git) y su nombre y huella SHA-256 quedaron en el brief.
- **Independencia de miradas**: intake, opciones y challenge se hicieron en subagentes con contexto fresco y permisos read-only. El autor principal fue el único que escribió en el dossier.
- **Desacuerdo visible**: el informe del revisor y el dissent se conservaron sin suavizar. El autor respondió a cada punto; los cambios de puntaje quedaron en el trail.
- **Puertas humanas**: ninguna fase avanzó sola. Las confirmaciones de brief, frame, challenge, decisión y artefactos fueron actos explícitos registrados con fecha, actor y nota.
- **Matriz transparente**: puntajes de 1 a 5 con justificación y evidencia; pesos que suman 1,00; análisis de sensibilidad que muestra cuándo cambia el liderazgo. La matriz se presenta como **insumo de una secuencia condicionada**, no como veredicto.
- **Trazabilidad generada**: `TRACE.md` se reconstruye desde el trail con `scripts/arch.py trace 0002 --write`; el dossier se valida con `scripts/arch.py validate 0002` y los diagramas con `scripts/render_c4.py --check`. No se editan a mano los diagramas generados.
- **Sin razonamiento interno como evidencia**: no se usan cadenas de pensamiento ni afirmaciones del modelo sin respaldo. Lo que se guarda son artefactos, citas, supuestos, comprobaciones y gates.

## Transparencia de uso de IA

| Fase | Intervención de IA | Intervención humana registrada |
|---|---|---|
| Intake | Subagente `intake-analyst` read-only sin red; agente principal valida y redacta el brief. | Revisión y gate `brief_confirmed`. |
| Frame | Agente principal propone criterios, descripciones y pesos. | Confirmación de pesos y encuadre en `frame_confirmed`. |
| Diverge | Cinco subagentes `option-explorer` en paralelo, contexto fresco, sin ver otras opciones. | Revisión de las hojas antes de la matriz. |
| Challenge | Subagente `challenger` en contexto fresco y read-only sin la preferencia del autor. | Revisión y gate `challenge_reviewed`. |
| Decide | Agente principal redacta el ADR y responde al challenge. | Ajuste del alcance evolutivo y gate `decision_accepted`; firma humana. |
| Express | Agente principal redacta RFC, RFC presentacional, C4 y este brief; ejecuta validaciones locales. | Revisión y gate `artifacts_done`. |
| Defensa | Subagente `challenger` simula un tribunal en dos pasadas; agente principal corrige inconsistencias. | Ajustes conservan la decisión ya aceptada; sin gate adicional. |

Las intervenciones humanas se limitan a lo que consta en `trail.jsonl`: **no se atribuye a una persona una verificación que no esté registrada**. En particular, precios oficiales, capacidades de AWS, estado actual de Pagos, tamaño real de evento, requisitos de seguridad/PCI, capacidad del equipo y definición de RPO por nivel siguen siendo **supuestos abiertos o insumos por validar**, no hechos confirmados.

## Lo que el proceso garantiza y lo que no

**Garantiza** que la recomendación es trazable, que las alternativas se evaluaron con el mismo marco, que el desacuerdo se escuchó antes de decidir, que las sensibilidades muestran la fragilidad del ranking y que las puertas de decisión fueron humanas.

**No garantiza** que los supuestos sean ciertos ni que la opción elegida sea la mejor en cualquier escenario. El proceso hace visible la incertidumbre, no la elimina. Los puntos que más pueden mover la decisión —tamaño real de evento, precios, estado actual de Pagos, capacidad del equipo, comportamiento de ARC/Global Endpoints, replicación nativa, seguridad/PCI, costo de transición y RPO 0 por nivel— están declarados con su forma de validación y su señal de revisión en el RFC presentacional y en el dossier.

## Dónde verificar el proceso

- [Registro completo de trazabilidad](TRACE.md): línea de tiempo, gates, matriz, sensibilidades, opciones y documentos del dossier.
- [RFC presentacional autocontenido](rfc-multi-region-async-payments.md): propuesta, arquitectura, roadmap, costos, gaps y preguntas abiertas.
- [ADR-0002](05-adr.md): decisión aceptada, consecuencias, riesgos y disenso.
- [RFC canónico](06-rfc.md): diseño detallado y diagramas C4 embebidos.
- [Informe de challenge](04-challenge/round-1.md) y [dissent](04-challenge/dissent.md): revisión adversarial y desacuerdos.
- [Brief](00-brief.md), [evidencia](01-evidence.md) y [matriz de trade-offs](03-tradeoff.json): fuentes, supuestos, criterios, puntajes y sensibilidades.
- `trail.jsonl`: eventos y gates en formato append-only; `intake/` conserva la fuente original fuera de git.
