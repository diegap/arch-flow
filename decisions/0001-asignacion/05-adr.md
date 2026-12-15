---
id: "0001"
title: "Comunicación asíncrona multi-región con EventBridge para Pagos"
status: accepted
date: 2026-12-15
deciders: [diego.perez]
systems: [pagos-multiregion]
supersedes: []
superseded_by: []
---

# ADR-0001: Comunicación asíncrona multi-región con EventBridge para Pagos

## Contexto y problema

Pagos mueve aproximadamente 700.000 eventos diarios (~8 TPS promedio) sobre Amazon EventBridge y servicios serverless/distribuidos (E2). La operación debe comportarse de forma predecible en tres estados: Normal 100/0 en us-east-1 (E6), Canary 90/10 con productores en us-east-1 y us-east-2 y home del consumidor principal en us-east-1 (E7), y Failover regional hacia us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado (E8). El desafío de Tech Solutions es diseñar la plataforma y los patrones cross de publicación, replicación y consumo para que los Producers y Consumers operen en esos estados sin acoplar su lógica de negocio a la topología (E3, E1).

El relevamiento confirmó cuentas AWS separadas para productores y consumidores (E24, A1), un equipo de 5–6 developers Senior (E23), ausencia de restricción regulatoria para replicar entre us-east-1 y us-east-2 (E28, A11), y la necesidad de evaluar el trade-off entre un Port/estado cacheado propio y EventBridge Global Endpoints + Route 53 ARC (E27). También se estableció que no todos los consumidores requieren orden estricto, que el productor puede versionar cada cambio de estado por `paymentId` y que el orden estricto debe evaluarse con SQS FIFO por `paymentId`, con orden regional y ruptura por DLQ (E26, A7, A12).

La decisión es necesaria ahora porque la matriz comparó cinco alternativas (status quo, Dual Publish, Active Routing/Global Endpoints, Cell/Home-based e Híbrido) sobre seis criterios ponderados (C1 0.25, C2 0.25, C3 0.15, C4 0.15, C5 0.10, C6 0.10) y el challenge independiente mostró que las diferencias dependen de supuestos críticos que deben quedar explícitos y sujetos a validación antes de desplegar.

## Conductores de decisión y trazabilidad

