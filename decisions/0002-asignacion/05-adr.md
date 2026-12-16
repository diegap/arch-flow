---
id: "0002"
title: "Comunicación asíncrona multi-región con EventBridge para Pagos"
status: accepted
date: 2026-12-16
deciders: [diego.perez]
systems: [pagos-multiregion]
supersedes: []
superseded_by: []
---

# ADR-0002: Comunicación asíncrona multi-región con EventBridge para Pagos

## Contexto y problema

El negocio de pagos mueve aproximadamente 700.000 eventos diarios (~8 TPS promedio) sobre Amazon EventBridge y servicios serverless/distribuidos (E2). La operación debe comportarse de forma predecible en Normal 100/0 en us-east-1 (E5), Canary 90/10 con 90% de eventos originados en productores de us-east-1 y 10% en us-east-2 y consumidor principal con home en us-east-1 (E6), y Failover regional hacia us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado (E7). El objetivo de Tech Solutions es diseñar la plataforma y los patrones cross de publicación, replicación y consumo para que Producers y Consumers operen en esos estados sin procesar duplicados desordenados y sin acoplar la lógica de negocio a la topología (E3).

El dossier `0002-asignacion` re-ejecutó el intake con el flujo reforzado: análisis `intake-analyst` con hechos, ambigüedades y omisiones, defaults costo/beneficio marcando sesgos (A1–A18), y 5 opciones exploradas en paralelo (A status quo, B Dual Publish, C Active Routing, D Cell/Home, E Híbrido) con 32 supuestos adicionales (A19–A50) y A51 sobre definición de RPO 0 por nivel. La fuente no asigna IDs de requisito explícitos; el brief los reconstruyó como R1–R20 preservando las referencias de sección, escenario y opción.

La decisión se necesita ahora porque la matriz ponderada y el challenge independiente muestran un liderazgo estrecho y condicional: **C (Active Routing / Global Endpoints) obtiene 3.60** frente a **E (Híbrido) 3.55**, D 3.20, B 2.95 y A 2.15. Las sensibilidades muestran que el liderazgo se invierte si el RPO 0 es obligatorio, si el Canary es permanente/por evento, si existe replicación nativa gestionada o si se valora más la DX de D/E; además, la opción líder depende críticamente de supuestos abiertos y PoCs.

## Conductores de decisión y trazabilidad

