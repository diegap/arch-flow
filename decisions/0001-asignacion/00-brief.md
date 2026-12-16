---
id: "0001"
title: "Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región)"
date: 2026-12-14
---

# Brief — Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región)

## Enunciado y contexto

El negocio de pagos opera un ecosistema de pagos con un flujo de referencia (Pagos) que mueve aproximadamente 700.000 eventos diarios (~8 TPS promedio) sobre Amazon EventBridge y servicios serverless/distribuidos. La operación se piensa Multi-Región (Active/Active y Active/Standby en us-east-1 y us-east-2) para garantizar alta disponibilidad, resiliencia ante caídas regionales y despliegues seguros con estrategia Canary (ej. 90/10). Desde Tech Solutions, el desafío es diseñar la plataforma y los patrones cross de mensajería, replicación y consumo para que los equipos de producto (Producers y Consumers) operen en escenarios Normal (100/0), Canary (90/10) y Failover regional sin perder eventos, sin procesar duplicados desordenados y sin acoplar su lógica de negocio a la topología de infraestructura. El entregable es una evaluación comparativa de alternativas y una propuesta de arquitectura objetivo defendible ante el Head de Tecnología y los referentes de arquitectura.

## Requisitos

> La fuente no asigna IDs de requisito explícitos; se conservan literales las referencias de sección, escenario y opción, y se asignan IDs `R#` para trazabilidad sin renumerar nada de la fuente.

| ID | Texto literal / resumen fiel | Tipo | Notas |
|---|---|---|---|
| R1 | Operación Multi-Región (Active/Active y Active/Standby en us-east-1 y us-east-2) para garantizar alta disponibilidad, resiliencia ante caídas regionales y despliegues seguros bajo estrategia Canary (ej. 90% tráfico en us-east-1 / 10% tráfico en us-east-2). | Restricción / no funcional | Sección 1 (Contexto del Desafío). |
| R2 | El flujo de referencia (Pagos) mueve aproximadamente 700.000 eventos diarios (equivalente a ~8 TPS promedio) a través de una arquitectura asíncrona basada en Amazon EventBridge y servicios serverless/distribuidos. | Restricción / línea base | Sección 1. Volumen actual moderado/bajo en costo de EventBridge. |
| R3 | Diseñar la plataforma y los patrones cross de mensajería, replicación y consumo para que Producers y Consumers operen en Normal (100/0), Canary (90/10) y Failover regional sin perder eventos, sin procesar duplicados desordenados y sin acoplar su lógica de negocio a la topología de infraestructura. | Funcional / no funcional (objetivo central) | Sección 1. |
| R4 | Presentar ante el Head de Tecnología y los referentes de arquitectura la evaluación comparativa de alternativas y la propuesta de arquitectura objetivo para la comunicación asíncrona multi-región con EventBridge. | Entregable | Sección 2 (Tu Misión). |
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
| R21 | Versionado de estado de pagos: el productor podría incluir una versión en cada pago al cambiar de estado, publicando `paymentId`, `version` y `estado` (por ejemplo); el consumidor podría guardar la última versión y descartar duplicados/versiones viejas. No se sabe si todos los consumidores requieren ordenamiento. | Funcional / decisión de diseño | Aporte de la persona (2026-12-14), pregunta abierta 7. Evaluar por dominio/consumidor. |
| R22 | Evaluar el trade-off de usar SQS FIFO agrupado por `paymentId` (`MessageGroupId`) para consumidores que no soportan desorden, contemplando que el orden solo funciona a escala regional y que el paso por DLQ lo rompe igual. | Criterio de evaluación / decisión de diseño | Aporte de la persona (2026-12-14), pregunta abierta 7. |
| R23 | Si la persistencia de Pagos es DynamoDB, evaluar explícitamente el trade-off de consistencia fuerte multi-región (strong consistency) frente a la réplica asíncrona/eventual de Global Tables, incluyendo costo, latencia y disponibilidad. | Criterio de evaluación / decisión de diseño | Aporte de la persona (2026-12-14), pregunta abierta 6. |
| R24 | Evaluar el trade-off costo/beneficio del estado de región activa/home como Port cacheado propio frente a EventBridge Global Endpoints con Route 53 Application Recovery Controller (ARC). | Criterio de evaluación / decisión de diseño | Aporte de la persona (2026-12-14), pregunta abierta 3; aplica a Opciones B y C. |