| Requisito / conductor | Evidencia | Cómo lo aborda la opción elegida |
|---|---|---|
| R1 — Operación multi-región Active/Active y Active/Standby en us-east-1 y us-east-2, HA, resiliencia y Canary 90/10 | E1, E10, E11, E21, E29, A1, A8, A28, A32 | Topología de dos regiones con enrutamiento activo y standby tibio por dominio; el procesamiento es single-active/home por dominio. La persona precisó que hoy no se exige Active/Active literal del mismo dominio ni procesamiento local en us-east-2; si eso cambia, se revisa la arquitectura y se activa la evolución a Cell/Home con ownership particionado por clave (E29, E30). |
| R2 — Pagos ~700.000 eventos/día (~8 TPS) sobre EventBridge y serverless/distribuido | E2, E23, A3, A47 | La réplica y el standby tibio se dimensionan al volumen actual; el costo variable del bus es moderado, el costo dominante es operación e ingeniería. |
| R3 — Patrones cross de mensajería, replicación y consumo sin perder eventos, sin duplicados desordenados y sin acoplar lógica a topología | E3, E10, E11, E14, E15, E19 | Outbox + CDC contra endpoint lógico activo, réplica del bus activo al pasivo, consumo single-active con idempotencia, versionado y SDK/IaC de plataforma. |
| R4 — Entregable comparativo y propuesta de arquitectura objetivo ante Head de Tecnología y referentes | E4, E12, E13 | Este ADR, la matriz `03-tradeoff.json` y el informe `04-challenge/round-1.md` documentan la comparación y la propuesta. |
| R5 — Trade-offs, idempotencia/orden, gobernanza de contratos, factores de costo, failover con RPO/RTO, descubrimiento de servicios, observabilidad y rollout por fases | E5, E12, E13, E17, E18, E20 | Matriz de criterios, challenge, estrategia de versionado/orden, Schema Registry, medición de lag y plan de adopción por fases. |
| R6 — Estado Normal 100/0 | E6 | Productores y consumidores activos en us-east-1; réplica continua hacia us-east-2; consumidor de us-east-2 en modo sombra/observación. |
| R7 — Estado Canary 90/10 con dominio consumidor principal home en us-east-1 | E7, E10, E29, A8, A32, A48 | Interpretación confirmada (E29, A8 validado): el 90/10 es distribución del origen de eventos (90% us-east-1, 10% us-east-2) con home del consumidor principal en us-east-1; no se exige procesamiento local en us-east-2. Los productores de us-east-2 publican cross-region al endpoint activo en us-east-1; el «boomerang» de réplica se valida en latencia y costo. |
| R8 — Failover regional us-east-1 degradado/caído hacia us-east-2 sin pérdida en tránsito ni corrupción de estado | E8, E16, A31, A33, A34, A39 | Conmutación de endpoint, fencing de época, activación de us-east-2, drenaje de réplica, replay de huecos y conciliación; la pérdida no replicada queda acotada al RPO candidato. |
| R9 — Evaluar Opción A de la fuente (Dual Publish) | E9, `02-options/b-dual-publish.md`, matriz B=3.45 | Evaluada; no seleccionada por dual-write no atómico, duplicación 2x y dependencia de idempotencia global en cada consumidor. |
| R10 — Evaluar Opción B de la fuente (Active Routing / Global Endpoints) | E10, `02-options/c-active-routing-global-endpoints.md`, matriz C=3.60 | Evaluada; es la base del híbrido, pero la versión pura no recupera eventos varados del bus activo y el Canary no ejercita el standby. |
| R11 — Evaluar Opción C de la fuente (Cell / Home-based) | E11, E29, E30, `02-options/d-cell-home.md`, matriz D=3.45 | Evaluada; no seleccionada como objetivo vigente porque no se exige procesamiento local en us-east-2 ni Active/Active literal y agrega complejidad de ownership por dominio/clave desde el día 1. Se documenta como evolución condicionada: comparte Outbox durable/ACK de replicación con E y puede particionar ownership por clave (cada pago con home). |
| R12 — 4.1 Análisis de pros/contras, modos de falla, servicios nativos y patrones, tiempos de replicación, demoras y consistencia | E12, `02-options/`, `03-tradeoff.json`, `04-challenge/round-1.md` | Cinco hojas con steelman/objeciones, matriz de 30 puntajes y challenge adversarial; las validaciones pendientes quedan como supuestos abiertos. |
| R13 — 4.1 Arquitectura objetivo o plan de evolución por fases justificado por complejidad, costos, RPO y RTO | E13, E20 | E es arquitectura objetivo incremental: la base de Outbox, réplica, ownership y fencing permite evolucionar a celdas o Active/Active sin descartar la inversión. |
| R14 — 4.2 Outbox + CDC en AWS (DynamoDB Streams / RDS + EventBridge Pipes) y problema que resuelve | E14, A5, A40, A43 | Outbox transaccional + CDC según persistencia real (DynamoDB Streams o RDS/Aurora + EventBridge Pipes); evita la doble escritura y retiene eventos hasta la confirmación definida. |
| R15 — 4.2 Idempotencia real, Global Tables y orden fuera de secuencia con versiones/timestamp | E15, E25, E26, A7, A12, A25, A34, A36, A50 | Versionado `paymentId`+`version`+estado, dedupe por última versión, idempotencia de recepción y de efecto, fencing/escrituras condicionales y SQS FIFO selectivo; consistencia fuerte multi-región se evalúa si aplica. |
| R16 — 4.2 Split-brain, lag de replicación y RPO/RTO en la ventana de conmutación | E16, E10, E14, A29, A30, A31, A35, A39, A42, A44, A49 | Época monotónica y fencing, medición de lag, RPO/RTO candidatos por dominio y definición pendiente de evento aceptado/objetivo común (A49). |
| R17 — 4.3 Metadata de trazabilidad y replication lag | E17 | Envelope con `correlation_id`, `source_region`, `sequence_number`, `schema_version`, `payment_id`, `version`, `state` y marcas de origen/replicación; alertas de lag por partición. |
| R18 — 4.3 DLQ, Archives, Replay, Game Days y Schema Registry/retrocompatibilidad | E18, A46 | DLQ de publicación y de replicación, Archives en ambas regiones, Replay, Schema Registry compartido, Game Days y switchovers programados con probes sintéticos. |
| R19 — 4.4 Abstracción/DX vía SDK/middleware/Terraform/CDK para adopción squad-by-squad | E19, A40 | SDK/middleware e IaC encapsulan Outbox, endpoint lógico, idempotencia, Port y validación de esquemas; cada squad no codifica topología. |
| R20 — 4.4 Plan de rollout/migración progresivo sin interrumpir la operación actual de Pagos | E20, A9 | Fases con dominio piloto, dual-run, feature flags, adopción squad-by-squad, switchovers controlados y rollback. |
| R21 — Versionado de estado de pagos y dedupe por última versión | E26, A7, A50 | El productor versiona cada cambio de estado y el consumidor guarda la última versión aplicada; requiere definir autoridad de versión entre regiones (A50). |
| R22 — Evaluar SQS FIFO agrupado por `paymentId` para consumidores que no soportan desorden | E26, A12, A26 | Se usa solo para el subconjunto que lo requiere; orden regional y ruptura por DLQ quedan documentados y monitoreados. |
| R23 — Evaluar DynamoDB strong consistency multi-región frente a eventual/writer único | E25, A5, A34, A36 | Selección de persistencia y modo de consistencia queda condicionada a PoC; el diseño base prefiere writer único/condicional+fencing y evalúa consistencia fuerte donde el dominio la exija. |
| R24 — Trade-off costo/beneficio entre Port cacheado propio y Global Endpoints + Route 53 ARC | E27, A4, A28, A29, A44 | Configuración de referencia con Global Endpoints + ARC; Port cacheado queda como alternativa si el PoC o los requisitos por dominio lo justifican, con riesgo de ventana de caché y split-brain. |

