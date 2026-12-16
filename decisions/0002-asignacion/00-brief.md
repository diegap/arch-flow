---
id: "0002"
title: "Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región)"
date: 2026-12-15
---

# Brief — Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región)

## Enunciado y contexto

El negocio de pagos opera un ecosistema de pagos con un flujo de referencia (Pagos) que mueve aproximadamente 700.000 eventos diarios (~8 TPS promedio) sobre Amazon EventBridge y servicios serverless/distribuidos. La operación se piensa Multi-Región (Active/Active y Active/Standby en us-east-1 y us-east-2) para garantizar alta disponibilidad, resiliencia ante caídas regionales y despliegues seguros con estrategia Canary (ej. 90% tráfico en us-east-1 / 10% tráfico en us-east-2). Desde Tech Solutions, el desafío es diseñar la plataforma y los patrones cross de mensajería, replicación y consumo para que los equipos de producto (Producers y Consumers) operen en escenarios Normal (100/0), Canary (90/10) y Failover regional sin perder eventos, sin procesar duplicados desordenados y sin acoplar su lógica de negocio a la topología de infraestructura. El entregable es una evaluación comparativa de alternativas y una propuesta de arquitectura objetivo defendible ante el Head de Tecnología y los referentes de arquitectura.

## Requisitos

> La fuente no asigna IDs de requisito explícitos; se conservan literales las referencias de sección, escenario y opción, y se asignan IDs `R#` para trazabilidad sin renumerar nada de la fuente.

| ID | Texto literal / resumen fiel | Tipo | Notas |
|---|---|---|---|
| R1 | Operación Multi-Región (Active/Active y Active/Standby en us-east-1 y us-east-2) para garantizar alta disponibilidad, resiliencia ante caídas regionales y despliegues seguros bajo estrategia Canary (ej. 90% tráfico en us-east-1 / 10% tráfico en us-east-2). | Restricción / no funcional | Sección 1. |
| R2 | El flujo de referencia (Pagos) mueve aproximadamente 700.000 eventos diarios (equivalente a ~8 TPS promedio) a través de una arquitectura asíncrona basada en Amazon EventBridge y servicios serverless/distribuidos. | Restricción / línea base | Sección 1. Volumen moderado/bajo en costo de EventBridge. |
| R3 | Diseñar la plataforma y los patrones cross de mensajería, replicación y consumo para que Producers y Consumers operen en Normal (100/0), Canary (90/10) y Failover regional sin perder eventos, sin procesar duplicados desordenados y sin acoplar su lógica de negocio a la topología de infraestructura. | Funcional / no funcional (objetivo central) | Sección 1. |
| R4 | Presentar ante el Head de Tecnología y los referentes de arquitectura la evaluación comparativa de alternativas y la propuesta de arquitectura objetivo para la comunicación asíncrona multi-región con EventBridge. | Entregable | Sección 2. |
| R5 | Propuesta defendible a nivel ingeniería: análisis profundo de trade-offs entre patrones de publicación/replicación/consumo, manejo de idempotencia y ordenamiento, gobernanza de contratos, análisis de qué factores impactan la estructura de costos (qué variables mueven o no la aguja dado el volumen actual), estrategia de failover (incluyendo RPO/RTO y capacidad de descubrir y proponer alternativas técnicas y de servicios), observabilidad distribuida y plan de adopción/rollout por fases que acelera el time-to-market de los squads consumidores. | Criterio de evaluación | Sección 2. |
| R6 | Estado Normal (100/0): el 100% de los productores y consumidores activos operan en us-east-1. | Escenario / funcional | Sección 3, escenario 1. |
| R7 | Despliegue Canary (90/10): el 90% de los eventos se originan en productores de us-east-1 y el 10% en productores de us-east-2, mientras que el dominio consumidor principal sigue teniendo su home en us-east-1. | Escenario / funcional | Sección 3, escenario 2. |
| R8 | Failover Regional (us-east-1 degradado/caído): el tráfico y el procesamiento deben conmutar hacia us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado. | Escenario / no funcional | Sección 3, escenario 3. |
| R9 | Evaluar Opción A — Dual Publish: cada productor ejecuta PutEvents simultáneamente hacia el bus central de us-east-1 y el de us-east-2; los consumidores están desplegados en ambas regiones y consultan un estado para decidir si procesan o descartan/deduplican los eventos que llegan por duplicado. | Funcional / criterio de evaluación | Sección 3, Opción A. |
| R10 | Evaluar Opción B — Active Routing / Global Endpoints: los productores publican únicamente en la región activa consultando un Port/Switch cacheado o utilizando EventBridge Global Endpoints con Route 53 Application Recovery Controller (ARC); en Canary los productores de us-east-2 publican cross-region hacia us-east-1 o localmente según el endpoint activo; consumidores de us-east-2 en standby sin recibir eventos en estado normal. | Funcional / criterio de evaluación | Sección 3, Opción B. |
| R11 | Evaluar Opción C — Publicación local, replicación de plataforma y consumo por ownership (Cell / Home-based): productores publican localmente en el bus de su región (Transactional Outbox + CDC en dominios críticos como Pagos); la plataforma replica asíncronamente entre regiones (central bus → central-réplica de la otra región) asumiendo lag de replicación y definiendo RPO/RTO aceptable; consumidores leen desde un Port cacheado la región home de su dominio; la celda home procesa eventos locales + replicados (idempotencia y orden) y la celda standby hace ack o descarta si no es home. | Funcional / criterio de evaluación | Sección 3, Opción C. |
| R12 | 4.1 Evaluación de Opciones y Trade-offs: analizar pros, contras y modos de falla de alternativas de publicación y consumo en Normal (100/0), Canary (90/10) y Failover; descubrir y justificar qué servicios o capacidades técnicas (nativos de AWS y patrones de software) aplican mejor a cada caso, contemplando tiempos de replicación, demoras y consistencia. | Criterio de evaluación | Sección 4.1. |
| R13 | 4.1 Decisión Arquitectónica y Estrategia Evolutiva: proponer arquitectura objetivo o plan de evolución por fases según madurez del sistema, justificado por complejidad, costos, RPO y RTO. | Criterio de evaluación | Sección 4.1. |
| R14 | 4.2 Outbox + CDC y Garantías de Entrega: diseñar el mecanismo en AWS (DynamoDB Streams / RDS + EventBridge Pipes) y explicar qué problema resuelve frente a publicar directamente en el código de aplicación. | Criterio de evaluación | Sección 4.2. |
| R15 | 4.2 Idempotencia, Ordenamiento y Tablas Globales: implementar idempotencia real distinguiendo deduplicar la recepción vs. proteger el efecto secundario de negocio; considerar limitaciones de réplica asíncrona en DynamoDB Global Tables (posibles escrituras concurrentes en ambas regiones); manejar orden fuera de secuencia (versiones/timestamp) en eventos de estado de pagos. | Criterio de evaluación | Sección 4.2. |
| R16 | 4.2 Split-Brain, Lag de Replicación y RPO/RTO: estimar RPO y RTO para cada enfoque; en Opciones B y C con estados cacheados, explicar cómo evitar pérdida de datos o duplicación en la ventana de conmutación. | Criterio de evaluación | Sección 4.2. |
| R17 | 4.3 Instrumentación y Trazabilidad Cross-Region: para 700.000 eventos/día (~8 TPS), estructurar la metadata del evento (correlation_id, source_region, sequence_number, schema_version) para auditar trazabilidad end-to-end y medir replication lag. | Criterio de evaluación | Sección 4.3. |
| R18 | 4.3 Manejo de Errores, DLQs y Game Days: diseñar estrategia de Dead Letter Queues (DLQs), EventBridge Archives y reprocesamiento (Replay); planificar pruebas periódicas de failover (Game Days) y gobernanza de contratos de eventos (Schema Registry, retrocompatibilidad). | Criterio de evaluación | Sección 4.3. |
| R19 | 4.4 Abstracción y Developer Experience (DX): encapsular la lógica de lectura de Port, idempotencia, publicación y validación de esquemas (SDKs, middlewares, plantillas Terraform/CDK) para facilitar la adopción squad-by-squad. | Criterio de evaluación | Sección 4.4. |
| R20 | 4.4 Plan de Rollout y Migración por Fases: proponer un plan de migración progresivo sin interrumpir la operación actual de Pagos. | Criterio de evaluación / restricción | Sección 4.4. |

