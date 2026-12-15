---
option: D
title: "Cell / Home-based — publicación local, replicación y consumo por ownership"
is_status_quo: false
---

# Opción D — Cell / Home-based — publicación local, replicación y consumo por ownership

## Resumen

La Opción D organiza la mensajería alrededor de **celdas regionales con ownership explícito**. Los productores publican siempre en el bus local de su propia región; en dominios críticos como Pagos, la publicación se apoya en Transactional Outbox + CDC para no perder eventos entre la transacción de negocio y el bus (E11, E14). La plataforma replica asíncronamente los eventos entre regiones —desde el bus central de la región origen hacia un bus central-réplica en la región par— asumiendo un lag de replicación y definiendo un RPO/RTO aceptable (E11, E12, E16).

El consumo se decide por **ownership de dominio**, no por la región donde se originó el evento. Cada dominio consumidor tiene una región home registrada en un Port cacheado. La celda home procesa tanto los eventos locales como los replicados, aplicando idempotencia y reglas de orden; la celda standby, si no es home, hace ack o descarta el evento para efectos de negocio (E11). Así, en Normal 100/0 el home está en us-east-1; en Canary 90/10 los productores de us-east-2 publican localmente y sus eventos se replican hacia el home us-east-1; y en Failover el ownership del dominio se conmuta a us-east-2, que pasa de standby a home (E1, E6–E8, E11).

La opción desacopla a los squads de la topología mediante un Port, SDK/middleware y plantillas de infraestructura (E3, E19). Su fortaleza es un modelo operativo claro —escritura local, procesamiento con un único home por dominio, conmutación explícita— y su costo principal es construir y operar el plano de ownership, replicación y fencing. El RPO mayor que cero de la configuración base no es intrínseco a Cell/Home: puede reducirse con Outbox durable/replicado y confirmación de replicación para dominios críticos, los mismos mecanismos de la Opción E (A30, A43). Además, el ownership puede particionarse por clave dentro del dominio (cada pago tiene su home; p. ej. 10% de las claves en us-east-2) como evolución condicionada a que se exija procesamiento local en us-east-2 o Active/Active literal (E30, A51); no es un requisito vigente (E29).

## Cómo funcionaría

### 1. Publicación local y Transactional Outbox + CDC

- Cada productor publica en el bus local de su región: productores de us-east-1 en el bus local de us-east-1; productores de us-east-2 en el bus local de us-east-2 (E11, E21). El productor no conoce ni invoca el bus de la otra región.
- En dominios críticos como Pagos, la escritura de negocio y el registro del evento se persisten atómicamente en un **Outbox local**. Un mecanismo CDC —DynamoDB Streams o RDS/Aurora + EventBridge Pipes, según la persistencia que se valide (E14, A5)— lee el Outbox y publica el evento en el bus local.
- El patrón Outbox + CDC resuelve el problema de la doble escritura: evita que una transacción de negocio confirme sin evento o que un evento se publique sin que la transacción haya quedado persistida (E14).
- Para dominios no críticos, la opción permite publicación local directa con el SDK/middleware de plataforma; el Outbox/CDC se reserva para los dominios donde la pérdida o la inconsistencia entre estado y evento es inaceptable.
- El evento incluye un sobre común con `paymentId`, `version`, estado, `event_id`, `correlation_id`, `source_region`, `sequence_number`, `schema_version` y marcas de tiempo de ocurrencia e ingesta (E17, E26). Esos metadatos permiten deduplicar, ordenar, trazar y medir el lag de replicación.

### 2. Replicación asíncrona entre regiones

- La plataforma mantiene un tramo de replicación desde el bus central de cada región origen hacia el bus central-réplica de la región par (E11). La replicación debe estar activa también en Normal, aunque no haya tráfico de productores en us-east-2: es lo que permite que, ante un failover, la celda de us-east-2 tenga los eventos originados en us-east-1 y pueda drenarlos o reconstruir estado.
- La replicación es asíncrona y asume el lag como una condición de diseño, no como una anomalía (E11, E12). El evento replicado conserva `event_id`, `source_region`, `sequence_number` y `schema_version`; la plataforma debe impedir bucles de replicación —por ejemplo, no re-replicar eventos cuya región de origen no corresponde a la región que replica— y registrar métricas de lag por región y por dominio (E17).
- La implementación concreta del tramo de replicación es un componente de plataforma: puede resolverse con mecanismos nativos del bus elegido o con un componente gestionado que consuma del bus origen y publique en el bus réplica. La opción exige que sea observable, reintentable e idempotente; la selección tecnológica y sus límites deben validarse con una prueba de carga y de lag (E12, A38).
- La durabilidad del tránsito se apoya en retención, archivos y replay: EventBridge Archives, DLQs y reintentos permiten reprocesar eventos y recuperar consumidores o celdas (E18). El Outbox local conserva los eventos no confirmados como publicados, de modo que si la región origen se degrada pero sigue accesible, puede completar el envío al ser restaurada.

### 3. Consumo por ownership, Port cacheado y celdas