## Opciones consideradas

- **A — Status quo** (`02-options/a-status-quo.md`, `is_status_quo: true`): **Steelman**: es la opción de menor costo incremental y mayor simplicidad operativa; concentra al equipo en Pagos y evita duplicar buses, estado y control plane; con backups probados y aceptación del riesgo puede ser una fase 0 honesta. **Por qué no se elige**: incumple por diseño el Canary 90/10 y el failover sin pérdida en tránsito (E7, E8), y su defensa depende de supuestos abiertos no firmados (A13, A14, A17, A18, A19). Matriz: 2.30.
- **B — Dual Publish** (`02-options/b-dual-publish.md`): **Steelman**: elimina el switch de publicación, mantiene ambas regiones calientes y ofrece el RPO/RTO candidato más fuerte si se valida Outbox «remoto primero»; es descentralizada y el costo 2x es acotado al volumen actual. **Por qué no se elige**: es un dual-write no atómico; un bus puede aceptar y el otro no, las regiones pueden divergir y ambas ejecutar el mismo pago con estados distintos; exige dedupe global e idempotencia de efecto en cada consumidor, más consistencia fuerte o writer único con fencing, con carga operativa y de gobernanza alta (A21, A25, A34). Matriz: 3.45.
- **C — Active Routing / Global Endpoints** (`02-options/c-active-routing-global-endpoints.md`, referencia ARC; Port como alternativa): **Steelman**: single-active con un único consumidor y runbooks simples; el Port/SDK encapsula el routing y evita duplicar consumo pasivo; cubre el 90/10 de origen mediante publicación cross-region. **Por qué no se elige**: no recupera los eventos ya aceptados que quedan varados en la región activa, el caché deja una ventana de dos regiones activas/split-brain y el Canary no ejercita el consumidor standby; queda muy cerca en la matriz (3.60) y es la primera alternativa si A28/A41 o las definiciones de RPO/RTO cambian. Matriz: 3.60.
- **D — Cell / Home-based** (`02-options/d-cell-home.md`, Opción C de la fuente): **Steelman**: publicación local con Outbox + CDC, Canary natural, ownership explícito por dominio y camino de evolución a celdas; concentra la réplica en plataforma y puede alcanzar un RPO equivalente al de E si adopta el mismo Outbox durable/replicado y ACK de replicación (A42, A43). **Por qué no se elige como objetivo vigente**: el requisito actual no exige procesamiento local en us-east-2 ni Active/Active literal (E29), y montar publicación local, Port de ownership y despliegue por celda desde el inicio agrega complejidad para 5–6 seniors; con los mismos mecanismos de durabilidad su C1 sube a 4 y la matriz queda en 3.45, por debajo de E (3.70) pero con empate si se suma ownership particionado por clave (sensibilidad). **Evolución condicionada**: si el requisito cambia a procesamiento local en us-east-2 o Active/Active literal, D pasa a ser el objetivo natural con ownership particionado por clave (E30, A51), aprovechando la base construida por E.
- **E — Híbrido: Active Routing + Outbox durable + replicación del bus activo al pasivo** (`02-options/e-hybrid.md`, configuración de referencia ARC; ACK de bus con confirmación de réplica para críticos; standby sombra): **Steelman**: corrige el hueco de eventos varados de Active Routing sin pagar el dual-write de Dual Publish ni la publicación local obligatoria de Cell/Home; conserva un único consumidor activo por dominio, da un RPO/RTO honesto y verificable con standbys ejercitados por probes y switchovers, y madura hacia celdas o Active/Active. **Por qué se elige**: obtiene el mayor ponderado (3.70) con los pesos confirmados, cubre mejor C1/C2 (0.50 del peso) y es la etapa desplegable inicial de Cell/Home: reutiliza Outbox, fencing, Port/ownership, replicación y switchovers; el delta a D es publicación local por región y ownership por clave. **Condición**: su ventaja es estrecha y depende de A28, A41–A44, A45–A48; no se considera aprobación de despliegue hasta completar PoCs y definir A49/A50.