| Requisito / conductor | Evidencia | Cómo lo aborda la opción elegida (C) |
|---|---|---|
| R1 — Operación multi-región Active/Active y Active/Standby en us-east-1 y us-east-2, HA, resiliencia y Canary 90/10 | E1, E15, A1, A18 | Dos regiones y buses federados por cuenta; procesamiento single-active/home por dominio con conmutación explícita y standby templado en us-east-2. |
| R2 — Pagos ~700.000 eventos/día (~8 TPS) sobre EventBridge y serverless/distribuido | E2, A10, A12, A40, A42 | Enrutamiento activo evita procesar el 100% en ambas regiones en Normal; costo relativo a validar con precios y tamaño real de evento. |
| R3 — Patrones cross sin perder eventos, sin duplicados desordenados y sin acoplar lógica a topología | E3, E9, A1, A4, A5 | Bus lógico/SDK oculta la topología; single-writer/idempotencia/orden por agregado; durabilidad de aceptados requiere A34. |
| R4 — Evaluación comparativa y arquitectura objetivo ante Head de Tecnología y referentes | E4, E11 | Este ADR, la matriz `03-tradeoff.json` y el challenge `04-challenge/round-1.md` documentan la comparación y la propuesta. |
| R5 — Trade-offs, idempotencia/orden, gobernanza, costos, failover con RPO/RTO, descubrimiento de servicios, observabilidad y rollout | E5, E11-E14, A6, A14, A15, A17 | Criterios C1–C6, challenge, rúbrica, Schema Registry, DLQ/Archive/Replay, métricas de lease/epoch/lag y migración por cohortes. |
| R6 — Estado Normal 100/0 | E5 | Región activa us-east-1; productores publican localmente; consumidor home procesa; sin salto cross-region de negocio. |
| R7 — Estado Canary 90/10 con home del consumidor principal en us-east-1 | E6, E9, E15, A2, A33, A35 | Productores de us-east-2 publican cross-region hacia us-east-1 (vínculo E15 a implementar) o se mueve home por dominio/partición; el consumidor home sigue en us-east-1. |
| R8 — Failover regional sin pérdida de eventos en tránsito ni corrupción de estado | E7, E16, A6, A7, A34, A38 | Runbook manual con epoch nuevo, promoción de us-east-2, fencing y durabilidad de eventos aceptados (replicación/Outbox replicado/Archive) para evitar eventos varados. |
| R9 — Evaluar Opción A de la fuente (Dual Publish; hoja B) | E8, `02-options/b-dual-publish.md`, matriz B=2.95 | Evaluada; no seleccionada por doble escritura no atómica, costo 2x, dedupe/fencing en cada consumidor y Canary que no prueba al consumidor us-east-2. |
| R10 — Evaluar Opción B de la fuente (Active Routing / Global Endpoints; hoja C) | E9, `02-options/c-active-routing-global-endpoints.md`, matriz C=3.60 | Seleccionada como arquitectura objetivo propuesta, con configuración híbrida de routing y requisito de durabilidad de aceptados. |
| R11 — Evaluar Opción C de la fuente (Cell/Home; hoja D) | E10, `02-options/d-cell-home.md`, matriz D=3.20 | Evaluada; no seleccionada por complejidad operativa, costo de transferencia/retención, carga cognitiva y migración del camino de escritura de Pagos; queda como evolución condicionada. |
| R12 — 4.1 Evaluación de opciones, trade-offs, modos de falla, servicios/patrones y consistencia | E11, `02-options/`, `03-tradeoff.json`, `04-challenge/round-1.md` | Cinco hojas con steelman/objeciones, matriz de 30 scores, 13 sensibilidades y challenge adversarial. |
| R13 — 4.1 Decisión arquitectónica y estrategia evolutiva justificada por complejidad, costos, RPO y RTO | E11, E12, E14 | C como objetivo incremental con evolución a Cell/Home; decisión condicionada a PoCs y sensibilidades. |
| R14 — 4.2 Outbox + CDC en AWS (DynamoDB Streams / RDS + EventBridge Pipes) y problema que resuelve | E12, A11, A43 | C adopta Outbox+CDC en dominios críticos como mecanismo de durabilidad de aceptados; para Pagos actual sin Outbox, migración gradual (A43). |
| R15 — 4.2 Idempotencia real, Global Tables y orden fuera de secuencia con versiones/timestamp | E12, A4, A5, A25, A28, A29 | Dedupe por `event_id`/`payment_id#version`, versión por agregado, single-writer por agregado con escritura condicional/fencing; Global Tables para réplica/lectura. |
| R16 — 4.2 Split-brain, lag de replicación y RPO/RTO en la ventana de conmutación | E12, A6, A7, A25, A34, A37, A38, A51 | Época monotónica y fencing, TTL 5–30 s, lag medido, runbook y standby templado; definición de RPO 0 por nivel pendiente (A51). |
| R17 — 4.3 Metadata de trazabilidad (correlation_id, source_region, sequence_number, schema_version) y replication lag | E13, A27 | Envelope propuesto con `event_id`, `payment_id`/`aggregate_id`, versión, origen, epoch, `schema_version` y correlación; métricas de lag/lease/epoch. |
| R18 — 4.3 DLQ, EventBridge Archives, Replay, Game Days y Schema Registry/retrocompatibilidad | E13, A14, A15 | DLQ 14d/Archive 30d/replay idempotente, Schema Registry backward, Game Days de failover/failback y pruebas de epoch vencido. |
| R19 — 4.4 Abstracción/DX vía SDK/middleware/Terraform/CDK para adopción squad-by-squad | E14, A1, A17 | SDK/plantillas encapsulan bus lógico, endpoint, reintentos, epoch, idempotencia y validación; adopción por cohortes/squads. |
| R20 — 4.4 Rollout y migración progresiva sin interrumpir la operación actual de Pagos | E14, A9, A11, A43 | Fases: contratos/idempotencia → SDK/Port en observación → misma región us-east-1 → Canary → durabilidad de aceptados → Game Days; rollback por cohorte. |

## Opciones consideradas