- Cada dominio consumidor tiene una **región home** registrada en un Port de ownership. El Port expone, al menos conceptualmente, `resolveHome(dominio)` y un identificador de época o generación de ownership; los consumidores lo consultan a través de un caché local con TTL acotado (E11, A4).
- La celda home consume los eventos locales y los replicados de la otra región y aplica los efectos de negocio. La celda standby recibe eventos, consulta el Port y, si no es home, hace ack o descarta el evento para efectos de negocio; no ejecuta la lógica del dominio (E11).
- El ack/descarte de la celda standby es un descarte **de procesamiento de negocio**, no necesariamente de retención. Para que el failover no pierda el backlog, la plataforma debe conservar los eventos en archivos, colas retenidas o mecanismos de replay, y la celda standby debe mantener un checkpoint o última posición conocida (E18). Si el descarte borrara el evento sin retención ni replay, el failover tendría un hueco equivalente al período en que la celda estuvo standby.
- La unidad inicial de ownership es el dominio consumidor o celda, consistente con el diagrama de referencia, donde el dominio consumidor principal mantiene home en us-east-1 (E7, E21). La opción puede refinar el ownership a nivel de shard o `paymentId` si el volumen o el aislamiento lo exigen, pero eso agrega complejidad y debe justificarse por evolución (E13).

### 4. Idempotencia, versiones y orden

- La entrega es al menos una vez: el Outbox/CDC, la replicación y los reintentos pueden duplicar eventos. La opción distingue **dedupe de recepción** de **idempotencia real del efecto de negocio** (E15). Un consumidor no debe limitarse a registrar `event_id`; debe aplicar el efecto de forma idempotente y condicional en su almacén de estado.
- Para eventos de estado de pagos, el productor versiona cada cambio (`paymentId`, `version`, estado) y el consumidor guarda la última versión aplicada, descartando duplicados y versiones anteriores (E26, A7). Si detecta un salto de versión, no aplica fuera de orden: espera, reintenta o solicita replay según la política del dominio.
- Para los consumidores que no toleran desorden, se evalúa SQS FIFO agrupado por `paymentId`, sabiendo que el orden es a escala regional y que el paso a DLQ rompe el orden (E26, A12). La opción propone usar FIFO sólo en el subconjunto que realmente lo necesita (A26) y definir una política de reintento/bloqueo por grupo antes de enviar a DLQ cuando el orden es obligatorio.
- En Canary, un mismo `paymentId` podría recibir eventos originados en us-east-1 y us-east-2, y la celda home los verá mezclados. El versionado y el dedupe resuelven duplicados y eventos viejos, pero **no resuelven escrituras concurrentes conflictivas**: si dos regiones pueden escribir el mismo pago a la vez, hace falta un writer único por `paymentId`/partición o una política de conflicto y consistencia fuerte multi-región (E15, E25, A36).
- Si el almacén de estado o de versiones es DynamoDB Global Tables, debe evaluarse consistencia fuerte multi-región frente a eventual (E25, E15). Con consistencia eventual, la celda promovida podría no ver la última versión escrita por la celda anterior y reprocesar; se requiere fencing, una barrera de convergencia o una escritura condicional con política definida.

### 5. Operación por escenario

#### Normal (100/0) — E6

- Los productores de us-east-1 publican en el bus local de us-east-1; la celda home de cada dominio procesa los eventos locales.
- La plataforma replica us-east-1 → us-east-2 de forma continua para mantener la réplica caliente. La celda standby de us-east-2 consulta el Port, se reconoce no-home y hace ack/descarta para efectos de negocio, conservando checkpoint y retención para un eventual failover.
- El Port mantiene home en us-east-1. La opción no necesita conmutar tráfico ni ownership en este estado.

#### Canary (90/10) — E7

- El 90% de los eventos se originan en productores de us-east-1 y el 10% en productores de us-east-2 (E7, A8). Los productores de us-east-2 publican localmente y la plataforma replica sus eventos hacia el bus central-réplica de us-east-1.
- El dominio consumidor principal mantiene home en us-east-1: su celda home procesa el 90% local y el 10% replicado. La celda standby de us-east-2 no procesa negocio porque no es home.
- Este estado ejercita la publicación local en us-east-2 y el camino de replicación hacia el home, pero no ejercita el procesamiento de negocio en la celda de us-east-2; esa validación requiere un game day de promoción controlada o un dominio con home en us-east-2 (E5, E18).

#### Failover regional (us-east-1 degradado/caído) — E8