## Decisión

Se adopta como arquitectura objetivo propuesta para la comunicación asíncrona multi-región de Pagos la **Opción E — Híbrido: Active Routing + Outbox durable + replicación del bus activo al pasivo**, con la configuración de referencia: EventBridge Global Endpoints + Route 53 ARC para enrutamiento y conmutación (Port/Switch cacheado como alternativa sujeta a PoC), Transactional Outbox + CDC con ACK de bus por defecto y ACK de replicación para dominios críticos, consumo single-active/home con época y fencing, consumidor standby tibio en modo sombra, replicación asíncrona del bus activo al pasivo con lag observable, y validación del hueco de standby mediante probes sintéticos y switchovers programados en ventanas controladas. La decisión fue aceptada mediante el gate `decision_accepted` (diego.perez, 2026-12-15) como arquitectura objetivo propuesta y condicionada a las validaciones y disparadores de revisión de este ADR; no constituye aprobación de despliegue.

Para el requisito vigente, el Canary 90/10 se entiende como distribución del origen de eventos (90% us-east-1, 10% us-east-2) con home del consumidor principal en us-east-1, sin exigencia de procesamiento local en us-east-2 ni Active/Active literal del mismo dominio (E29, A8 validado). Se registra como **evolución futura condicionada, no como requisito actual**, la transición desde E hacia **Cell/Home con ownership particionado por clave** (cada pago tiene su home; por ejemplo, 10% de las claves podría tener home en us-east-2, sin repartir el dominio entero) (E30, A51). Esa evolución se activa solo si el requisito cambia a procesamiento local en us-east-2 o Active/Active literal; su delta sobre E es la publicación local por región, el ownership por clave en el Port compartido y el despliegue independiente por celda.