- **A — Status quo endurecido** (`02-options/a-status-quo.md`, `is_status_quo: true`): **Steelman**: es proporcional al volumen (~8 TPS, costo moderado/bajo; E2); ataca fallas frecuentes sin nueva superficie (Outbox local, idempotencia, DLQ/Archive/Replay, Schema Registry, observabilidad); minimiza riesgo de migración, preserva opcionalidad con us-east-2 pasivo y evita resolver un requisito no confirmado. **Por qué no se elige**: incumple por diseño Canary 90/10 cross-region y failover sin pérdida; toda su competitividad depende de A19–A21 sin evidencia; el acoplamiento a us-east-1 contradice E3; el «endurecido» no es el estado actual y su inversión local no elimina la brecha multi-región. Matriz: 2.15.
- **B — Dual Publish** (`02-options/b-dual-publish.md`, Opción A de la fuente R9/E8): **Steelman**: el evento existe en ambas regiones antes de la falla, sin switch de publicación, con región pasiva caliente y validación en sombra; encaja con at-least-once + dedupe + versión + single-writer. **Por qué no se elige**: la escritura dual no es atómica (RPO 0 condicional y puede ser falso), el switch se mueve al consumo como split-brain con TTL/lease/fencing no validado, duplica costo y operación 2x todo el tiempo, el Canary no prueba al consumidor us-east-2 y no resuelve la caída de productores. Matriz: 2.95.
- **C — Active Routing / Global Endpoints** (`02-options/c-active-routing-global-endpoints.md`, Opción B de la fuente R10/E9): **Steelman**: un solo hogar activo elimina concurrencia de escritores; camino caliente local en Normal; failover comprensible con runbook, epoch y standby templado; encaja con el Canary 90/10 vía publicación cross-region del 10% desde us-east-2; explota la escala moderada y ofrece DX/evolución defendibles. **Por qué se elige**: obtiene el mayor ponderado (3.60), con la arquitectura más simple que cubre los tres estados si se agrega durabilidad de aceptados (A34) y se valida ARC/Port (A35); su brecha sobre E es mínima y condicional. Matriz: 3.60.
- **D — Cell / Home-based** (`02-options/d-cell-home.md`, Opción C de la fuente R11/E10): **Steelman**: publicación local sin llamada cross-region en el camino crítico, Outbox+CDC elimina escritura dual, ownership explícito vía Port, standby que retiene sin descarte destructivo, buena evolución a ownership por clave. **Por qué no se elige**: complejidad desproporcionada para ~8 TPS, costo recurrente de transferencia/retención (hasta ~1,34 TB/mes por copia si evento de 64 KB), mayor carga cognitiva y riesgo de tocar la transacción de escritura de Pagos (A43); su ventaja depende de condiciones no validadas. Matriz: 3.20.
- **E — Híbrido: Active Routing + Outbox durable + replicación del bus activo al pasivo** (`02-options/e-hybrid.md`): **Steelman**: cierra simultáneamente los dos huecos conocidos (eventos varados de C y tensión del standby de D), combina Outbox durable con ACK graduado Nivel 1/2, réplica activo→pasivo sin bucles, standby sombra, probes y switchovers; es camino incremental a Cell/Home y defensa en profundidad réplica + Archive. **Por qué no se elige**: queda a solo 0.05 de C pero exige tres planos coordinados, un replicador propio probable (A49), más supuestos críticos abiertos (A25/A37/A39/A44/A48/A49/A50) y mayor complejidad operativa; su ventaja aparece si el RPO 0 es obligatorio, el Canary es permanente, hay replicación nativa o se valora más la DX/evolución. Es la alternativa directa y la evolución natural si cambian A6/A2/A17/A49. Matriz: 3.55.

## Decisión

Se propone adoptar como arquitectura objetivo para la comunicación asíncrona multi-región de Pagos la **Opción C — Active Routing / Global Endpoints** (Opción B de la fuente, R10/E9), en una configuración de referencia que combine:

- **Enrutamiento:** EventBridge Global Endpoints + Route 53 ARC para el failover regional y un **Port/SDK con contrato lógico** (`active_region`, `home` por dominio, `epoch/version`, TTL 5–30 s) para bus lógico, Canary y fencing; validar en PoC si ARC cubre partición/home (A35) o si se requiere únicamente Port (variante híbrida).
- **Consumo:** un único consumidor activo/home por dominio (single-writer por agregado con versionado/dedupe/escritura condicional y fencing por epoch; A25); consumidor standby templado en us-east-2 que **retiene/valida sin descarte destructivo** (A3/A30, desviación explícita de la letra de E10 sujeta a acuerdo del sponsor).
- **Durabilidad de aceptados:** para cumplir E7 en lectura de no pérdida, la opción incluye como requisito de implementación la replicación de eventos aceptados en la región activa hacia la pasiva (o Outbox/CDC replicado / Archive+forwarder con lag acotado y replay idempotente; A34), con Outbox+CDC en dominios críticos como Pagos (R14/A43).
- **Conmutación:** failover manual con runbook, epoch creciente, TTL acotado, failback planificado y Game Days/switchovers programados (A7/A38/A44).
- **Canary:** 90/10 como origen de eventos con el 10% de us-east-2 publicando cross-region hacia us-east-1 (vínculo punteado E15 a implementar) o cambio de home por dominio/partición con consumidor activado; la definición final y validación del consumidor us-east-2 se confirman en PoC (A2/A33/A35).
- **RPO/RTO:** supuesto de comparación RPO ≤ 5 min / RTO ≤ 15 min (A6, no compromiso); SLO candidato de lag de replicación p95 ≤ 1 min y máximo ≤ 5 min a pico 3x (A48) dentro de ese presupuesto. En Fase 1 (C) la confirmación es tras durabilidad local/Outbox y ACK de bus con replicación asíncrona de aceptados; el ACK de replicación generalizado/Nivel 2 y RPO≈0 en efecto/estado corresponden a Fase 2 (E). Definición de RPO 0 por nivel pendiente (A51). Si RPO 0 obligatorio o Canary permanente, revisar hacia E/D.

La decisión fue aceptada mediante el gate `decision_accepted` (diego.perez, 2026-12-16) y queda condicionada a las validaciones, PoCs y disparadores de revisión de este ADR. La diferencia de 0.05 con E no constituye un ganador robusto: se elige C como Fase 1 mínima por simplicidad/costo/DX bajo los pesos confirmados, con E como Fase 2 inmediata en las sensibilidades. **C se adopta como etapa inicial de una arquitectura evolutiva, no como estado final excluyente**.

### Estrategia evolutiva propuesta (roadmap)

La opción elegida no se presenta como una arquitectura definitiva que compita contra las demás, sino como el **primer paso de un camino hacia Cell/Home con ownership particionado por clave**, reutilizando en cada salto los mecanismos ya construidos (SDK/Port, bus lógico, envelope común, idempotencia/versionado por agregado, Outbox+CDC, DLQ/Archive/Replay, observabilidad y Game Days). El enunciado lo habilita explícitamente (R13: arquitectura objetivo **o** plan de evolución por fases; R20: migración progresiva sin interrumpir Pagos; A9: las opciones del documento son lentes y se permiten híbridos).