## Criterios de evaluación y éxito

El enunciado se juzga por la calidad de la evaluación comparativa y de la propuesta ante el Head de Tecnología y los referentes de arquitectura (R4-R5):

1. **Cobertura de alternativas y escenarios**: evaluar publicación, replicación y consumo en Normal 100/0, Canary 90/10 y Failover, incluyendo las Opciones A, B y C propuestas y sus modos de falla (R6-R13).
2. **Corrección bajo duplicados y desorden**: idempotencia real (recepción vs. efecto de negocio), orden por versión/timestamp en el productor y deduplicación por última versión en el consumidor, evaluación de SQS FIFO por `paymentId` para consumidores que exigen orden estricto, y manejo de split-brain o escrituras concurrentes (R3, R15, R16, R21-R22).
3. **Resiliencia medible**: estrategia de failover con RPO/RTO explícitos por enfoque y comportamiento en la ventana de conmutación (R8, R16).
4. **Economía a escala real**: identificar qué variables mueven la estructura de costos y cuáles no dado el volumen de 700.000 eventos/día (~8 TPS), sin sobredimensionar (R2, R5).
5. **Operabilidad y gobernanza**: metadata de trazabilidad, medición de replication lag, DLQ/Archive/Replay, Game Days, Schema Registry y retrocompatibilidad (R17-R18).
6. **Adopción y time-to-market**: abstracción para squads (SDK/middleware/IaC), plan de rollout por fases sin interrumpir Pagos y evolución según madurez (R13, R19-R20).

## Restricciones y no-objetivos

- **Tecnología base**: Amazon EventBridge y servicios serverless/distribuidos; puede complementarse con servicios nativos de AWS (EventBridge Pipes, DynamoDB Streams, RDS, Global Endpoints, Route 53 ARC, Schema Registry, Archives, SQS/DLQ, SQS FIFO, etc.) y patrones de software (Outbox/CDC, idempotencia, versionado) (R1, R2, R9-R14, R21-R24).
- **Regiones**: us-east-1 y us-east-2 (R1).
- **Volumen de referencia**: Pagos, ~700.000 eventos/día, ~8 TPS promedio (R2).
- **Equipo**: 5 a 6 developers Senior (confirmado por la persona, 2026-12-14, E23).
- **Cuentas AWS**: cuentas separadas para Productores y Consumidores (confirmado por la persona, 2026-12-14, E24).
- **Cumplimiento**: se asume que no hay restricción regulatoria que impida replicar eventos entre us-east-1 y us-east-2 (supuesto aceptado por la persona, 2026-12-14, E28, A11).
- **Continuidad**: el plan de migración no debe interrumpir la operación actual de Pagos (R20).
- **Persistencia y consistencia**: el stack de persistencia de Pagos no está confirmado; si es DynamoDB, evaluar strong consistency multi-región explícitamente (R23).
- **Estado de región activa / home**: evaluar costo/beneficio entre Port/estado cacheado propio y EventBridge Global Endpoints + Route 53 ARC (R24).
- **Ordenamiento**: no asumir que todos los consumidores requieren orden; evaluar versionado por pago y SQS FIFO por `paymentId` para quienes no toleran desorden (R21-R22).
- **Semántica de Canary 90/10 (confirmada el 2026-12-15, E29)**: se define como distribución del origen de eventos: 90% originados en us-east-1 y 10% en us-east-2, con el consumidor principal con home en us-east-1. No se exige procesamiento local en us-east-2. Si se pasa a exigir procesamiento local en us-east-2 o Active/Active literal del mismo dominio, se revisa la arquitectura.
- **Evolución futura (no requisito vigente)**: Cell/Home con ownership particionado por clave dentro del dominio (cada pago tiene su home, p. ej. 10% de las claves con home en us-east-2) es una evolución posible sin repartir el dominio entero; se activa solo si el requisito exige procesamiento local en us-east-2 o Active/Active literal (E30, A51).
- **Alcance vigente de R1/R7 (confirmado por la persona el 2026-12-15, E33; pendiente confirmación formal de Head/autor, A53)**: el Canary 90/10 se define como distribución del origen de los eventos —90% originados en us-east-1 y 10% en us-east-2— con el consumidor principal con home en us-east-1. No se exige procesamiento local de negocio en us-east-2 ni Active/Active literal del mismo dominio en el alcance vigente; el procesamiento es single-active/home por dominio y la región pasiva se mantiene tibia para failover. Si se exige procesamiento local en us-east-2 o Active/Active literal, se revisa la arquitectura y se activa la evolución a Cell/Home con ownership particionado por clave (E30, A51).
- **Evento aceptado y RPO/RTO (confirmado el 2026-12-15, E31, A49)**: evento aceptado es el cambio de estado confirmado con el ACK del dominio: crítico (Pagos) con ACK de replicación y RPO 0 para eventos aceptados tras esa confirmación (latencia cross-region en la confirmación a medir); estándar con ACK de bus activo y RPO acotado al lag (candidato ≤ 5 min p99 y máximo ≤ 15 min a validar). En tránsito abarca desde el commit en Outbox hasta el efecto en el consumidor home.
- **Restricciones no especificadas en la fuente**: no hay presupuesto ni plazo numéricos ni stack exacto de persistencia de Pagos. Los objetivos de evento aceptado/RPO/RTO se definieron como candidatos confirmados en A49/E31 y se validan en PoC. Se tratan como supuestos/preguntas abiertas; el análisis debe proponer y justificar valores y variables de costo.
- **No-objetivos explícitos**: la fuente no declara no-objetivos. Por el volumen indicado (moderado/bajo en costo de EventBridge), no se requiere optimizar para throughput masivo; el foco está en patrones multi-región, consistencia, operación, costo real y adopción.