## Consecuencias

### Positivas

- Cubre Normal 100/0, Canary 90/10 de origen y Failover regional con un único consumidor activo por dominio, reduciendo conflictos de escritura concurrente frente a Dual Publish.
- Agrega dos mecanismos explícitos contra el hueco de eventos varados de Active Routing: Outbox durable con reintentos y réplica del bus activo al pasivo con lag observable.
- Los productores publican contra un endpoint lógico y no conocen la topología; SDK/middleware e IaC encapsulan Outbox, idempotencia, Port y validación de esquemas, habilitando adopción squad-by-squad.
- El hueco de standby se convierte en una capacidad ejercitada mediante probes sintéticos y switchovers programados con verificación de procesamiento, deduplicación y conciliación en us-east-2.
- Provee trazabilidad, replay, DLQ, Schema Registry y una base reutilizable para evolucionar a celdas o Active/Active sin reescribir la lógica de negocio.

### Negativas / costos aceptados

- **Complejidad operativa alta**: opera tres planos coordinados (Outbox/CDC, enrutamiento global con health checks/safety rules y replicación/fencing) más observabilidad en dos cuentas y dos regiones; con 5–6 seniors es el principal riesgo de entrega y puede competir con el time-to-market de Pagos.
- **RPO no es cero por defecto**: la replicación es asíncrona; los eventos aceptados y no replicados en la región que falla son pérdida potencial acotada al lag, salvo confirmación de replicación en dominios críticos.
- **Costo de réplica, standby tibio y observabilidad**: se duplican buses, archives, métricas y registros de idempotencia; el costo fijo de ARC/Global Endpoints y del standby puede pesar más que el bus al volumen actual.
- **Dependencia de supuestos no validados**: A28 (ARC/Global Endpoints), A41 (mecanismo de replicación), A42/A43 (política de ACK/Outbox), A44 (control único de época/fencing), A45/A46 (standby sombra y switchovers) y A47/A48 (costos y boomerang de Canary) siguen abiertos.
- **Canary 90/10 encarece el camino normal**: los productores de us-east-2 publican cross-region y la réplica devuelve eventos a us-east-2; además el Canary no ejercita por sí solo el consumo real en us-east-2.
- **Ambigüedades de requisitos**: la interpretación del 90/10 quedó confirmada como distribución de origen, sin procesamiento local en us-east-2 ni Active/Active literal (E29, A8 validado). Sigue pendiente la definición común de «evento aceptado»/RPO-RTO (A49); si el requisito cambia a procesamiento local en us-east-2 o Active/Active literal, debe revisarse la decisión y activarse la evolución a Cell/Home con ownership particionado por clave (seudocelda por rango de claves, E30, A51).
- **Localidad postergada**: la arquitectura vigente no procesa negocio localmente en us-east-2 en Normal/Canary; si el negocio lo exige más adelante, habrá que construir el ownership por clave, el rebalanceo y la capacidad de absorción de una celda completa (A51), sin reescribir contratos ni idempotencia.

## Riesgos y mitigaciones