| Etapa | Qué se implementa | Disparador para pasar a la siguiente | Cimientos que reutiliza |
|---|---|---|---|
| **Fase 0 — Línea base endurecida (A + fundamentos)** | Contratos/Schema Registry, envelope común con `event_id`/`payment_id`/`version`/`origin_region`/`epoch`/`schema_version`/correlación, idempotencia de efecto y versión por agregado, DLQ 14d/Archive 30d/Replay, observabilidad y Game Days; relevamiento de A11/A17/A40/A43 y precio/costo (A42). | Contratos, envelope e idempotencia validados en un dominio piloto; relevamiento de Pagos y presupuesto/Gate de Seguridad cerrados. | Base común para C, E y D; evita trabajo descartable. |
| **Fase 1 — Active Routing / Global Endpoints (C)** | SDK/Port con bus lógico, `active_region`/`home`/`epoch`/TTL; Global Endpoints+ARC o Port para failover; standby templado retenedor/validador básico en us-east-2; **durabilidad de aceptados (A34)** mediante replicación/Outbox replicado/Archive+forwarder con lag medido; Canary 90/10 vía cross-region o cambio de home por dominio/partición (A33/A35); failover manual con runbook (A7). No incluye ACK Nivel 2 generalizado ni consumidor sombra completo. | PoCs de A25/A34/A35/A38/A44 aprobadas; si se exige RPO≈0 en críticos (ACK de replicación/Nivel 2), sombra completa, Canary permanente o más robustez → evaluar Fase 2 (E). | SDK/Port, envelope, Outbox crítico, DLQ/Archive, métricas de lag/epoch; deja la puerta abierta a E y D. |
| **Fase 2 — Híbrido (E)** | Outbox durable con ACK graduado (Nivel 1/2, incluido ACK de replicación en críticos), réplica activo→pasivo sin bucles con lag observable y DLQ de replicación, consumidor sombra con read-model, probes sintéticos continuos y switchovers programados; replicador gestionado o propio según A49. | Si se exige procesamiento local en us-east-2 o Active/Active real por clave (A33/A2/A6) → evaluar Fase 3 (D); si el requisito sigue siendo home único y RPO de minutos, E puede ser estado estable. | Reutiliza todo lo de C y agrega replicación/ACK; convierte a C en un caso particular de E sin reescribir contratos ni lógica de negocio. |
| **Fase 3 — Cell / Home-based (D) con ownership particionado por clave** | Publicación local generalizada, ownership por dominio/clave en el Port (cada pago con home), rebalanceo/fencing por clave (A51), standby retenedor por celda y réplica de estado promovible; capacidad de absorción de una celda. | Requisito confirmado de procesamiento local en us-east-2, Active/Active por clave, residencia o latencia local; PoCs de A39/A41/A44/A45/A46/A51 aprobadas. | Reutiliza Outbox/CDC, home/epoch, replicador, fencing y observabilidad de E; D es el objetivo norte condicionado, no un rediseño desde cero. |

**B (Dual Publish)** se descarta como camino estratégico (duplica publicación y consumo y choca con el modelo de un solo home/ownership por dominio; migrar a E/D obligaría a deshacer la doble escritura). **Variantes no alineadas** (Port propio sin ARC y sin plan de salida, o C sin durabilidad de aceptados) no se adoptan como objetivo. Cada etapa se gobierna con gate humano, criterios de aceptación de PoCs, métricas de salida y rollback; el avance no es automático y requiere confirmar que los disparadores se cumplen. El costo de transición (Fase 1→2 agrega replicación/ACK; Fase 2→3 cambia publicación local y ownership por clave) debe incluirse en el modelo de costo relativo del RFC.

## Consecuencias

### Positivas

- Un solo consumidor activo por dominio reduce conflictos de escritura y simplifica idempotencia, orden por versión y corrupción de estado frente a Dual Publish y Cell/Home con doble actividad.
- En Normal 100/0 no hay salto cross-region de negocio: el camino caliente permanece local en us-east-1 (E5).
- El bus lógico y el SDK/Port desacoplan a los squads de la topología y habilitan Canary y failover sin reescribir lógica de negocio (E3).
- El failover es explícito y operable con runbook, epoch y standby templado; el failover no depende de replicar el bus en el momento del incidente si se implementa A34.
- Reutiliza capacidades conocidas: DLQ/Archive/Replay, Schema Registry, idempotencia/orden por agregado, Game Days.

### Negativas / costos aceptados

- **Complejidad de control plane:** Port/SDK propio (o ARC + Port) crítico con consistencia, salud, auditoría y on-call; la evidencia no confirma que ARC cubra partición/Canary/epoch (A35).
- **Durabilidad de aceptados no incluida en el enrutamiento puro:** para cumplir E7 hay que construir replicación de aceptados/Outbox replicado/Archive+forwarder (A34), lo que agrega costo y operación y acerca C a E.
- **Pie pasivo 24x7:** buses, consumidores standby templados, réplicas de estado y observabilidad en us-east-2 aunque no procesen en Normal (A38).
- **RPO no es cero por defecto:** la replicación es asíncrona; RPO 0 exige ACK de replicación/latencia cross-region; definición pendiente (A51).
- **Costo sin cuantificar:** precios de EventBridge, transferencia, ARC, Global Tables, Archives, KMS y horas-persona siguen sin verificación (A12/A13/A16/A40/A42); el run-rate y el tamaño real de evento pueden cambiar la conclusión.
- **Riesgos de interpretación:** la standby con retención es desviación de E10; el 90/10 puede ser permanente/por evento; el failover puede requerir RPO 0; el estado actual de Pagos (A11) y la capacidad del equipo (A17) son supuestos abiertos.

## Riesgos y mitigaciones