## Atributos de calidad (escenarios)

| Atributo | Estímulo | Entorno | Respuesta esperada | Medida |
|---|---|---|---|---|
| Disponibilidad / resiliencia | Caída o degradación de us-east-1 | Failover regional con tráfico normal | Conmutar tráfico y procesamiento a us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado | RTO y RPO definidos por enfoque; cero pérdida en tránsito según R8 |
| Consistencia / corrección | Duplicados por dual publish, reintentos o replicación; eventos fuera de orden; escrituras concurrentes en ambas regiones | Normal, Canary y Failover | No procesar duplicados; resolver orden por versión del pago (última versión gana) y, donde se exija orden estricto, evaluar SQS FIFO por `paymentId`; proteger efecto secundario de negocio; evaluar strong consistency multi-región en DynamoDB | Tasa de efectos duplicados = 0; eventos con versión vieja detectados/descartados; trade-off FIFO/DLQ documentado; consistencia elegida justificada |
| Recuperabilidad | Fallo regional o lag de replicación en la ventana de conmutación | Opciones B y C con estado cacheado (Port propio o Global Endpoints + ARC) | Evitar pérdida o duplicación; cumplir RPO/RTO acordados; comparar costo/beneficio de mecanismos de enrutamiento y estado | RPO y RTO estimados por opción; replication lag medido; trade-off Port vs. ARC documentado |
| Observabilidad / auditabilidad | Flujo end-to-end de un evento en 700.000/día (~8 TPS) | Multi-región | Trazabilidad con correlation_id, source_region, sequence_number, schema_version; medición de replication lag | Capacidad de reconstruir recorrido del evento y medir lag |
| Operabilidad y gobernanza | Error de negocio o técnico; cambio de contrato; ensayo de failover | Operación normal y Game Days | DLQ, Archive, Replay, Schema Registry con retrocompatibilidad, Game Days periódicos | Mensajes en DLQ reproducibles; contratos versionados compatibles; Game Days ejecutados |
| Eficiencia de costos | 700.000 eventos/día (~8 TPS promedio) | Multi-región | Identificar variables que mueven el costo (p. ej. cross-region, replicación, almacenamiento, requests) y las que no | Análisis costo relativo por opción a volumen actual |
| Evolutividad / DX | Nuevo squad productor o consumidor | Adopción squad-by-squad | Encapsular Port, idempotencia, publicación y validación en SDK/middleware y plantillas IaC; lógica desacoplada de la topología | Time-to-market de squads; grado de acoplamiento a topología |
| Desempeño / latencia | Publicación normal y propagación cross-region | Tres escenarios operativos | Procesamiento dentro de latencias aceptables; lag de replicación explícito | Latencia de procesamiento y replication lag observados vs. objetivo propuesto |