- El plano de control de ownership promueve el dominio afectado a us-east-2, incrementa la época/generación de ownership e invalida o actualiza el caché del Port. La celda de us-east-2 deja de hacer ack/descarte y pasa a ser home.
- La nueva celda home procesa los eventos locales de us-east-2 y los eventos replicados desde us-east-1 que alcanzaron a llegar, más el backlog retenido en archivos/colas/outbox recuperable. Debe drenar y verificar el estado antes de declarar el dominio operativo.
- La celda antigua de us-east-1 queda cercada (*fenced*): no puede seguir aplicando efectos de negocio aunque su caché todavía crea que es home. El fencing puede instrumentarse con la época de ownership en el almacén de efectos o en el contrato del consumidor; los consumidores idempotentes evitan efectos duplicados si ambas celdas alcanzaran a procesar el mismo evento.
- Si us-east-1 sólo está degradada y vuelve, se reconcilian los eventos no replicados desde Outbox/archivo y se la deja como standby. El failback a us-east-1 es una operación controlada, con nueva época de ownership, verificación de lag cero o conciliación completa y un nuevo game day; no se realiza automáticamente (E13, E18).
- Queda un hueco inevitable en esta opción: los eventos aceptados en us-east-1 que no alcanzaron a replicarse antes de una pérdida total de la región no están en us-east-2. El RPO de ese escenario es el lag de replicación; si us-east-1 se recupera, el Outbox permite recuperarlos, pero si se pierde definitivamente no hay mecanismo asíncrono que los entregue.

### 6. Control de ownership, split-brain y prevención de doble home

- El riesgo central del consumo por ownership es que, durante una transición, dos celdas se crean home o ninguna lo hace. La opción requiere un **registro de ownership con época/lease** y una regla de promoción explícita: sólo una autoridad de control puede incrementar la época; los consumidores validan la época antes de aplicar efectos; el caché tiene TTL acotado y un mecanismo de refresco o invalidación (A39).
- La política ante fallo del Port debe definirse: un consumidor que no puede confirmar su ownership no debería asumir silenciosamente que es home. La opción puede usar caché de última región conocida con staleness acotada para tolerar cortes breves, pero necesita una regla de fail-closed o de degradación controlada para no provocar doble procesamiento (E27).
- El fencing en el almacén de efectos es la última barrera: si una celda antigua intenta escribir con una época vencida, la escritura debe rechazarse o marcarse como obsoleta. Esto exige que el almacén de efectos/versiones sea accesible o replicado entre regiones y que su consistencia se haya evaluado (E15, E25).

### 7. Observabilidad, contratos y operación

- La opción debe instrumentar: lag de replicación por región origen y dominio; cantidad y antigüedad de eventos no replicados; eventos en DLQ; saltos y conflictos de versión; descartes por no-home; épocas de ownership activas; latencia de publicación desde Outbox; tasa de duplicados; y resultado de cada promoción (E5, E17, E18).
- La trazabilidad se apoya en `correlation_id`, `source_region`, `sequence_number` y `schema_version` propagados de punta a punta (E17). Los contratos se gobiernan con Schema Registry y evolución retrocompatible; los eventos archivados y los replays deben respetar la versión de esquema correspondiente (E18).
- Se requieren runbooks de promoción y failback, DLQs con reproceso controlado, EventBridge Archives/Replay y game days periódicos con criterios de aceptación medibles (E18). Para consumidores FIFO, el runbook debe contemplar que el paso a DLQ rompe el orden (A12).

### 8. Adopción y migración progresiva

La opción se adopta squad-by-squad, encapsulando Port, publicación, idempotencia, validación y plantillas Terraform/CDK en un SDK/middleware común (E19, E20). Un plan posible, sin interrumpir la operación actual de Pagos siempre que se valide A9, es:

1. Inventariar dominios, consumidores, contratos, necesidades de orden y estado de persistencia (A5, A7, A26).
2. Implementar Outbox + CDC en Pagos dentro de us-east-1, manteniendo el flujo actual y validando que no se pierden eventos.
3. Desplegar la réplica de bus y la celda standby en us-east-2 con el Port en modo observación; activar replicación us-east-1 → us-east-2 y medir lag sin habilitar procesamiento standby.
4. Incorporar el SDK/middleware de idempotencia, versionado y Port a los consumidores, dominio por dominio, con compatibilidad retroactiva de esquemas.
5. Activar Canary 90/10 con publicación local en us-east-2 y home en us-east-1; validar duplicados, orden, lag y latencia.
6. Ejecutar game days de promoción y failback en un dominio piloto; luego extender a Pagos y al resto de dominios, ajustando capacidad, retención y costos.
7. Escalar la adopción a los demás squads y dejar el marco de ownership, game days y schema registry como práctica operativa (E13, E18–E20).

## Costos

El volumen actual es moderado/bajo —~700.000 eventos/día (~8 TPS promedio)— y el costo de EventBridge en el flujo actual se describe como moderado/bajo (E2, A3). La Opción D no es gratuita: agrega componentes y operación distribuida. Los factores de costo son:

- **Infraestructura duplicada en dos regiones:** buses, réplicas, reglas cross-account, colas, archivos, DLQs, Pipes/Streams para CDC y celdas consumidoras standby. La celda standby puede mantenerse caliente para cumplir el RTO o escalarse a mínimo para ahorrar; ambas decisiones tienen un trade-off directo entre costo y tiempo de promoción.
- **Replicación entre regiones:** cada evento cruza de región al menos una vez hacia la réplica; se suman transferencia de datos cross-region, operaciones de publicación en el bus réplica, reintentos y replays. Al volumen actual el impacto de infraestructura debería ser acotado, pero el tamaño de payload y la retención no están confirmados (A37). Los picos no están especificados (A3), por lo que debe dimensionarse con margen.
- **Outbox/CDC y almacenamiento:** tablas/streams de Outbox en dominios críticos, Pipes o conectores CDC, retención de archives para replay, store de idempotencia/última versión y eventual replicación de ese store. Si la persistencia es DynamoDB Global Tables o RDS/Aurora con réplica, se agregan costos de escritura replicada y almacenamiento; la consistencia fuerte multi-región puede introducir restricciones o mecanismos adicionales que deben costearse (E15, E25, A5).
- **Ordenamiento selectivo:** SQS FIFO y DLQs para los consumidores que requieren orden; su costo y complejidad crecen si la fracción de consumidores ordenados es mayor que la supuesta (A7, A12, A26).
- **Port y plano de control:** el registro de ownership, el caché y el SDK tienen costo de infraestructura relativamente bajo, pero costo de ingeniería alto: diseño, pruebas de partición, fencing, promoción y soporte.
- **Operación:** dos regiones, observabilidad distribuida, runbooks, game days y guardias. Con un equipo de 5–6 developers Senior y sin presupuesto/plazo numérico fijado (E23, A2), el costo dominante puede ser la capacidad de ingeniería y la oportunidad de dedicarla a construir el plano de ownership en lugar de capacidades de negocio.
- **Relación con alternativas:** el trade-off explícito es el de un Port/estado cacheado propio frente a EventBridge Global Endpoints + Route 53 ARC (E27, A4). La Opción D paga más control plane propio y posiblemente más operación; a cambio obtiene ownership por dominio, publicación local y procesamiento con un único home. La comparación económica debe incluir ambos costos, no sólo el precio por evento.

No se dispone de precios, presupuesto ni cifras de costo total en el material; cualquier estimación numérica debe hacerse con cotizaciones vigentes y validarse con el modelo de uso real (E2, E23, A2, A37).

## Riesgos y mitigaciones

| Riesgo | Efecto | Mitigación en la Opción D |
|---|---|---|
| **RPO mayor que cero en failover abrupto:** eventos aceptados en us-east-1 y no replicados se pierden si la región se destruye (E8, E11, E16, A6, A35). | Pérdida de eventos dentro del lag de replicación; incumplimiento si se exige RPO 0 absoluto. | Hacer explícito y validar el RPO; medir lag y backlog de no replicados con SLO; replicación continua; Outbox/replay si la región se recupera; alertas y backpressure; game days. Si se exige RPO 0, revisar el diseño hacia replicación síncrona/cuórum. |
| **Split-brain o Port obsoleto en la promoción:** la celda antigua y la nueva se creen home, o ninguna lo sea (A4, A39). | Doble procesamiento, efectos duplicados o indisponibilidad durante la conmutación. | Registro de ownership con época/lease, promoción autorizada, fencing en el almacén de efectos, TTL de caché acotado, invalidación/refresco y pruebas de fallo del Port; idempotencia como segunda barrera. |
| **Pérdida del backlog de la celda standby:** ack/descarte elimina eventos que luego se necesitan al promover (E11, E18). | Hueco de eventos o RTO mayor por imposibilidad de drenar. | Retención/archivo independiente del ack de negocio; checkpoint de la celda standby; replay al promover; medir tiempo de drenaje contra el RTO. |
| **Duplicados, eventos fuera de orden o saltos de versión:** entrega al menos una vez, replicación y failover (E15, E26, A7). | Estado de pago incorrecto o efectos duplicados si el consumidor no es idempotente. | Idempotencia real del efecto, no sólo dedupe de recepción; versión por `paymentId` y última versión aplicada; buffer/reintento ante saltos; FIFO selectivo con política de DLQ; monitoreo de conflictos. |
| **Escrituras concurrentes entre regiones o consistencia eventual de DynamoDB Global Tables:** Canary o failover con dos writers (E15, E25, A5, A36). | Conflicto de versiones o pérdida de actualización que el dedupe no resuelve. | Writer único por `paymentId`/partición o afinidad regional; evaluar y costear consistencia fuerte multi-región; reglas de conflicto y conciliación; pruebas de escritura concurrente. |
| **Lag de replicación superior al objetivo o bajo picos:** el promedio de 8 TPS no describe picos (A3, A38). | Aumento de RPO/RTO y latencia percibida en Canary. | Pruebas de carga con picos; capacidad de réplica y del replicador; alarmas de lag; backpressure; replays controlados; no dimensionar sólo con el promedio. |
| **Port/plano de control como dependencia crítica:** si no está disponible o queda desactualizado (E27, A4). | Consumidores no saben si son home; riesgo de doble o nula ejecución. | Caché local con última región conocida y staleness acotada; política explícita de fail-open/fail-closed; control plane redundante; promoción manual documentada y game days. |
| **Hueco de validación del standby (Canary no ejercita la celda de us-east-2):** la lógica de negocio de la celda promovida no se probó con tráfico real (E7, E18). | Al promover pueden fallar despliegue, permisos, escalado, dedupe, orden o reconciliación de estado. | Switchovers programados en ventanas controladas por dominio con verificación de que la celda de us-east-2 procesa, deduplica y concilia; eventos sintéticos end-to-end con `correlation_id` sintético y datos aislados; game days periódicos con criterios de aceptación medibles (A31, A39). |
| **Complejidad operativa para 5–6 seniors:** construir y operar Port, replicación, fencing, replay y observabilidad de dos regiones (E23, A2). | Desviación de foco, errores operativos y time-to-market mayor. | SDK/middleware y plantillas de infraestructura (E19); empezar por un dominio piloto; game days; runbooks; limitar el alcance inicial de ownership y de consumidores FIFO. |
| **Impacto en la migración de Pagos:** cambiar publicación y consumo sin interrumpir la operación actual (E20, A9). | Regresión en el flujo de pagos. | Migración por fases con shadow/validación, feature flags, replays comparativos y rollback; no conmutar producción hasta validar lag, dedupe y RTO. |
| **Costo y capacidad desperdiciados en la celda standby:** si está caliente se paga sin procesar; si está fría el RTO crece (E2, A2). | Costo duplicado o RTO incumplido. | Dimensionar por dominio; standby mínimo pero con arranque medido; reservar capacidad para absorber el 100% de los dominios promovidos; validar costo con cotizaciones y A37. |
| **Evolución de contratos y replays incompatibles (E17, E18).** | Consumidores o replays fallan tras cambios de esquema. | Schema Registry, versionado retrocompatible, sobre de evento obligatorio y pruebas de compatibilidad en CI/CD. |
| **Mensajes venenosos y DLQ en consumidores FIFO (E18, A12).** | Bloqueo del grupo o pérdida del orden al continuar. | Política de reintentos y bloqueo por `paymentId`, alarmas, intervención/replay controlado y no avanzar el grupo hasta resolver; usar FIFO sólo donde se justifica. |