| Riesgo | Señal temprana | Mitigación |
|---|---|---|
| Eventos aceptados varados al fallar la región activa (E7) | Lag de replicación/edad de aceptados no consumidos creciendo; Game Day no cierra conteo | Replicar eventos aceptados/Outbox replicado/Archive+forwarder; replay idempotente y reconciliación por event_id/payment_id (A34). |
| Caché de enrutamiento vencida o partición → dos regiones activas | Publicaciones con epoch vencido; dos regiones aplicando efectos; discrepancias de ledger | TTL corto 5–30 s, epoch monotónico, fencing por epoch en consumidor/almacén (A25), único plano autoritativo, failover manual con enfriamiento (A7). |
| Global Endpoints/ARC no soportan dominio/partición/epoch | PoC falla o requiere Port complementario no presupuestado | Validar en PoC (A35); usar híbrido ARC+Port/SDK; documentar alcance de cada capa. |
| Canary local en us-east-2 sin home/consumidor o vínculo punteado no implementado | Eventos originados en us-east-2 sin consumidor principal; latencias cross-region | Canary cross-region a us-east-1 por defecto; si local, mover home por dominio/partición y activar consumidor o reenviar (A33/A35). |
| Standby templado insuficiente o no probado | Drift de configuración/permisos/esquemas; errores en smoke/probes | Standby templado con réplica de estado, permissions/secrets/schemas al día; Game Days y switchovers programados (A38/A44). |
| Cola FIFO/estado de consumo no transferidos en failover | Reordenamiento, duplicados o bloqueo de cola | Reconstruir/reencolar desde réplica/Archive respetando versión y clave; idempotencia; checkpoint replicado (A36). |
| Global Tables con lag/conflictos en transición | Estado atrasado; doble efecto si ambos escriben | Single-writer por agregado, fencing, condicionales, promover tras catch-up, medir lag (A37). |
| Migración desde PutEvents directo sin Outbox interrumpe Pagos | Latencia de escritura o backlog Outbox; retraso de squads | Rollout por cohortes, modo observación, SDK/plantillas, Outbox+CDC gradual, contratos neutrales y rollback (A11/A43). |
| Costo de transferencia/retención crece con payload real | GB/mes muy superior al supuesto; alertas de presupuesto | Medir tamaño real (A40), cotizar precios oficiales (A42), claim-check para payloads grandes, revisar retención. |
| Seguridad/cumplimiento no definidos | PII/PCI en eventos cross-region; permisos excesivos | Gate de Seguridad con IAM mínimo privilegio, KMS, auditoría, retención y alcance PCI antes de producción (A16). |
| Capacidad insuficiente para operar control plane/Game Days | Sin squads migrados o incidentes por cambios de plataforma | Alcance inicial acotado, automatización, ownership claro (A17), umbrales de pausa con FinOps/Head. |

## Disenso registrado

El challenger independiente (`04-challenge/round-1.md`) señaló: (1) los pesos C1+C2=0.50 ya condicionan el resultado contra A y 0.50 del peso se evalúa sobre supuestos no validados; possível doble conteo C1/C2 y C4/C6; C3 mezcla costo/simplicidad; faltan criterios de seguridad, latencia, lock-in y riesgo de supuestos; (2) A19–A21 relajan E6/E7 sin E; (3) A es un status quo endurecido con costo de adopción parcialmente no cargado; (4) D/E reinterpretan la standby de E10 («ack o descarta» → ack con retención) sin bendición del sponsor; (5) no hay precios/capacidades/mediciones reales; (6) faltan opciones Active/Active por clave y replicación gestionada; (7) colisión de etiquetas fuente↔hoja; (8) RPO 0 por nivel no definido.

Los puntos abiertos quedan en `04-challenge/dissent.md` y `01-evidence.md` (A51, además de A19–A24, A25/A29/A34/A35/A37/A38/A39/A43/A44/A48/A49). No se reabrieron los pesos C1–C6 porque fueron confirmados en `frame_confirmed`; se agregó rúbrica y 13 sensibilidades. La decisión se mantiene C porque bajo los pesos confirmados obtiene 3.60 y es la opción más simple que cubre los tres estados una vez agregada la durabilidad de aceptados, con E a 0.05 como alternativa inmediata. Se reconoce explícitamente que el liderazgo no es robusto: con A6 estricto, A2 permanente, A49 nativo, o C4=4 en D/E, E lidera; con haircut de supuestos o A25/A31 falsos, C se despega. La decisión se toma como propuesta condicionada a PoCs y definiciones del sponsor.