**Correspondencia de etiquetas de opciones**: el documento fuente llama «Opción A» a Dual Publish (`R9`/`E8`), «Opción B» a Active Routing / Global Endpoints (`R10`/`E9`) y «Opción C» a Cell / Home-based (`R11`/`E10`). En las hojas y en la matriz de este dossier se usa: **A = Status quo**, **B = Dual Publish** (Opción A de la fuente), **C = Active Routing / Global Endpoints** (Opción B de la fuente), **D = Cell / Home-based** (Opción C de la fuente), **E = Híbrido** (variante).

## Criterios de evaluación y éxito

El enunciado se juzga por la calidad de la evaluación comparativa y de la propuesta ante el Head de Tecnología y los referentes de arquitectura (R4-R5):

1. **Cobertura de alternativas y escenarios**: evaluar publicación, replicación y consumo en Normal 100/0, Canary 90/10 y Failover, incluyendo las Opciones A, B y C propuestas y sus modos de falla (R6-R13).
2. **Corrección bajo duplicados y desorden**: idempotencia real (recepción vs. efecto de negocio), orden por versión/timestamp, split-brain y escrituras concurrentes (R3, R15, R16).
3. **Resiliencia medible**: estrategia de failover con RPO/RTO explícitos por enfoque y comportamiento en la ventana de conmutación (R8, R16).
4. **Economía a escala real**: identificar qué variables mueven la estructura de costos y cuáles no dado el volumen de 700.000 eventos/día (~8 TPS), sin sobredimensionar (R2, R5).
5. **Operabilidad y gobernanza**: metadata de trazabilidad, medición de replication lag, DLQ/Archive/Replay, Game Days, Schema Registry y retrocompatibilidad (R17-R18).
6. **Adopción y time-to-market**: abstracción para squads (SDK/middleware/IaC), plan de rollout por fases sin interrumpir Pagos y evolución según madurez (R13, R19-R20).

## Cobertura de las Preguntas Guía del documento (sección 4)

<!-- Checklist explícita para verificar que la propuesta final responde todos los sub-items de las Preguntas Guía (4.1–4.4). El estado se actualiza a lo largo de las fases; no eliminar sub-items. -->