## Lectura del diagrama

### Transcripción (fuente: página 1, figura sin título ni leyenda)

**Contenedores y elementos:**

- **Cuenta productora** (recuadro rosa):
  - **us-east-1** (recuadro celeste): caja `Productores` → cilindro `Bus outbound R1`.
  - **us-east-2** (recuadro naranja): caja `Productores` → cilindro `Bus outbound R2`.
- **Cuenta consumidora** (recuadro celeste):
  - **us-east-1** (recuadro verde): cilindro `Bus inbound R1` → caja `Consumidor home = us-east-1`.
  - **us-east-2** (recuadro violeta): cilindro `Bus inbound R2` → caja `Consumidor standby`.
- **Hexágono** a la izquierda: `Estado de región activa / home Port cacheado`.

**Relaciones y etiquetas:**

- Flechas solidas `Productores` → `Bus outbound R1` y `Productores` → `Bus outbound R2` (flujo local de publicación).
- `Bus outbound R1` → `Bus inbound R1`: línea sólida etiquetada `regla cross-account`.
- `Bus outbound R2` → `Bus inbound R2`: línea sólida etiquetada `regla cross-account`.
- `Bus outbound R1` → `Bus inbound R2`: línea sólida etiquetada `cross-region: a definir`.
- `Bus outbound R2` → `Bus inbound R1`: línea punteada etiquetada `cross-region: a definir` (en el render se ve punteada, a diferencia de la anterior).
- `Bus inbound R1` → `Consumidor home = us-east-1` (flecha sólida).
- `Bus inbound R2` → `Consumidor standby` (flecha sólida).
- Líneas punteadas etiquetadas `consulta`, que salen del hexágono `Estado de región activa / home Port cacheado` y llegan a: `Productores` de us-east-1, `Productores` de us-east-2, `Consumidor home = us-east-1` y `Consumidor standby`.
- No hay leyenda que defina el significado de líneas sólidas vs. punteadas ni de los colores.

### Interpretación propuesta (no es transcripción)

- El diagrama describe una topología de referencia con cuentas AWS separadas para productores y consumidores, y buses de salida (`outbound`) en la cuenta productora y de entrada (`inbound`) en la consumidora, por región.
- El tráfico intra-región entre cuentas se resolvería con `regla cross-account` (buses outbound → inbound de la misma región).
- El tráfico cross-region entre buses (`outbound R1 ↔ inbound R2` y `outbound R2 ↔ inbound R1`) queda explícitamente como `a definir`, lo que sugiere que el mecanismo de replicación/enrutamiento es parte de la decisión a diseñar.
- El hexágono representa un estado compartido de región activa y de región home por dominio, expuesto como `Port cacheado`; productores lo consultarían para decidir dónde publicar y consumidores para decidir si procesan (home) o descartan/ack (standby). Esto se alinea con la Opción C y con el `Port/Switch cacheado` de la Opción B.
- La forma punteada de una de las dos flechas `cross-region: a definir` podría ser solo un artefacto de dibujo; no se asume significado normativo.

### Ambigüedades del diagrama

