---
id: "{{ID}}"
title: "{{TITLE}}"
date: {{DATE}}
---

# Brief — {{TITLE}}

<!--
Guía de llenado:
- Reescribir el problema con las palabras del enunciado; no interpretar de más.
- Requisitos: conservar los IDs tal como aparecen en la fuente (no traducir ni renumerar).
- Leyenda de IDs: R# = requisito literal; E# = evidencia verificable; A# = supuesto; C# = criterio de evaluación. En el triage de intake usá IDs descriptivos: hecho-<slug>, ambiguedad-<slug>, omision-<slug>.
- Todo lo que no venga de la fuente es un supuesto: registrarlo también en 01-evidence.md.
- Reemplazar cada "TODO" antes de confirmar el brief (el gate lo verifica).
-->

## Enunciado y contexto

TODO: ¿Cuál es el problema, para quién y por qué importa ahora? (3-6 líneas)

## Requisitos

| ID | Texto literal / resumen fiel | Tipo | Notas |
|---|---|---|---|
| TODO | TODO | TODO | TODO |

Tipos sugeridos: funcional, no funcional, restricción, entregable, criterio de evaluación.

## Criterios de evaluación y éxito

TODO: ¿Cómo se juzga que la solución es buena? Incluir criterios explícitos del enunciado y atributos de calidad derivados.

## Restricciones y no-objetivos

TODO: Presupuesto, plazos, tecnología obligatoria, cumplimiento normativo, equipo, qué queda explícitamente fuera.

## Atributos de calidad (escenarios)

TODO: Para cada atributo relevante: estímulo, entorno, respuesta esperada y medida. (Ej.: latencia p95, disponibilidad, costo por mes, tiempo de recuperación.)

## Lectura del diagrama

<!-- Si la fuente incluye diagramas, transcribir cajas, flechas y etiquetas; separar transcripción de interpretación y listar ambigüedades. Si no aplica, escribir "No aplica". -->

TODO: Inventario del diagrama (elementos, relaciones, leyenda), qué dice el diagrama que el texto no dice y viceversa; interpretación propuesta separada de la transcripción.

## Análisis de intake — hechos, ambigüedades y omisiones

<!--
Rol analista (previo a frame; no evalúa alternativas ni recomienda una solución).
- HECHOS: lo que el documento afirma explícitamente, con sección/página.
- AMBIGÜEDADES: afirmaciones con más de una lectura posible.
- OMISIONES: datos necesarios para decidir que no aparecen.
- Para cada ambigüedad/omisión: valor por defecto propuesto con rango y justificación costo/beneficio (crítico, pragmático, sin favorecer una opción; si la favorece, marcarlo), impacto, opciones afectadas, disparador de revisión y si es pregunta o supuesto.
- El analista no consulta red; para precios/capacidades AWS dejar la consulta pendiente como "no verificado" para que el principal la valide con documentación oficial.
- Tabla obligatoria con al menos una fila; IDs descriptivos (hecho-<slug>, ambiguedad-<slug>, omision-<slug>).
-->

| ID | Tema | Tipo | Fuente | Valor propuesto / rango | Justificación costo-beneficio | Impacto | Opciones afectadas | Disparador | Destino (A# / pregunta) |
|---|---|---|---|---|---|---|---|---|---|
| TODO | TODO | hecho / ambigüedad / omisión | TODO | TODO | TODO | alto / medio / bajo | TODO | TODO | TODO |

## Cifras derivadas

<!-- Fórmulas: eventos/mes, TPS promedio, TPS pico con factores, 10% Canary, costo relativo. Marcar "no verificado" lo que no se pudo confirmar con documentación oficial. -->

| Variable | Cálculo | Valor | Supuesto / Fuente |
|---|---|---|---|
| TODO | TODO | TODO | TODO |

## Top 5 preguntas que más cambian la decisión

1. TODO

## Resumen de lo no resuelto

TODO: Dos o tres líneas con lo que sigue sin resolver y su disparador.

## Preguntas abiertas / ambigüedades

TODO: Lista numerada de preguntas. Cada una con la hipótesis de trabajo mientras no se responda.

## Fuente

- Documento: TODA la referencia (nombre de archivo / enlace)
- Hash SHA-256: TODO
- Fecha de lectura: {{DATE}}