| Riesgo | Señal temprana | Mitigación |
|---|---|---|
| Split-brain entre routing y ownership con doble efecto de pago | Dos épocas activas en logs, escrituras rechazadas por fencing, dos efectos para el mismo `paymentId` en conciliación | Época/lease única que gobierna endpoint y consumidor; safety rules de ARC; fencing en escrituras; dedupe por `paymentId`+versión; Game Day de conmutación (A33, A34, A39, A44). |
| Eventos aceptados no replicados al fallar us-east-1 | Lag de réplica sobre SLO, backlog de no replicados creciente, alertas de antigüedad de Outbox | Confirmación de replicación para dominios críticos; Outbox durable/replicable hasta confirmación; Archive/Replay; SLO de lag y RPO explícito (A42, A43). |
| Replicador con bucles, atraso o DLQ no recuperable tras failover | Tormenta de eventos, lag creciente, DLQ de replicación sin drenar | Marca de origen/replicado, un replicador activo por dirección, DLQ con alerta y reproceso, backpressure, PoC de carga y fallback a Archive/Replay (A41, A38). |
| ARC/Global Endpoints con límites, flapping o comportamiento cross-account no apto | PoC fallida, failover erróneo o lento, health checks inestables | PoC previa en cuentas separadas; safety rules e histéresis; Port/Switch cacheado o runbook manual como alternativa; validar cuotas y costos (A28, A29, A33). |
| Escritura condicional/consistencia entre regiones no confiable | Conflictos de versión, pérdidas de actualización o rechazos inesperados en pruebas concurrentes | PoC con dos escritores en ambas regiones; writer único por `paymentId`/partición; evaluar DynamoDB strong consistency multi-región; fencing (A5, A25, A34, A36). |
| Colisión de versiones entre productores de ambas regiones | Alertas de versiones duplicadas o saltos, pagos detenidos en estado intermedio | Definir autoridad y monotonicidad de versión por `paymentId` (A50); asignar propiedad por partición/región; pruebas de concurrencia. |
| Standby tibio no probado o switchovers costosos/riesgosos | Switchovers pospuestos o fallidos, divergencia en sombra, probes sintéticos sin conciliación | Probes sintéticos continuos aislados por namespace/header; switchovers programados con aprobación humana, prechecks, timebox y rollback; medir RTO/RPO reales (A45, A46). |
| Adopción de Outbox/idempotencia por squads más lenta que el plan | Squads sin pasar el gate de adopción, backlog de Pagos empujado, incidentes de contrato | SDK/IaC, dominio piloto, dual-run, gate de adopción, migración por fases y alcance inicial acotado; reevaluar costo/beneficio si se estanca (A19, A40, A47). |
| Requisitos más estrictos que los supuestos (Active/Active literal, Canary con consumo local, RPO 0) | Cambio en la interpretación de R1/R7/R8 o definición de negocio de A49 | Llevar a revisión humana; si se exige procesamiento local en us-east-2 o Active/Active literal, activar la evolución a Cell/Home con ownership particionado por clave (E30, A51) y reevaluar el cronograma; si se exige RPO 0, reevaluar ACK de replicación/consistencia. |

## Disenso registrado

El challenger independiente (`04-challenge/round-1.md`) señaló: (1) posible doble conteo C1/C2, criterios C4–C6 poco discriminantes y ausencia de criterios de lock-in, costo del riesgo y controles de seguridad; (2) definiciones heterogéneas de «evento aceptado» y RPO/RTO entre hojas; (3) variantes ocultas en C (Port vs. ARC) y E (modos de standby y niveles de ACK); (4) cero evidencia técnica externa de ARC, DynamoDB Global Tables, SQS FIFO, Pipes y replicación bus a bus; (5) que E es la opción con más supuestos propios abiertos y que su ventaja podría revertirse con un haircut de supuestos.

Los puntos abiertos se registran en `04-challenge/dissent.md` y `01-evidence.md` (A49, A50). No se modificaron los criterios y pesos C1–C6 porque fueron confirmados por el humano en `frame_confirmed`; se mantiene la decisión E porque con los pesos vigentes obtiene el mayor ponderado (3.70) y responde mejor a C1/C2 (0.50 del peso) al cubrir eventos varados y mantener consumo single-active. La decisión se toma con conciencia de que la ventaja es estrecha (C 3.60): las sensibilidades muestran que con mayor peso de C3, pesos iguales, A25/A34 falsos o A5=RDS con mayor costo, C pasaría a liderar; si A28/A41 o A8 estricto fallan, B pasaría a liderar. Esas condiciones son disparadores de revisión, no letra muerta.

## Disparadores de revisión