- El diagrama no indica el servicio concreto de mensajería detrás de cada cilindro (se infiere EventBridge por el enunciado, no está rotulado).
- Las dos flechas `cross-region: a definir` tienen estilos distintos (sólida vs. punteada) sin leyenda que lo explique.
- No queda explícito si el `Estado de región activa / home Port cacheado` es único global, regional o replicado, ni quién lo actualiza.
- No se muestra el flujo de replicación entre regiones dentro de una misma cuenta ni dónde viven los datos de negocio (DynamoDB/RDS), solo los buses.

## Preguntas abiertas / ambigüedades

### Resueltas u orientadas por la persona (2026-12-14)

1. **Equipo, presupuesto y plazo**: el equipo consta de 5 a 6 developers Senior; presupuesto y plazo no tienen restricción numérica indicada. *Se evaluará costo relativo, complejidad y esfuerzo cualitativo, y se propondrá un rollout por fases (A2).*
2. **Objetivos numéricos de RPO/RTO/SLA**: definidos como candidatos confirmados en A49/E31 (crítico RPO 0 con ACK de replicación; estándar RPO acotado al lag con candidato ≤ 5 min p99 y máximo ≤ 15 min; RTO candidato 15–30 min), a validar en PoC (A6, E25).
3. **Estado de región activa / home (`Port cacheado`)**: evaluar el trade-off costo/beneficio de un Port/estado cacheado propio frente a EventBridge Global Endpoints con Route 53 Application Recovery Controller (ARC) (R24, A4, E27).
4. **Regla cross-account**: confirmado que hay cuentas separadas para Productores y Consumidores (A1, E24).
6. **Persistencia de Pagos**: evaluar trade-offs entre las alternativas; en el caso de DynamoDB, evaluar explícitamente strong consistency multi-región (R23, A5, E25).
7. **Alcance del ordenamiento**: no se sabe si todos los consumidores requieren ordenamiento; el productor podría versionar cada cambio de estado (`paymentId`, `version`, `estado`) y el consumidor guardar la última versión para descartar duplicados/versiones viejas. Evaluar el trade-off de SQS FIFO agrupado por `paymentId` para consumidores que no soportan desorden, sabiendo que el orden solo aplica a escala regional y que ir a DLQ lo rompe igual (R21-R22, A7, A12, E26).
8. **Requisitos regulatorios o de cumplimiento**: asumir que no hay restricción regulatoria que impida la replicación cross-region (A11, E28).
9. **Semántica del Canary 90/10**: confirmado que el 90/10 es distribución del origen de eventos (90% us-east-1, 10% us-east-2) con el consumidor principal home en us-east-1, y que no se exige procesamiento local en us-east-2; si el requisito cambia a procesamiento local en us-east-2 o Active/Active literal del mismo dominio, se revisa la arquitectura (A8 validado, E29). El ownership particionado por clave (cada pago con home) queda como evolución condicionada, no como requisito vigente (E30, A51).

### Abiertas

5. **Diferencia de estilo en las flechas cross-region del diagrama**: ¿la línea punteada tiene un significado distinto de la sólida? *Hipótesis de trabajo: ambas representan el mismo vínculo cross-region "a definir"; es un artefacto gráfico (A10).*
10. **Pico de tráfico**: ¿cuál es la relación pico/promedio sobre los ~8 TPS? *Hipótesis de trabajo: dimensionar por evento y no por throughput; validar si existe un pico relevante (A3).*
11. **Alcance de la migración**: ¿qué squads y dominios además de Pagos entrarían primero y cuál es la arquitectura actual exacta de Pagos? *Hipótesis de trabajo: Pagos es el dominio piloto y el diagrama es la arquitectura de referencia vigente (A9).*
12. **Interpretación de "duplicados desordenados"**: la directriz de versionado y deducción por última versión cubre duplicados y versiones viejas; falta confirmar si algún consumidor exige orden estricto total además de descartar versiones viejas. *Hipótesis de trabajo: deduplicación más control de orden por versión y, solo donde se exija, SQS FIFO por `paymentId`.*

## Fuente

- Documento: `intake/Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región).pdf` (4 páginas)
- Hash SHA-256: `6893bcde9500f91a9d5cc8655815245ff6ac04d4e511d9e96461304bc99d6c1c`
- Fecha de lectura: 2026-12-14