## Disparadores de revisión

- **A6 cambia a RPO 0 obligatorio** o el negocio exige RTO de segundos: revisar hacia E (Híbrido, Nivel 2) o B; C necesitaría replicación síncrona y pierde simplicidad.
- **A2 se confirma como Canary permanente o por evento** o se exige procesamiento local en us-east-2: revisar hacia E/D y el costo de ruta inversa.
- **A49 es falso** (existe replicación cross-region nativa gestionada) o **A35 es falso** (ARC no cubre partición/home/epoch): reevaluar C vs E/D y el costo de Port+ARC.
- **A25/A31 fallan** (fencing por epoch o fail-closed no confiables): C gana atractivo frente a B/D/E, pero revisar si el control plane propio sigue siendo defendible.
- **A40 se confirma cercano a 64 KB** o el modelo de costo con precios oficiales/FinOps (A42) supera el umbral acordado: revisar C/D/E y simplificar; **A17 recortado** (plataforma sin capacidad de tres planos): mantener C y acotar alcance.
- **A34 no es financiable** (replicación de aceptados/Outbox replicado/Archive+forwarder): C no cumple E7; revisar alcance con el sponsor o E/B.
- **Gate de Seguridad/Cumplimiento** (IAM cross-account, KMS, auditoría, retención, alcance PCI) no aprobado antes de producción: no avanzar a implementación.
- **Failback/Game Day fallido** o incidente de duplicación/split-brain no reconciliado: detener promoción y revisar fencing/idempotencia.
- **Revisión programada**: a los 3 meses o al cierre de las PoCs de A25/A34/A35/A38/A44, lo que ocurra primero.

## Referencias y evidencia

- Brief: `00-brief.md` (R1–R20, análisis de intake, correspondencia de etiquetas, cifras derivadas y checklist de cobertura 4.1–4.4).
- Evidencia y supuestos: `01-evidence.md` (E1–E16, A1–A51).
- Opciones: `02-options/a-status-quo.md`, `b-dual-publish.md`, `c-active-routing-global-endpoints.md`, `d-cell-home.md`, `e-hybrid.md`.
- Matriz y sensibilidad: `03-tradeoff.json` (5 opciones, 30 scores, 13 sensibilidades, rúbrica).
- Challenge: `04-challenge/round-1.md`, `04-challenge/dissent.md`.
- Trail: `trail.jsonl`.
- Fuente original: `intake/Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región).pdf`, SHA-256 `6893bcde9500f91a9d5cc8655815245ff6ac04d4e511d9e96461304bc99d6c1c` (E16).
- RFC: `06-rfc.md` (RFC-0002, `draft`).
- C4: modelo `models/pagos-multiregion/c4.json` y diagramas Mermaid `diagrams/pagos-multiregion/` (contexto, contenedores y componentes de Outbox/CDC, control de routing y replicación de aceptados).

## Uso de IA (provenance)

- **Fases asistidas por IA**: `intake` (lectura del PDF, extracción de texto/diagrama y borrador de brief/evidencia; análisis `intake-analyst` como subagente read-only sin red), `frame` (propuesta de criterios y pesos), `diverge` (cinco `option-explorer` independientes en paralelo), `challenge` (subagente `challenger` independiente y respuestas del autor) y `decide` (redacción de este ADR). Herramienta: OpenCode; modelo: DeepSeek V4.1 Flash (`deepseek/deepseek-flash`).
- **Verificación humana**: `diego.perez` revisó brief y criterios, registró los gates `brief_confirmed`, `frame_confirmed`, `challenge_reviewed`, `decision_accepted` y `artifacts_done` (2026-12-15/16). El gate `decision_accepted` se registró el 2026-12-16 y actualizó este ADR a `accepted`.
- **Evidencia**: no se guarda razonamiento interno del modelo como evidencia; sólo artefactos, fuentes y supuestos trazables. Las afirmaciones técnicas, precios y capacidades no verificadas permanecen como supuestos `abierto` (A1–A51) y deben validarse con PoCs/documentación oficial antes del despliegue.