- **PoC de ARC/Global Endpoints o replicación activo→pasivo fallida** o lag sostenido por encima del SLO candidato: revisar hacia B o C (sensibilidades A28/A41).
- **Definición de negocio de A49** (evento aceptado, «en tránsito» y objetivo común RPO/RTO): si exige RPO 0 para eventos aceptados por el bus o RTO ≤ 5 minutos, reevaluar B/C y el diseño de confirmación síncrona.
- **Cambio de alcance del Canary 90/10 o de R1**: hoy se define como origen de eventos sin procesamiento local en us-east-2 ni Active/Active literal (E29, A8 validado). Si se exige procesamiento local en us-east-2 o Active/Active literal, activar la evaluación/evolución a Cell/Home con ownership particionado por clave (cada pago con home; E30, A51) y revisar el encuadre del brief.
- **Fallo de A25/A34/A36** (escritura condicional, fencing o consistencia entre regiones no alcanzables) o **A5 = RDS/Aurora con sobrecosto**: reevaluar C y el modelo de consistencia.
- **Modelo de costo A47/A48 fuera de tolerancia** o sobrecarga del equipo de 5–6 seniors (ninguna squad migrada al cierre de la fase 2): pausar rollout y revisar alcance/opción.
- **Game Day o switchover programado fallido** o incidente de split-brain/duplicación no reconciliada: detener promoción y revisar mecanismos de fencing/idempotencia.
- **Revisión programada**: a los 3 meses o al cierre de las PoCs de A28/A41/A44, lo que ocurra primero.

## Referencias y evidencia

- Brief: `00-brief.md` (requisitos R1–R24, escenarios y preguntas abiertas).
- Evidencia y supuestos: `01-evidence.md` (E1–E30, A1–A51).
- Opciones: `02-options/a-status-quo.md`, `b-dual-publish.md`, `c-active-routing-global-endpoints.md`, `d-cell-home.md`, `e-hybrid.md`.
- Matriz y sensibilidad: `03-tradeoff.json`.
- Challenge: `04-challenge/round-1.md`, `04-challenge/dissent.md`.
- Trail: `trail.jsonl`.
- Fuente original: `intake/Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región).pdf`, SHA-256 `6893bcde9500f91a9d5cc8655815245ff6ac04d4e511d9e96461304bc99d6c1c` (E22).
- RFC: `06-rfc.md` (RFC-0001, `review`).
- Defensa: `07-defense.md` (simulación de defensa y mejoras detectadas).
- C4: modelo `models/pagos-multiregion/c4.json` y diagramas `diagrams/pagos-multiregion/` (contexto, contenedores y componentes de Outbox/CDC, Port de ownership y Replicador).

## Uso de IA (provenance)

- **Fases asistidas por IA**: `intake` (lectura del PDF y borrador de brief/evidencia), `frame` (propuesta de criterios y pesos), `diverge` (cuatro `option-explorer` independientes en paralelo y un `option-explorer` para la Opción E definida tras revisión humana), `challenge` (subagente `challenger` independiente y respuestas del autor), y `decide` (redacción de este ADR). Herramienta: OpenCode; modelo: DeepSeek V4.1 Flash (`deepseek/deepseek-flash`).
- **Verificación humana**: la persona (`diego.perez`) respondió las preguntas abiertas del intake, ajustó la ponderación (C2 0.25, C3 0.15), registró los gates `brief_confirmed`, `frame_confirmed` y `challenge_reviewed`, y el 2026-12-15 precisó la semántica del Canary 90/10 y el encuadre de Cell/Home con ownership particionado por clave (E29, E30, A8 validado). El gate `decision_accepted` fue registrado por `diego.perez` el 2026-12-15; el gate `artifacts_done` queda pendiente de revisión explícita.
- **Evidencia**: no se guarda razonamiento interno del modelo como evidencia; sólo artefactos, fuentes y supuestos trazables. Las afirmaciones técnicas no verificadas permanecen como supuestos `abierto` (A1–A50) y deben validarse mediante PoCs/Game Days antes del despliegue.