## Capacidades y limitaciones

### Capacidades

- **Publicación local y aislamiento del productor:** el productor depende del bus de su región; la indisponibilidad de la región par no bloquea la escritura local. Con Outbox + CDC, la transacción de negocio y el evento quedan atados localmente, reduciendo el riesgo de doble escritura (E11, E14).
- **Canary natural con home estable:** los productores de us-east-2 publican en su región y sus eventos se replican hacia el home us-east-1, cumpliendo el 90/10 sin mover el ownership del dominio consumidor principal (E7, E11).
- **Modelo de failover comprensible:** la conmutación es explícita por dominio; una sola celda procesa negocio por dominio, lo que reduce la concurrencia de consumo y hace auditable la transición con épocas de ownership (E8, E11, E16).
- **Desacoplamiento de la topología:** el Port de home y el SDK/middleware ocultan si el evento es local o replicado y en qué región se procesa; los squads no codifican topología en su lógica de negocio (E3, E11, E19).
- **Aprovechamiento de servicios gestionados y patrones conocidos:** Outbox/CDC con DynamoDB Streams o RDS/Aurora + EventBridge Pipes, EventBridge Archives, replay, DLQs, Schema Registry y game days (E14, E18).
- **Observabilidad y gobierno:** metadatos uniformes (`correlation_id`, `source_region`, `sequence_number`, `schema_version`) habilitan trazabilidad, medición de lag y evolución de contratos (E17, E18).
- **Encaje multi-cuenta:** conserva cuentas separadas de productores y consumidores y reglas cross-account locales (E21, E24, A1).
- **Evolutividad:** permite empezar con ownership por dominio y luego refinar por shard si hace falta; la migración puede ser squad-by-squad con un dominio piloto y sin cambiar de golpe el flujo actual de Pagos (E13, E19, E20).
- **Volumen actual favorable:** con ~700.000 eventos/día y ~8 TPS promedio, la duplicación de buses y la replicación tienen un costo de infraestructura acotado en comparación con el esfuerzo de ingeniería; el costo dominante es operativo (E2, A3, E23).

### Limitaciones