| Sub-item fuente | Requisito | Tema | Dónde se responde en la propuesta | Estado |
|---|---|---|---|---|
| 4.1 Evaluación de Opciones y Trade-offs | R12 | Pros, contras, modos de falla y servicios/patrones por escenario | `02-options/`, `03-tradeoff.json`, `04-challenge/`, `05-adr.md` (opciones y disenso) | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.1 Decisión Arquitectónica y Estrategia Evolutiva | R13 | Arquitectura objetivo o evolución por fases justificada por complejidad, costos, RPO y RTO | `05-adr.md` (decisión y consecuencias), `06-rfc.md` (evolución) | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.2 Outbox + CDC y Garantías de Entrega | R14 | Diseño en AWS (DynamoDB Streams / RDS + EventBridge Pipes) y problema que resuelve | `06-rfc.md` (diseño detallado), `05-adr.md` (trazabilidad) | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.2 Idempotencia, Ordenamiento y Tablas Globales | R15 | Dedupe de recepción vs. efecto de negocio, Global Tables y orden por versión/timestamp | `06-rfc.md` (idempotencia, versionado, consistencia), `03-tradeoff.json` (C2) | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.2 Split-Brain, Lag de Replicación y RPO/RTO | R16 | RPO/RTO por enfoque y prevención de pérdida/duplicación en ventana de conmutación | `06-rfc.md` (conmutación/fencing, lag, RPO/RTO), `03-tradeoff.json` (C1/C2) | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.3 Instrumentación y Trazabilidad Cross-Region | R17 | Metadata (`correlation_id`, `source_region`, `sequence_number`, `schema_version`) y medición de replication lag | `06-rfc.md` (diseño y observabilidad), `05-adr.md` | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.3 Manejo de Errores, DLQs y Game Days | R18 | DLQs, EventBridge Archives, Replay, Game Days y gobernanza de contratos (Schema Registry, retrocompatibilidad) | `06-rfc.md` (errores, replay, gobernanza), `05-adr.md` | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.4 Abstracción y Developer Experience (DX) | R19 | SDK/middleware/plantillas Terraform/CDK para Port, idempotencia, publicación y validación | `06-rfc.md` (DX), `03-tradeoff.json` (C4), `05-adr.md` | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |
| 4.4 Plan de Rollout y Migración por Fases | R20 | Migración progresiva sin interrumpir la operación actual de Pagos | `06-rfc.md` (adopción y migración), `05-adr.md`, `07-defense.md` | Cubierto en ADR-0002/RFC-0002/C4 (2026-12-16) |

## Restricciones y no-objetivos

- **Tecnología base**: Amazon EventBridge y servicios serverless/distribuidos; puede complementarse con servicios nativos de AWS (EventBridge Pipes, DynamoDB Streams, RDS, Global Endpoints, Route 53 ARC, Schema Registry, Archives, SQS/DLQ, KMS, etc.) y patrones de software (Outbox/CDC, idempotencia, versionado) (R1, R2, R9-R14).
- **Regiones**: us-east-1 y us-east-2 (R1).
- **Volumen de referencia**: Pagos, ~700.000 eventos/día, ~8 TPS promedio (R2).
- **Continuidad**: el plan de migración no debe interrumpir la operación actual de Pagos (R20).
- **Restricciones no especificadas en la fuente**: no hay presupuesto, plazo, tamaño de equipo, stack exacto de persistencia de Pagos ni objetivos numéricos de RPO/RTO/SLA en el PDF. Se tratan como supuestos/preguntas abiertas (A6, A10, A13, A17) y el análisis debe proponer y justificar valores y variables de costo.
- **No-objetivos explícitos**: la fuente no declara no-objetivos. Por el volumen indicado (moderado/bajo en costo de EventBridge), no se requiere optimizar para throughput masivo; el foco está en patrones multi-región, consistencia, operación, costo real y adopción.
- **Alcance del análisis**: las opciones A/B/C del texto son enfoques de ejemplo ("por ejemplo"); se permite evaluar híbridos y status quo (A9). Los valores por defecto del triage son supuestos de trabajo, no recomendaciones ni compromisos (especialmente RPO/RTO en A6).

## Atributos de calidad (escenarios)

| Atributo | Estímulo | Entorno | Respuesta esperada | Medida |
|---|---|---|---|---|
| Disponibilidad / resiliencia | Caída o degradación de us-east-1 | Failover regional con tráfico normal | Conmutar tráfico y procesamiento a us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado | RTO y RPO definidos por enfoque; cero pérdida en tránsito según R8 |
| Consistencia / corrección | Duplicados por dual publish, reintentos o replicación; eventos fuera de orden; escrituras concurrentes en ambas regiones | Normal, Canary y Failover | No procesar duplicados; resolver orden por versión/timestamp; proteger efecto secundario de negocio | Tasa de efectos duplicados = 0; eventos fuera de orden detectados/descartados según versión |
| Recuperabilidad | Fallo regional o lag de replicación en la ventana de conmutación | Opciones B y C con estado cacheado | Evitar pérdida o duplicación; cumplir RPO/RTO acordados o supuestos de trabajo | RPO y RTO estimados por opción; replication lag medido |
| Observabilidad / auditabilidad | Flujo end-to-end de un evento en 700.000/día (~8 TPS) | Multi-región | Trazabilidad con correlation_id, source_region, sequence_number, schema_version; medición de replication lag | Capacidad de reconstruir recorrido del evento y medir lag |
| Operabilidad y gobernanza | Error de negocio o técnico; cambio de contrato; ensayo de failover | Operación normal y Game Days | DLQ, Archive, Replay, Schema Registry con retrocompatibilidad, Game Days periódicos | Mensajes en DLQ reproducibles; contratos versionados compatibles; Game Days ejecutados |
| Eficiencia de costos | 700.000 eventos/día (~8 TPS promedio) | Multi-región | Identificar variables que mueven el costo (p. ej. cross-region, replicación, almacenamiento, componentes fijos, requests) y las que no | Análisis costo relativo por opción a volumen actual |
| Evolutividad / DX | Nuevo squad productor o consumidor | Adopción squad-by-squad | Encapsular Port, idempotencia, publicación y validación en SDK/middleware y plantillas IaC; lógica desacoplada de la topología | Time-to-market de squads; grado de acoplamiento a topología |
| Desempeño / latencia | Publicación normal y propagación cross-region | Tres escenarios operativos | Procesamiento dentro de latencias aceptables; lag de replicación explícito | Latencia de procesamiento y replication lag observados vs. objetivo propuesto |

## Lectura del diagrama

### Transcripción (página 1, figura sin título ni leyenda)

**Contenedores y elementos:**

- **Cuenta productora** (recuadro rosa):
  - **us-east-1** (recuadro celeste): caja `Productores` → cilindro `Bus outbound R1`.
  - **us-east-2** (recuadro naranja): caja `Productores` → cilindro `Bus outbound R2`.
- **Cuenta consumidora** (recuadro celeste):
  - **us-east-1** (recuadro verde): cilindro `Bus inbound R1` → caja `Consumidor home = us-east-1`.
  - **us-east-2** (recuadro violeta): cilindro `Bus inbound R2` → caja `Consumidor standby`.
- **Hexágono** a la izquierda: `Estado de región activa / home Port cacheado`.

**Relaciones y etiquetas:**

- Flechas sólidas `Productores` → `Bus outbound R1` y `Productores` → `Bus outbound R2`.
- `Bus outbound R1` → `Bus inbound R1`: línea sólida `regla cross-account`.
- `Bus outbound R2` → `Bus inbound R2`: línea sólida `regla cross-account`.
- `Bus outbound R1` → `Bus inbound R2`: línea sólida `cross-region: a definir`.
- `Bus outbound R2` → `Bus inbound R1`: línea punteada `cross-region: a definir` (estilo distinto de la anterior).
- `Bus inbound R1` → `Consumidor home = us-east-1` (flecha sólida).
- `Bus inbound R2` → `Consumidor standby` (flecha sólida).
- Líneas punteadas `consulta` desde el hexágono `Estado de región activa / home Port cacheado` hacia: `Productores` de us-east-1, `Productores` de us-east-2, `Consumidor home = us-east-1` y `Consumidor standby`.
- No hay leyenda que defina líneas sólidas vs. punteadas ni colores; los cilindros no rotulan explícitamente el servicio de mensajería.

### Contraste texto ↔ diagrama

- **El diagrama aporta lo que el texto no dice**: dos cuentas AWS separadas (productora/consumidora), buses outbound/inbound por región con reglas cross-account, un consumidor home en us-east-1 y uno standby en us-east-2 (un solo home activo), un Port cacheado consultado por productores y consumidores, y enlaces cross-region asimétricos en el dibujo (R1→R2 sólido, R2→R1 punteado, ambos "a definir", sin leyenda).
- **El texto aporta lo que el diagrama no muestra**: volumen (700k/día, ~8 TPS), escenarios 100/0, 90/10 y failover, requisitos de no pérdida/orden/idempotencia, RPO/RTO, Outbox+CDC, DynamoDB Global Tables, DLQ/Archive/Replay, Schema Registry, observabilidad, DX y rollout. También describe la Opción A como "sin switch de publicación" con consumidores activos en ambas regiones, mientras el diagrama muestra productores consultando el Port y un solo consumidor home/standby (más cercano a B/C o híbrido).
- **No está en el diagrama**: Outbox/CDC, DLQ, Archive, Schema Registry, tablas globales, observabilidad ni la proporción 90/10.

### Interpretación propuesta (no es transcripción)

- El diagrama describe una topología de referencia con cuentas AWS separadas, buses de salida/entrada por región y entrega intra-región cross-account; el tráfico cross-region queda explícitamente "a definir".
- El hexágono representa un estado compartido de región activa y home por dominio, expuesto como Port cacheado; productores y consumidores lo consultarían según la opción (ver ambigüedad-rol-port).
- La línea punteada de una de las flechas cross-region se interpreta como pendiente de definición, no como ausencia de flujo (ver ambiguedad-replicacion-asimetrica).

### Ambigüedades del diagrama

- Servicio concreto detrás de cada cilindro (se infiere EventBridge por el texto, no está rotulado).
- Estilo sólido vs. punteado de las dos flechas `cross-region: a definir` sin leyenda.
- Si el `Estado de región activa / home Port cacheado` es único global, regional o replicado, quién lo actualiza y con qué TTL.
- No muestra el flujo de replicación dentro de una misma cuenta ni dónde viven los datos de negocio.

## Análisis de intake — hechos, ambigüedades y omisiones

<!-- Elaborado con el subagente intake-analyst (read-only, sin red) a partir del texto completo y la lectura del diagrama; el agente principal validó contra la fuente y dejó los precios/capacidades AWS como no verificados / a consultar documentación oficial. Los defaults son supuestos de trabajo, no recomendaciones; cuando favorecen una opción se indica. -->