- **No garantiza RPO 0 con replicación asíncrona:** ante pérdida total de la región origen, los eventos no replicados se pierden o quedan pendientes hasta que la región vuelva. El requisito de "sin perder eventos en tránsito" (E8) sólo se satisface dentro del RPO acordado y con replay/reconciliación (E11, E16, A6).
- **La celda standby no procesa negocio:** es una arquitectura de activo/standby por dominio, no de consumo activo-activo para el mismo dominio. En Normal, la capacidad de us-east-2 queda mayormente ociosa para el dominio principal y su costo se paga igual (E1, E2, E11).
- **El failover no es instantáneo:** el RTO incluye detección, decisión de ownership, expiración/actualización del caché del Port, promoción, drenaje de backlog/replay, arranque de consumidores y verificación. La celda standby fría o el backlog grande pueden hacerlo crecer (E16, A35).
- **El ack/descarte de standby exige retención y replay bien diseñados:** si la retención es insuficiente o el replay es lento, el failover pierde eventos o incumple el RTO (E11, E18).
- **No resuelve por sí sola escrituras concurrentes:** el versionado y el dedupe no evitan conflictos si dos regiones escriben el mismo `paymentId`; se necesita writer único o consistencia/conflicto definido (E15, E25, A36).
- **Orden limitado:** el orden por `paymentId` con SQS FIFO es regional y el paso a DLQ lo rompe (E26, A12). Si muchos consumidores requieren orden estricto o global, la complejidad y los bloqueos crecen.
- **Duplicados de entrega inevitables:** la opción garantiza efectos idempotentes, no ausencia de entregas duplicadas; la frase "sin procesar duplicados desordenados" debe interpretarse como efecto de negocio correcto, no como entrega exactly-once de extremo a extremo (E3, E15).
- **Complejidad y carga operativa:** Port, caché, fencing, replicación, observabilidad de dos regiones, game days y soporte de DLQ/replay requieren capacidades que compiten con el equipo de 5–6 seniors (E23, A2).
- **El Canary no valida el procesamiento en us-east-2:** con home en us-east-1 sólo se prueba publicación local y replicación; la lógica de negocio de la celda standby no se ejercita hasta una promoción controlada. Mitigación considerada: switchovers programados en ventanas controladas por dominio, verificando que la celda de us-east-2 procesa, deduplica y concilia, más eventos sintéticos end-to-end con datos aislados (E7, E18).
- **El Port es una dependencia de corrección:** un caché obsoleto o mal gestionado puede causar doble home; la opción depende de que el plano de control y el fencing sean confiables (A4, A39).
- **Capacidad de absorción:** en un failover que afecte a todos los dominios con home en us-east-1, us-east-2 debe tener capacidad para el 100% de la carga promovida; los picos no están cuantificados (A3, E8).

## Evidencia y supuestos

### Hechos usados (E#)

- **Escenarios y volumen:** operación multi-región Active/Active y Active/Standby us-east-1/us-east-2 para HA, resiliencia y Canary 90/10 (E1); Pagos mueve ~700.000 eventos/día (~8 TPS promedio) con EventBridge y costo moderado/bajo (E2); estados Normal 100/0 (E6), Canary 90/10 (E7) y Failover con us-east-1 degradado/caído hacia us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado (E8); objetivo de no acoplar lógica de negocio a topología (E3).
- **Definición de la opción:** publicación local con Outbox + CDC en dominios críticos, replicación asíncrona central bus → central-réplica asumiendo lag y RPO/RTO definido, y consumo con Port cacheado de región home: home procesa locales + replicados, standby hace ack/descarta si no es home (E11); análisis de pros/contras/modos de falla, tiempos de replicación, demoras y consistencia (E12); evolución por fases justificada por complejidad, costo, RPO y RTO (E13).
- **Mecanismos de diseño:** Outbox + CDC en AWS con DynamoDB Streams o RDS + EventBridge Pipes y qué problema resuelve frente a publicar directo (E14); idempotencia real, escrituras concurrentes en DynamoDB Global Tables y orden fuera de secuencia con versiones/timestamp (E15); estimación de RPO/RTO por enfoque y evitar pérdida/duplicación en la ventana de conmutación (E16); metadatos de trazabilidad y lag (E17); DLQs, EventBridge Archives, Replay, Game Days y Schema Registry con retrocompatibilidad (E18); encapsulamiento en SDK/middleware/Terraform/CDK (E19); migración progresiva sin interrumpir Pagos (E20); diagrama de referencia con buses locales, reglas cross-account y estado/home Port cacheado (E21).
- **Restricciones y contexto:** equipo de 5–6 developers Senior, sin presupuesto ni plazo numérico indicado (E23); cuentas AWS separadas de productores y consumidores (E24); evaluar DynamoDB con strong consistency multi-región y proponer/validar RPO/RTO (E25); no todos los consumidores requieren orden, versionado por pago y evaluación de SQS FIFO regional con ruptura por DLQ (E26); evaluar trade-off entre Port/estado cacheado propio y EventBridge Global Endpoints + Route 53 ARC (E27); sin restricción regulatoria que impida replicación entre us-east-1 y us-east-2 (E28). También aplican el entregable comparativo (E4) y la cobertura de trade-offs, gobernanza, costos, descubrimiento, observabilidad y rollout (E5).

### Supuestos existentes usados (A#)