| ID | Tema | Tipo | Fuente | Valor propuesto / rango | Justificación costo-beneficio | Impacto | Opciones afectadas | Disparador | Destino (A# / pregunta) |
|---|---|---|---|---|---|---|---|---|---|
| hecho-tres-estados | Tres estados operativos: Normal 100/0, Canary 90/10, Failover a us-east-2 sin pérdida en tránsito ni corrupción de estado | Hecho | p1 §1, §3 | — | — | — | — | — | E1, E5, E6, E7 |
| hecho-volumen-base | ~700.000 eventos/día, ~8 TPS promedio, volumen moderado/bajo para costo en EventBridge | Hecho | p1 §1 | — | — | — | — | — | E2 |
| hecho-opciones-ejemplo | Enfoques A (dual publish), B (active routing / Global Endpoints + Route 53 ARC), C (publicación local + replicación + ownership, Outbox+CDC en dominios críticos); el texto dice "por ejemplo" | Hecho | p1 §3 | — | — | — | — | — | E8, E9, E10, A9 |
| hecho-requisitos-entrega | Sin pérdida, sin duplicados desordenados, desacople de topología; idempotencia de recepción vs. efecto; orden por versión/timestamp; limitación de Global Tables async | Hecho | p1 §1; p2 §4.2 | — | — | — | — | — | E3, E12 |
| hecho-canary-home | En Canary 90/10, 90% de eventos originados en productores us-east-1 y 10% en us-east-2; consumidor principal con home en us-east-1 | Hecho | p1 §3 | — | — | — | — | — | E6 |
| hecho-gobernanza-dx | Se exige observabilidad cross-region, DLQ/Archive/Replay, Schema Registry/retrocompatibilidad, SDK/plantillas y migración sin interrumpir Pagos | Hecho | p2 §4.3–4.4 | — | — | — | — | — | E13, E14 |
| hecho-diagrama-cuentas | Diagrama: 2 cuentas, buses outbound/inbound por región, regla cross-account, consumidor home/standby, Port consultado por productores y consumidores | Hecho | p1 diagrama | — | — | — | — | — | E15 |
| ambiguedad-bus-central | "Bus central" (texto) vs. buses outbound/inbound por cuenta (diagrama) | Ambigüedad | p1 §3; p1 diagrama | Federado por cuenta: outbound productor → regla cross-account → inbound consumidor en cada región; "central" = bus de la región activa. Rango: federado multi-cuenta (recomendado) a hub central en cuenta plataforma | Federado sigue el diagrama y evita crear una cuenta hub (menor gobierno) a costa de reglas cross-account por par; hub central simplifica contratos y observabilidad pero concentra riesgo y obliga a migrar buses. Reversible migrando reglas. No favorece claramente a A/B/C. | Alto | A, B, C, híbrido | Si la landing zone obliga un hub central de eventos o si el diagrama es solo ilustrativo | A18 / Pregunta (Top 5 #4) |
| ambiguedad-rol-port | Quién consulta el Port y qué decide: ¿publicación, ownership de consumo o ambos? | Ambigüedad | p1 diagrama; p1 §3 | Contrato neutral del Port: active_region, home por dominio, epoch/version, TTL 5–30 s; cada opción usa el subconjunto que necesite. Rango: solo consumidores a contrato para ambos | Definir el contrato antes de la opción evita descartar alternativas por un detalle del dibujo. Implementarlo es barato (parámetro versionado + caché). Asumir que productores leen el Port implica switch de publicación y sesga hacia B/C, descartando A; asumir solo consumidores sesga hacia C. Reversible. | Alto | A, B, C | Si el autor confirma que los productores deben consultar el Port para publicar | A1 / Pregunta |
| ambiguedad-canary | Canary 90/10: ¿ventana de despliegue o estado estable? ¿Split por región productora o porcentaje por evento? | Ambigüedad | p1 §1, §3 | Ventana temporal de despliegue, split por región productora (no porcentaje por evento), duración acotada al deploy. Rango: horas de deploy (recomendado) a estado permanente | Si es transitorio, montar ruteo/replicación cross-region permanente puede sobredimensionar costo; si es permanente, el balance de costo cambia. El default transitorio es el más barato y reversible, pero favorece B/C (publicación local con Canary acotado) frente a A. Marcado. | Alto | A, B, C | Si Canary se usa como estado operativo continuo o para A/B testing de tenants | A2 / Pregunta (Top 5 #2) |
| ambiguedad-standby-descarta | En C, el consumidor standby "hace ack o descarta si no es home" | Ambigüedad | p1 §3 (C) | El standby no descarta ni hace ack destructivo de eventos no procesados; no consume o deja eventos en retención/replay; solo descarta si existe copia confirmada en home. Rango: no consumir (recomendado) a ack inmediato | Ack inmediato es barato pero arriesga pérdida si el home cae durante Canary/Failover. No consumir evita pérdida a cambio de posible backlog y reproceso (cubierto por idempotencia). Asumir esto tensiona la Opción C tal como está escrita (sesgo contra C). Reversible si hay Archive/Replay. | Alto | C (principal), híbrido | Si EventBridge no retiene lo suficiente o si el standby debe vaciar backlog para evitar throttling | A3 / Pregunta |
| ambiguedad-idempotencia-global-tables | Almacén de idempotencia/efecto con DynamoDB Global Tables multi-escritor | Ambigüedad | p2 §4.2 | Escritura condicional en una única región home por agregado (p. ej. payment_id); Global Tables solo para lecturas o réplicas no conflictivas. Rango: single-writer por agregado (recomendado) a multi-writer con resolución de conflictos | Single-writer evita conflictos last-writer-wins de réplica async y simplifica la deduplicación; cuesta enrutar al home y resolver el failover del home. Multi-writer habilita A, pero exige resolución de conflictos y pruebas de carrera (mayor costo/complejidad). El default favorece B/C sobre A; marcado. Reversible si se define la clave de agregado. | Alto | A, B, C | Si el negocio exige escritura activa en ambas regiones para el mismo agregado o RPO=0 | A4 / Pregunta |
| ambiguedad-orden-alcance | "Sin duplicados desordenados": ¿orden global o por clave? | Ambigüedad | p1 §1; p2 §4.2 | At-least-once + idempotencia por event_id/clave de negocio; orden solo por agregado con version/occurred_at; no orden global. Rango: sin orden a orden global | Orden global multi-región es caro y complejo (partición única o coordinación) y no está exigido explícitamente; por agregado cubre el estado de pagos con versiones. No favorece una topología en particular, pero exige clave de partición estable. Reversible. | Alto | A, B, C | Si Pagos exige orden estricto entre agregados o entre tipos de evento | A5 / Pregunta |
| ambiguedad-rpo-rto | No hay target de negocio; se pide "estimar" RPO/RTO por enfoque | Ambigüedad | p1 §2; p2 §4.2 | Supuesto de trabajo para comparar: RPO ≤ 5 min y RTO ≤ 15 min. Rango: RPO 0–15 min; RTO 5–60 min. No presentar como compromiso | RPO=0 exige sincronía o dual publish (más costo y acoplamiento); RPO de minutos habilita réplica async y es más barato. Cualquier default distinto de 0 favorece B/C; marcado. Un RTO de 15 min asume detección + conmutación manual; uno menor exige automatización (ARC/health checks) con costo fijo y más complejidad. | Alto | A, B, C | Si negocio/regulación exige RPO=0 o RTO < 5 min, o si tolera horas | A6 / Pregunta (Top 5 #1) |
| ambiguedad-failover-gatillo | Disparador de failover, degradado vs. caído, quién decide y cómo se hace failback | Ambigüedad | p1 §3; p2 §4.2 | Failover manual con runbook y señales de salud; failback planificado. Rango: manual (recomendado) a automático con ARC/Route 53 | Manual es más barato y auditable, pero depende de on-call y alarga el RTO; automático reduce RTO pero suma costo fijo y riesgo de split-brain/falsos positivos. Neutral entre topologías. Reversible por fases. | Alto | A, B, C (mayor en B con ARC) | Si el RTO objetivo es < 15 min o hay requisito de failover automático | A7 / Pregunta |
| ambiguedad-replicacion-asimetrica | Diagrama: R1→R2 sólido, R2→R1 punteado, ambos "a definir", sin leyenda | Ambigüedad | p1 diagrama | Replicación bidireccional para habilitar failover y failback; la línea punteada se interpreta como pendiente de definición, no como flujo ausente. Rango: solo R1→R2 a bidireccional activo/pasivo | Bidireccional evita rediseñar al hacer failback, pero duplica entregas de bus (2x) y costo variable. Unidireccional es más barato y simple, pero deja el retorno sin resolver o dependiente de reproceso. No favorece A/B/C; sí afecta el costo de C. | Medio | B, C, híbrido | Si el diseño busca DR unidireccional con reconstrucción de R1 al recuperar | A8 / Pregunta |
| ambiguedad-catalogo-opciones | Las opciones A/B/C son "por ejemplo": ¿menú cerrado o lentes de comparación? | Ambigüedad | p1 §3 | Tratar A/B/C como lentes y permitir híbridos; incluir el status quo como referencia. Rango: solo A/B/C a abierto con híbridos | Un menú abierto evita forzar una opción subóptima y permite combinar patrones, a costa de más trabajo de evaluación. Un menú cerrado simplifica la matriz, pero puede omitir soluciones válidas. No afecta costo de infraestructura. | Medio | A, B, C, híbrido | Si el comité exige comparar exactamente tres opciones cerradas | A9 / Pregunta breve |
| omision-pico-crecimiento | Sin pico diario/semanal, estacionalidad ni crecimiento por nuevos squads | Omisión | p1 §1 (solo 700k/día) | Base 700k/día de Pagos; mes de 30 días; pico 3x para dimensionar (rango 1x–10x; estrés 5x); crecimiento 2x en 12 meses (rango 1x–5x) | A 8 TPS promedio, los picos no cambian el costo variable por evento, pero dimensionan límites, consumidores y pruebas de failover. Sobreasumir 10x no encarece serverless, pero puede sobredimensionar componentes fijos. Reversible al medir. No favorece opción. | Medio | A, B, C, dimensionamiento y costos | Si Pagos tiene picos >5x, estacionalidad fuerte, o si el volumen incluye más squads | A10 / Pregunta |
| omision-estado-actual-pagos | Arquitectura actual de Pagos: región única, Outbox/CDC existente, motor de datos | Omisión | p1 §1, §3; p2 §4.4 | Pagos hoy single-region us-east-1, EventBridge con PutEvents directo desde la aplicación, sin Outbox; migración en paralelo con dual-run. Rango: sin outbox (peor caso, recomendado) a outbox ya existente | Si ya existe Outbox, C es más barata; si no, implementarlo agrega costo y tiempo. Asumir "sin Outbox" evita subestimar el esfuerzo de C y de la migración, pero puede sobredimensionar el plan si ya existe. Sesgo contra C (mayor esfuerzo asumido); marcado. Reversible con relevamiento. | Alto | C, híbrido, plan de rollout | Si Pagos ya publica vía Outbox/CDC o ya corre parcialmente en multi-región | A11 / Pregunta (Top 5 #5) |
| omision-carga-contrato | Tamaño y formato de evento, batching, cantidad de productores/consumidores | Omisión | p1–p2 §4.3–4.4 | JSON ≤ 64 KB por evento (rango 1–256 KB; límite de servicio a verificar en documentación oficial), un evento por entrada de PutEvents, contratos versionados; cantidad de squads no se asume | El payload impacta transferencia cross-region y almacenamiento/Archive; el batching reduce llamadas, pero complica idempotencia y orden por evento. Asumir eventos chicos da un piso de costo de datos; si fueran de ~256 KB, el transfer deja de ser despreciable. Neutral entre opciones. | Medio | A (doble envío), B/C (transferencia/réplica), costos | Si el tamaño promedio supera ~64 KB o hay adjuntos/binarios | A12 / Pregunta |
| omision-presupuesto | Sin techo de costo mensual ni dueño FinOps | Omisión | p1 §2 (menciona costos sin cifras) | Comparar run-rate relativo; sin techo definido; cuantificar aparte componentes fijos multi-región (buses, réplicas, endpoints globales/ARC, tablas globales, Outbox) y variables (eventos, transferencia, escrituras). Rango: sin techo a techo explícito | A 21M eventos/mes el costo variable de EventBridge es acotado (precio oficial no verificado); el riesgo está en componentes fijos que se pagan aun con poco tráfico. Asumir que "lo variable no mueve la aguja" evita optimizar prematuramente el precio por evento, pero puede favorecer soluciones con menos componentes fijos; marcado. | Medio | A, B, C, costos | Si FinOps exige techo o si el volumen crece >10x | A13 / Pregunta |
| omision-replay-retencion | Retención de DLQ/Archive, ventana de replay y dueño del reproceso | Omisión | p2 §4.3 (pide diseñarlo, sin valores) | DLQ por consumidor con retención 14 días; Archive 30 días; replay idempotente con runbook y dueño por consumidor. Rango: DLQ 7–90 días; Archive 7–90 días | Retención corta abarata almacenamiento, pero impide recuperar caídas largas o errores de lógica; retención larga cuesta poco a este volumen, pero agrega governance. Default pragmático cubre un incidente típico sin sobredimensionar. No favorece A/B/C; habilita recuperación en todas. | Medio | A, B, C (RPO efectivo) | Si el negocio exige reproceso >30 días o hay normativa de retención | A14 / Pregunta |
| omision-gobernanza-contratos | Formato de esquema, registro, política de compatibilidad y ownership | Omisión | p2 §4.3 | EventBridge Schema Registry, JSON Schema, compatibilidad backward (cambios aditivos), schema_version en metadata, dueño del contrato = dominio productor. Rango: sin registry a registry nativo (recomendado) o registry externo | El registry nativo es de bajo costo y suficiente para pocos dominios; un registry externo solo se justifica si ya existe estándar corporativo. Asumir nativo evita introducir herramientas nuevas; no cambia topología. Reversible. | Medio | A, B, C (DX y validación) | Si la organización ya tiene registry estándar o exige Avro/Protobuf | A15 / Pregunta |
| omision-seguridad-cifrado | Políticas de bus cross-account, cifrado KMS y PII en eventos de pagos | Omisión | p1 diagrama (cross-account); p1 §1 | Bus policies y reglas de mínimo privilegio; cifrado en reposo con KMS (claves multi-región si el servicio lo soporta; a verificar); no loguear PII en metadata. Rango: cifrado gestionado por AWS a KMS multi-región (recomendado) | KMS agrega costo por clave/llamada y complejidad cross-region, pero Pagos probablemente maneja datos sensibles; omitirlo puede bloquear auditoría. Default conservador; si se confirma ausencia de PII, se puede simplificar. No favorece A/B/C. | Medio | A, B, C (cumplimiento) | Si hay requisito regulatorio/PCI o si los eventos contienen datos de tarjeta/PII | A16 / Pregunta |
| omision-equipos-conway | Número y madurez de squads, capacidad de plataforma y ownership operativo | Omisión | p1 §2; p2 §4.4 | Un equipo de plataforma dueño de buses/Port/SDK y squads dueños de contratos y consumidores; rollout squad-by-squad; no se asume headcount. Rango: 1 plataforma + N squads (recomendado) a squad autónomo por dominio | Define si la abstracción (SDK/plantillas) es imprescindible o alcanza documentación; asumir plataforma centralizada justifica invertir en DX, pero puede sobredimensionar si hay pocos squads. Neutral entre A/B/C; afecta plan de adopción. | Medio | DX, rollout; no topología | Si hay >10 squads o equipos sin capacidad de operar multi-región | A17 / Pregunta |

## Cifras derivadas

| Variable | Cálculo | Valor | Supuesto / Fuente |
|---|---|---|---|
| Días por mes | Convención | 30 días | Supuesto |
| Eventos por mes | 700.000 × 30 | 21.000.000 eventos/mes | E2 + supuesto mes de 30 días |
| Eventos por año | 21.000.000 × 12 | 252.000.000 eventos/año | Derivado |
| TPS promedio | 700.000 / 86.400 | 8,10 TPS | E2 (~8 TPS) |
| TPS pico 1x | 8,10 × 1 | 8,10 TPS | Sin pico |
| TPS pico 2x | 8,10 × 2 | 16,20 TPS | Factor de sensibilidad |
| TPS pico 3x | 8,10 × 3 | 24,30 TPS | Supuesto de dimensionamiento |
| TPS pico 5x | 8,10 × 5 | 40,50 TPS | Prueba de estrés |
| TPS pico 10x | 8,10 × 10 | 81,00 TPS | Sensibilidad alta |
| Canary 10% promedio | 8,10 × 0,10 | 0,81 TPS | E6 |
| Canary 10% pico 3x | 24,30 × 0,10 | 2,43 TPS | Derivado |
| Canary 10% pico 5x | 40,50 × 0,10 | 4,05 TPS | Derivado |
| Canary 90% pico 5x | 40,50 × 0,90 | 36,45 TPS | Derivado |
| Publicación A (dual publish) | 700.000 × 2/día; 21M × 2/mes | 1,4M eventos/día; 42M/mes; 16,2 TPS prom.; 81 TPS pico 5x | E8 |
| Duplicados potenciales A | 700.000/día | 700.000/día; 21M/mes | E8 |
| Entregas de bus en C con réplica bidireccional | 21M × 2 | 42M entregas/mes (índice 2,0) | A8 |
| Volumen de datos (1 KB/evento) | 700.000 × 1 KB/día | 0,7 GB/día; 21 GB/mes | A12; rango 1–64 KB/evento → ~21–1.344 GB/mes |
| Transferencia cross-region en B (Canary 10%) | 21 GB/mes × 0,10 | 2,1 GB/mes | A12; rango ~2,1–134 GB/mes (1–64 KB) |
| Índice de costo variable EventBridge | Base 1,0 = 21M eventos/mes | A: 2,0 en publicación; B: 1,0; C: 2,0 en buses (local + réplica) | Precio por millón no verificado / a consultar documentación oficial; no incluye consumo, Archive, DLQ ni transferencia |
| Costo variable EventBridge mensual | (eventos_mes / 1.000.000) × P_EB | 21 × P_EB (base), 42 × P_EB (A dual / C con réplica) | P_EB = USD por millón no verificado / a consultar documentación oficial |
| Costo fijo multi-región | Componentes fijos: buses duplicados, réplicas, Port/ARC, tablas globales, Outbox/CDC | No cuantificable sin pricing oficial | No verificado / a consultar documentación oficial |
| Escrituras de idempotencia | 1 por evento recibido | 21M/mes (A: hasta 42M intentos) | Precio DynamoDB a consultar documentación oficial |
| Costo relativo total | Variable + fijo | No determinable; hipótesis: a 21M eventos/mes el fijo domina | Hipótesis a validar con pricing oficial; no decide entre opciones por sí sola |

## Top 5 preguntas que más cambian la decisión

1. ¿Cuál es el RPO/RTO objetivo del negocio y es RPO=0 un requisito obligatorio? (Define si la sincronía o el dual publish son exigibles, o si la réplica asíncrona es aceptable; también el costo de automatizar el failover.)
2. ¿El Canary 90/10 es una ventana transitoria de despliegue o un estado operativo permanente, y se asigna por región productora o por evento? (Cambia si conviene ruteo cross-region temporal o publicación local permanente.)
3. ¿Qué representa y quién consulta el Port, y qué debe hacer el consumidor standby: no consumir/retener, o hacer ack/descartar? (Determina si la Opción C es viable sin pérdida y si la Opción A requiere switch de publicación.)
4. ¿El modelo de buses es federado por cuenta (outbound/inbound, como el diagrama) o un hub central, y la replicación es bidireccional o asimétrica? (Habilita o invalida el diseño cross-account, el failback y el costo de 2x entregas.)
5. ¿Cuál es el estado actual real de Pagos: región única, PutEvents directo vs. Outbox/CDC, motor de datos, picos y crecimiento? (Determina el esfuerzo real de C y el plan de migración sin interrumpir la operación.)

## Resumen de lo no resuelto

Quedan sin resolver los parámetros que más condicionan la comparación: RPO/RTO de negocio, naturaleza y duración del Canary, semántica del Port y del consumidor standby, y modelo de cuentas/buses con dirección de replicación. También falta el estado actual de Pagos y el dimensionamiento de picos/crecimiento. Los costos y capacidades de servicios AWS (EventBridge, ARC, Global Tables, transferencia, KMS) quedan no verificados / a consultar documentación oficial; los defaults propuestos son reversibles y tienen marcado su sesgo cuando aplica.

## Preguntas abiertas / ambigüedades

1. **RPO/RTO de negocio**: ¿cuál es el objetivo y es RPO=0 obligatorio? *Hipótesis de trabajo: A6 (RPO ≤ 5 min / RTO ≤ 15 min como supuesto de comparación, no compromiso).*
2. **Canary 90/10**: ¿ventana transitoria o estado permanente, y se asigna por región productora o por evento? *Hipótesis: A2 (ventana temporal por región productora; marcado favorece B/C).*
3. **Port y standby**: ¿quién consulta el Port y qué decide; el standby no consume/retiene o hace ack/descarta? *Hipótesis: A1 y A3.*
4. **Modelo de buses y replicación**: ¿federado por cuenta como el diagrama o hub central; replicación bidireccional o asimétrica? *Hipótesis: A18 (federado) y A8 (bidireccional activo/pasivo).*
5. **Estado actual de Pagos**: ¿región única, PutEvents directo vs. Outbox/CDC, motor de datos, picos y crecimiento? *Hipótesis: A11 (sin Outbox, peor caso), A10 (pico 3x, crecimiento 2x).*
6. **Persistencia y consistencia**: ¿DynamoDB o RDS/Aurora? ¿Se requiere strong consistency multi-región? *Hipótesis: A4 (single-writer por agregado; Global Tables para lectura/réplica).*
7. **Ordenamiento**: ¿orden global o por agregado/clave? *Hipótesis: A5 (at-least-once, idempotencia, orden por agregado con versión).*
8. **Failover**: ¿manual o automático; quién decide y cómo se hace failback? *Hipótesis: A7 (manual con runbook; failback planificado).*
9. **Seguridad/cumplimiento**: ¿hay PII/datos de tarjeta, requisitos PCI o KMS multi-región? *Hipótesis: A16 (default conservador con KMS y mínimo privilegio).*
10. **Equipos y presupuesto**: ¿headcount/madurez de squads y techo de costo? *Hipótesis: A17 (equipo plataforma + squads) y A13 (comparar run-rate relativo sin techo).*

## Fuente

- Documento: `intake/Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región).pdf` (4 páginas)
- Hash SHA-256: `6893bcde9500f91a9d5cc8655815245ff6ac04d4e511d9e96461304bc99d6c1c`
- Fecha de lectura: 2026-12-15