- A1: cuentas AWS separadas y buses con reglas cross-account (validado).
- A2: sin restricción numérica de presupuesto/plazo; equipo de 5–6 seniors; análisis relativo.
- A3: ~8 TPS promedio; picos no especificados; volumen moderado/bajo.
- A4: estado de región home; evaluación abierta entre Port cacheado propio y Global Endpoints + ARC.
- A5: persistencia de Pagos no confirmada; evaluar DynamoDB (Streams + Global Tables, incluyendo strong consistency multi-región) y RDS/Aurora + Pipes.
- A6: RPO/RTO no fijados; proponer candidatos y validar.
- A7: no todos los consumidores requieren orden; versionado por pago y dedupe por última versión en validación.
- A8: el 90/10 del Canary se refiere a eventos originados en us-east-1/us-east-2; en validación.
- A9: la operación actual de Pagos puede mantenerse en us-east-1 durante la migración sin corte; en validación.
- A11: sin restricción regulatoria que impida replicar; validado.
- A12: SQS FIFO por `paymentId` ordena sólo a escala regional y el paso a DLQ rompe el orden; abierto.

### Supuestos nuevos registrados en `01-evidence.md` (A#)

- **A35:** RPO acotado al lag de replicación (objetivo candidato p95 ≤ 5 min y backlog de no replicados acotado; RPO 0 sólo para eventos recuperables desde Outbox local) y RTO candidato ≤ 60 min para el dominio principal; no son compromisos.
- **A36:** es posible garantizar un writer único por `paymentId`/partición o una política de conflicto con consistencia fuerte multi-región durante Canary y failover.
- **A37:** el tamaño de payload y la retención necesaria permiten replicar y almacenar en dos regiones a un costo aceptable.
- **A38:** el mecanismo de replicación asíncrona elegido puede sostener el SLO candidato de lag en Normal, Canary y picos, y es observable con los metadatos disponibles.
- **A39:** el Port y su plano de control pueden ofrecer ownership con época/lease y fencing, con caché de staleness acotada y sin split-brain en fallos regionales.
- **A26:** sólo un subconjunto acotado y conocido de consumidores exige orden estricto; el resto tolera dedupe por versión/última versión.
- **A40:** Pagos puede adoptar Outbox + CDC sobre su persistencia actual —o con un cambio acotado— sin reescritura mayor, y los consumidores pueden implementar idempotencia real del efecto y almacenar la última versión de forma replicable.

## Steelman: la mejor versión a favor de la opción

La mejor versión de Cell/Home-based da a cada productor autonomía local: escribe en su región y publica al bus local con Outbox + CDC, sin depender del bus de la otra región ni de un enrutamiento global en el camino de escritura. El Canary 90/10 es natural —us-east-2 publica local y la plataforma replica hacia el home us-east-1— y el consumo por ownership mantiene un único home activo por dominio, con una conmutación explícita, auditable y acotada por dominio. La replicación centralizada evita duplicar el costo por cada consumidor y concentra la complejidad cross-region en plataforma; con retención/replay, fencing e idempotencia por versión, el failover cabe dentro del RPO acordado y el modelo evoluciona a celdas o a ownership más fino sin reescribir la lógica de negocio. Para un dominio de pagos con regiones separadas y productores distribuidos, es la opción que mejor preserva la escritura local y la independencia operativa de cada región.

## ¿Qué tendría que ser verdad para que esta opción gane?

1. **RPO/RTO aceptados:** negocio y Pagos aceptan que, ante pérdida total de una región, el RPO está acotado por el lag de replicación (A35) y que "sin pérdida de eventos en tránsito" (E8) se cumple dentro de ese RPO o mediante recuperación desde Outbox/replay. Si se exige RPO 0 absoluto ante destrucción regional, esta opción tendría que cambiar a replicación síncrona/cuórum y perdería su premisa asíncrona.
2. **Lag de replicación controlable y observable:** el mecanismo de replicación sostiene el SLO candidato en Normal, Canary y picos (A38), y la retención de archives/colas/Outbox permite drenar y reconstruir la celda promovida dentro del RTO.
3. **Ownership por dominio es aceptable:** se acepta un único home activo por dominio y una celda standby que no procesa negocio; el failover por dominio satisface la HA requerida y no se necesita que dos regiones procesen simultáneamente el mismo dominio (E6–E8, E11).
4. **Escritura y versionado son consistentes:** se puede imponer writer único por `paymentId`/partición o resolver conflictos con consistencia fuerte multi-región (A36, E15, E25); los consumidores aplican idempotencia real del efecto y descartan versiones viejas; la fracción de consumidores que requiere orden estricto es minoritaria o manejable con FIFO selectivo y política de DLQ (A7, A12, A26).
5. **Port y fencing son confiables:** el plano de control puede decidir y propagar el ownership con época/lease; el caché tolera staleness acotada; el fencing impide que la celda antigua siga aplicando efectos; los game days demuestran ausencia de split-brain y de doble efecto no controlado (A39).
6. **Canary encaja con el modelo:** el 10% de eventos originados en us-east-2 puede publicarse localmente y replicarse al home us-east-1 con una latencia de replicación aceptable para el negocio; el Canary no exige que la celda de us-east-2 procese negocio en ese estado (E7, A8).
7. **Costo y simplicidad relativa justifican el Port propio:** los beneficios de ownership por dominio, publicación local y control de failover compensan el costo de infraestructura duplicada, replicación, almacenamiento y operación frente a la alternativa de Global Endpoints + Route 53 ARC (E27, A4); el equipo de 5–6 seniors puede sostener el plano de control y los runbooks (E23, A2).
8. **Migración viable y sin corte:** Pagos puede incorporar Outbox + CDC y los consumidores el SDK/middleware de forma progresiva sin interrumpir la operación actual en us-east-1 (E20, A9), y el modelo de contratos/schema registry permite evolucionar sin romper consumidores (E18).
9. **Dependencias externas resueltas:** el enrutamiento del tráfico de productores/upstream hacia us-east-2 en failover está resuelto fuera de esta opción; us-east-2 tiene capacidad para absorber el 100% de los dominios promovidos; y las capacidades, límites y costos de los servicios de replicación, archivo y replay elegidos se validaron (A3, A37, A38).
10. **No hay restricción regulatoria ni de residencia que impida la réplica cruzada** (E28, A11), y el volumen actual —~8 TPS promedio— permite que el costo de infraestructura no domine sobre el costo de ingeniería (E2, A3).

## Objeciones: por qué podría ser descartada

El mejor argumento contra la Opción D es que **resuelve el ownership a costa de debilitar la garantía de no pérdida**. La replicación asíncrona hace que todo evento aceptado en us-east-1 y todavía no replicado quede inaccesible o en riesgo si la región se pierde o se degrada. El Outbox local sólo ayuda si la región sobrevive lo suficiente para reenviarlo; no es un seguro contra destrucción regional. Además, la recuperación y el replay exigen **republicación idempotente** (los eventos pueden duplicarse al reenviarse o reproducirse) y **fencing** para impedir que la celda antigua siga aplicando efectos con una época de ownership vencida. Si el requisito de "sin pérdida de eventos" (E8) se interpreta como cero pérdida de pagos aceptados, la Opción D no cumple sin introducir replicación síncrona o un quórum entre regiones, lo que contradice la publicación local desacoplada y encarece cada escritura. En ese escenario, una solución que haga explícita la durabilidad cross-region desde la escritura —aunque sacrifique latencia local— sería más defendible. Matiz para ser justos: el impacto de lo no replicado depende del RPO acordado; si se admite perder hasta el lag y se cuenta con retención/replay y región recuperable, la objeción deja de ser incumplimiento absoluto y pasa a ser un costo/riesgo aceptado que debe medirse.

El segundo argumento es **complejidad operativa frente a valor**. La opción exige construir y operar un Port con caché y fencing, un registro de ownership con épocas, un replicador observable, retención y replay para la celda standby, idempotencia/versionado en cada consumidor, DLQs selectivas, game days y observabilidad de dos regiones. Con 5–6 developers Senior y sin presupuesto ni plazo fijado (E23, A2), ese plano de control compite directamente con la entrega de capacidades de negocio. Un enfoque apoyado en mecanismos gestionados de enrutamiento global y recuperación —EventBridge Global Endpoints + Route 53 ARC (E27)— puede ofrecer HA con menos código propio y menos superficie de error, aunque ceda control fino por dominio. Si la organización no tiene madurez para operar fencing y promociones controladas, el Port cacheado puede convertirse en una fuente de incidentes en lugar de una protección.

El tercer argumento es que **la celda standby desperdicia capacidad y no garantiza el RTO que promete**. En Normal, us-east-2 recibe eventos y los descarta para negocio; si se mantiene caliente, se paga capacidad ociosa; si se enfría, el RTO crece. Al promover, el tiempo de drenaje/replay y de reconstrucción del estado del consumidor puede dominar el RTO, y si el almacén de efectos/versiones no está replicado o consistente, la celda nueva puede reprocesar o perder versiones. Un diseño activo-activo o uno con estado de consumidor replicado de forma nativa podría tener mejor RTO y mejor aprovechamiento de la segunda región, a cambio de una coordinación distinta.

El cuarto argumento es que **las garantías de consistencia y orden son más frágiles de lo que parece**. El versionado por `paymentId` no evita escrituras concurrentes conflictivas entre us-east-1 y us-east-2; DynamoDB Global Tables con consistencia eventual (E15, E25) puede exponer versiones divergentes o retrasadas justo en la ventana de failover. SQS FIFO sólo ordena a escala regional y el paso a DLQ rompe el orden (A12); si muchos consumidores requieren orden estricto, el diseño se llena de bloqueos por pago y políticas de excepción. Si el negocio no puede garantizar un writer único por pago ni asumir el costo de consistencia fuerte multi-región, la Opción D falla en el criterio de consistencia e idempotencia.

Finalmente, el Canary de esta opción **no prueba la celda que después tiene que asumir el failover**: con home en us-east-1, la celda de us-east-2 sólo publica y descarta, de modo que su lógica de consumo, su estado y su capacidad de drenaje no se ejercitan hasta una promoción real. Si la organización no puede costear game days frecuentes ni un equipo de plataforma dedicado, es razonable descartar la Opción D por riesgo operativo y elegir una alternativa con menos planos de control propios, o con procesamiento activo en ambas regiones, aunque implique otros trade-offs.
