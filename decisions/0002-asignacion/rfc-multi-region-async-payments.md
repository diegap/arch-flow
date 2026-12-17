# RFC — Comunicación asíncrona multi-región con EventBridge para pagos

**Documento presentacional autocontenido** · Fecha: 2026-12-16 · Decisión asociada: ADR-0002 (`accepted`) · Estado del documento: `draft` para revisión.

## TL;DR

Pagos mueve aproximadamente 700.000 eventos diarios (~8 TPS promedio) y necesita operar entre us-east-1 y us-east-2 en tres estados: Normal 100/0, Canary 90/10 y Failover regional sin perder eventos ni duplicar efectos. Evaluamos cinco enfoques —status quo, Dual Publish, Active Routing, Cell/Home e Híbrido— y la matriz dio un **empate técnico** entre **Active Routing (3,60)** e **Híbrido (3,55)**; no hay un ganador robusto por 0,05.

Propongo **empezar por Active Routing como Fase 1 de un camino evolutivo**: bus lógico con SDK/Port, enrutamiento activo con EventBridge Global Endpoints + Route 53 ARC o Port cacheado, Outbox + CDC en dominios críticos, standby templado que retiene eventos, durabilidad explícita de los eventos aceptados y failover manual ensayado. Si el negocio exige RPO≈0 en flujos críticos o más robustez, el siguiente paso natural es el **Híbrido** (ACK graduado, réplica activo→pasivo y standby sombra); si exige procesamiento local en us-east-2 o Active/Active real por clave, el paso siguiente es **Cell/Home con ownership particionado por clave**.

La decisión es **condicionada**: faltan validar tamaño real de evento, precios, estado actual de Pagos, capacidad del equipo, comportamiento de ARC y replicación nativa. El mayor riesgo es que la frontera entre Active Routing e Híbrido es fina: si Active Routing necesita el mismo replicador y ACK de replicación que el Híbrido, su costo sube y el Híbrido pasa a liderar. Por eso la defiendo como hoja de ruta con gates y PoCs, no como una victoria por 0,05.

## Contexto y problema

El flujo de referencia de Pagos mueve ~700.000 eventos diarios (~8 TPS promedio) sobre Amazon EventBridge y servicios serverless/distribuidos. La operación debe comportarse de forma predecible en tres estados:

- **Normal 100/0:** productores y consumidores activos en us-east-1.
- **Canary 90/10:** 90% de los eventos originados en us-east-1 y 10% en us-east-2, con el consumidor principal con home en us-east-1.
- **Failover regional:** us-east-1 degradado o caído, con conmutación a us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado.

El objetivo de plataforma es que Producers y Consumers operen en esos estados sin procesar duplicados desordenados y sin acoplar su lógica de negocio a la topología. El documento fuente también pide evaluar trade-offs, idempotencia y orden, Outbox + CDC, split-brain y RPO/RTO, observabilidad, DLQ/Archive/Replay, gobernanza de contratos, DX/abstracción para squads y un rollout por fases sin interrumpir Pagos.

Datos clave del contexto:

- Volumen actual moderado/bajo en costo de EventBridge (~8 TPS promedio; 21 millones de eventos/mes; pico de dimensionamiento 3x ≈ 24 TPS y crecimiento 2x a 12 meses).
- El diagrama de referencia muestra dos cuentas AWS (productora y consumidora), buses outbound/inbound por región, entrega cross-account intra-región, un consumidor home en us-east-1 y un standby en us-east-2, más un estado de región activa/home expuesto como Port cacheado. Los vínculos cross-region están rotulados «a definir».
- El documento fuente usa las letras A/B/C para Dual Publish/Active Routing/Cell-Home; en esta propuesta usamos **A = status quo, B = Dual Publish, C = Active Routing, D = Cell/Home, E = Híbrido**.

## Qué evaluamos y qué decidimos

| Opción | Idea central | Puntaje ponderado | Lectura |
|---|---|---:|---|
| **A — Status quo endurecido** | Seguir 100/0 en us-east-1 con mejoras locales (Outbox, idempotencia, DLQ, Schema Registry) y DR manual | 2,15 | Opción realista de bajo run-rate cloud, pero no cumple Canary 90/10 ni failover con no pérdida; acoplamiento a us-east-1. |
| **B — Dual Publish** | Cada productor publica en ambos buses; consumidores en ambas regiones deduplican/descartan según estado | 2,95 | El evento nace en ambas regiones, pero la escritura dual no es atómica, el switch se traslada al consumo como split-brain y el costo/operación se duplican. |
| **C — Active Routing / Global Endpoints** | Publicación a la región activa mediante bus lógico/Port o Global Endpoints + ARC; consumo single-active con standby | **3,60** | La arquitectura más simple que cubre los tres estados si se agrega durabilidad de aceptados y se valida ARC/Port. |
| **D — Cell/Home based** | Publicación local, réplica asíncrona y consumo por ownership con Port de región home | 3,20 | Buen desacoplamiento y camino a ownership por clave, pero complejidad, costo de transferencia/retención y migración del camino de escritura altos para ~8 TPS. |
| **E — Híbrido** | Active Routing + Outbox durable + réplica del bus activo al pasivo + ACK graduado y standby sombra | **3,55** | Cierra los huecos de C y D y es la evolución natural; exige tres planos y un replicador propio probable. |

**Decisión:** adoptar **C como Fase 1 mínima de una arquitectura evolutiva** hacia E y D, no como estado final excluyente. La diferencia de 0,05 con E no se presenta como superioridad robusta: con RPO 0 obligatorio, Canary permanente, replicación nativa gestionada o mayor valoración de DX, E lidera; con un descuento simétrico por supuestos abiertos, C queda apenas arriba. La elección es de secuencia, costo inicial y reutilización, gobernada por gates humanos y PoCs.

## Arquitectura propuesta (Fase 1)

### Publicación y enrutamiento

Los squads publican contra un **bus lógico** usando un SDK/Port que encapsula la región activa, el home del dominio, la época, el TTL de caché, los reintentos y la validación de esquemas. El enrutamiento se resuelve con **EventBridge Global Endpoints + Route 53 ARC** para el failover regional y/o un **Port cacheado** (`active_region`, `home`, `epoch/version`, TTL 5–30 s) para el contrato lógico, Canary y fencing; una PoC debe confirmar hasta dónde ARC cubre dominio/partición/época y si hace falta Port complementario. El sobre común del evento se detalla en la sección 4.3; la lógica de negocio no codifica regiones ni nombres de bus.

## 4.2 Resiliencia, consistencia e idempotencia

### Outbox + CDC y garantías de entrega

El enrutamiento activo por sí solo cambia el destino de las publicaciones nuevas, no mueve eventos ya aceptados por la región que falla. Además, publicar directamente desde la aplicación al bus (`PutEvents` dentro de la lógica de negocio) abre una ventana de **doble escritura**: la transacción de negocio confirma el estado pero la publicación falla o queda en timeout y el evento se pierde; alternativamente, el evento se publica y la transacción hace rollback y aparece un evento «fantasma». También acopla la latencia y disponibilidad del bus al camino de escritura, y deja sin respaldo durable los reintentos y la auditoría.

En dominios críticos como Pagos, un **Transactional Outbox** resuelve ese problema: en la misma transacción del cambio de estado se inserta una fila (o ítem) Outbox con el evento ya serializado. Si la transacción confirma, el evento queda aceptado y será despachado; si falla, no queda ni estado ni evento. Un despachador lee el Outbox y publica contra el bus lógico/activo con reintentos, backoff y DLQ; marca la fila como publicada después del ACK del bus y la retiene el tiempo necesario para auditoría y replay. El enrutamiento y la publicación pueden fallar o reintentarse sin perder el evento aceptado.

La implementación en AWS depende del **motor transaccional real de Pagos**, que hoy es un supuesto abierto. No se debe cambiar el motor de persistencia solo para tener Outbox; la regla es acoplarlo al almacén existente y validar el camino elegido en una PoC sobre un flujo crítico de Pagos:

- **Si Pagos persiste en DynamoDB:** la tabla Outbox (o ítems Outbox en la misma tabla, con prefijo/sort key propio) se escribe en la misma transacción que el estado con `TransactWriteItems`. DynamoDB Streams captura los cambios y un despachador —EventBridge Pipes o un worker/Lambda idempotente— los publica al bus lógico activo con reintentos, DLQ y marca de publicado; TTL/limpieza para filas ya publicadas. Hay que cuidar la retención de Streams (24 h; no es un Archive) y validar en PoC el comportamiento del target y del checkpoint de Pipes.
- **Si Pagos persiste en RDS/Aurora:** la tabla Outbox vive en la misma base y en la misma transacción ACID que el estado del pago. La publicación se hace con un **relay** hacia EventBridge: polling transaccional por lotes (bloqueo/`SKIP LOCKED`, marca de publicado, reintentos y DLQ) o CDC con replicación lógica/Debezium/DMS hacia un stream/cola duradera (Kinesis, Kafka/MSK o SQS) y de ahí a EventBridge con Pipes o un despachador. EventBridge Pipes no se conecta directamente a RDS/Aurora: necesita ese stream/relay intermedio; la capacidad exacta y el costo se validan contra documentación oficial y PoC.
- **Regla de selección:** usar el motor que Pagos ya tiene, reutilizar un Outbox/CDC existente si lo hubiera, medir latencia de escritura, lag de publicación, retención, reintentos, DLQ y esfuerzo operativo. Los eventos no críticos pueden permanecer en una lane de publicación directa con menor garantía hasta migrar.

Las garantías que da el Outbox son: aceptación durable y atómica con el estado; entrega **at-least-once** al bus con reintentos y DLQ; publicación idempotente por `event_id`; trazabilidad y posibilidad de replay desde la fila Outbox o Archive; y desacople de la latencia del bus del request de negocio. No da «exactly-once» de transporte: los duplicados posibles se absorben en el consumidor con idempotencia de efecto y versión. En Fase 1 se confirma tras durabilidad local/Outbox y ACK de bus, con replicación asíncrona de los eventos aceptados y lag observable. El ACK de replicación generalizado/Nivel 2 y RPO≈0 en efecto/estado corresponden a Fase 2 (Híbrido).

### Idempotencia, ordenamiento y Tablas Globales

La idempotencia se implementa en **dos capas que resuelven problemas distintos**:

1. **Deduplicar la recepción:** el consumidor registra el `event_id` recibido en una tabla/registro de inbox o dedupe y descarta el reintento antes de ejecutar lógica. La retención debe cubrir al menos la ventana de replay (30 días como candidato) y el TTL no debe dejar pasar duplicados tardíos.
2. **Proteger el efecto de negocio:** dentro de la transacción que aplica el efecto se escribe condicionalmente el estado del pago solo si la versión entrante es mayor que la última aplicada (`last_applied_version`) y la época es la vigente. Un duplicado que llegue después de vencer el dedupe de recepción sigue siendo inocuo porque la escritura condicional lo rechaza. Los efectos externos (pasarela, ledger, notificación) llevan clave de idempotencia propia y se ejecutan con patrón Outbox/step, ya que la transacción local no puede cubrir al tercero.

El **orden** es por agregado (`payment_id`), no global. El `sequence_number`/`aggregate_version` se asigna en la transacción que genera el evento y crece de forma monótona por pago. El consumidor compara contra la última versión aplicada: descarta versiones viejas, aplica la siguiente esperada y, si llega una versión futura con hueco, la guarda en un buffer de huecos o cuarentena con timeout; luego espera, pide replay o se reconcilia. El timestamp `occurred_at` es informativo y de auditoría, no criterio de orden, porque los relojes entre regiones pueden desfasarse. No hay orden global; si se usa SQS FIFO, el orden es regional y el paso a DLQ lo rompe, por lo que el replay debe reconstruir/reencolar respetando versión y clave. First-event / out-of-order se cubre con versiones y buffer, no con «llegó último, gana».

**DynamoDB Global Tables** es replicación asíncrona: no es consenso, no ofrece transacciones ni unicidad condicional cross-region, no garantiza read-your-writes entre regiones y, si dos regiones escriben el mismo ítem, la resolución es last-writer-wins con riesgo de perder una actualización o pisar una versión. Por eso se usa para read-models, checkpoints, proyecciones o caché de estado con lag medido y reconciliación, **nunca** como árbitro de ownership, lease, secuencia o idempotencia de efecto. El efecto se protege con un único escritor por agregado (home único), época/fencing y escrituras condicionales; la réplica de estado se promueve con lag asumido y reproceso idempotente.

**Write-partitioned / Active-Active por clave** (cada clave o partición tiene una región dueña de escritura y consumo) es una variante avanzada de Cell/Home que evita escribir dos veces la misma clave y reduce el split-brain por clave. No se evaluó como opción separada ni forma parte de la Fase 1: exige mapa de ownership por clave, lease/época por clave, rebalanceo y migración de rangos, manejo de hot keys, consumidores particionados y orden por clave (EventBridge no ordena ni particiona por clave de negocio de forma nativa), con un costo operativo que no se justifica para ~8 TPS sin un requisito confirmado. Queda declarada como Fase 3 (Cell/Home con ownership por clave); si el sponsor exige Active/Active real por clave, se abre una evaluación específica con PoC, no se extrapola el puntaje actual de D.

### Split-brain, lag de replicación y RPO/RTO

Antes de dar cifras hay que separar tres niveles de RPO, porque «RPO 0» significa cosas distintas y hoy no está consensuado con negocio:

1. **Evento aceptado:** durabilidad del evento en Outbox, bus o log de destino.
2. **Efecto de negocio:** efecto aplicado en el consumidor home.
3. **Estado/read-model/checkpoint:** estado replicado y disponible en la región pasiva al promover.

Las estimaciones siguientes son **candidatas, basadas en supuestos y para comparar enfoques**; no son SLA ni compromiso. El presupuesto de comparación del dossier es RPO ≤5 min y RTO ≤15 min, con lag candidato de replicación p95 ≤1 min y máximo ≤5 min a pico 3x (~24 TPS), a confirmar en taller con negocio y Game Days:

| Opción | RPO estimado (con supuestos) | RTO estimado (con supuestos) |
|---|---|---|
| **A — Status quo endurecido** | No garantizado; depende del último backup/Archive y de copias cross-region. En la práctica puede ser de horas o más y no cumple el presupuesto de comparación. | Alto: redeploy/restauración manual y reconciliación; muy por encima de 15 min y no garantizado. |
| **B — Dual Publish** | RPO 0 **condicional** para un evento con doble confirmación de bus; si una región falla o el proceso cae entre llamadas, la ventana depende de un registro durable de pendientes/reintentos (si no existe, hay hueco). No da RPO 0 de efecto/estado. | Minutos con standby caliente y promoción de consumidor; objetivo candidato ≤15 min si estado/fencing y runbook funcionan. |
| **C — Active Routing (Fase 1)** | Acotado por el lag de replicación de eventos aceptados (p95 ≤1 min/máx ≤5 min candidato) más el lag de réplica de estado/checkpoint; sin mecanismo de durabilidad de aceptados, los eventos varados no tienen cota. No promete RPO 0 en efecto/estado. | Objetivo candidato ≤15 min con standby templado y failover manual; incluye detección, confirmación, propagación de TTL, promoción y drenaje. |
| **D — Cell/Home** | Baseline acotado por el lag de replicación asíncrona (candidato ≤5 min en pico) más el lag de estado/replica; con ACK replicado por dominio se acerca a RPO≈0 para el evento en destino, no necesariamente para el efecto/estado. | Objetivo candidato ≤15 min con standby que retiene y capacidad de drenaje; incluye detección, decisión humana, TTL, promoción y drenaje del backlog. |
| **E — Híbrido** | Nivel 1: lag de replicación (candidato ≤5 min). Nivel 2: casi cero para eventos críticos confirmados en el bus pasivo; el efecto/estado sigue sujeto a su propio lag de aplicación. | Objetivo candidato ≤15 min con failover manual asistido, sombra y switchovers probados; más planos que operar. |

En las opciones con estado cacheado (fuente B = nuestro Active Routing; fuente C = nuestro Cell/Home), la ventana de conmutación se protege así: el Port tiene TTL corto (5–30 s) y el epoch es monótono y autoritativo; cada cambio de región/ownership incrementa el epoch; las escrituras de estado y efecto llevan epoch y el almacén rechaza épocas viejas con escritura condicional; si el lease/estado no está fresco, el sistema **falla cerrado** (fail-closed) en lugar de seguir con una suposición vieja; antes de promover se espera la propagación del TTL y se fencea la región anterior; el consumidor verifica home/epoch en cada lote. Ante una partición de red no se confía solo en el TTL: se requiere confirmación manual y autoridad del runbook para promover, y la región vieja no puede seguir aplicando efectos con epoch vencido. Los eventos aceptados que quedaron en la región anterior se recuperan desde Outbox/Archive/réplica y se reprocesan idempotentemente; los duplicados se absorben por `event_id` y versión. El failback se planifica con nuevo epoch, backlog drenado y reconciliación cerrada.

**Detección, confirmación y declaración de failover.** El failover de Fase 1 es manual y necesita señales que no dependan de la región que se supone caída. La estrategia combina:

- **Salud de plataforma:** alarmas de CloudWatch (métricas y alarmas compuestas en la región/cuenta pasiva o en una cuenta de operación separada), errores/throttling de `PutEvents`, salud de EventBridge Global Endpoints, Route 53 health checks, AWS Health y estado de routing controls/safety rules de ARC.
- **Sondas sintéticas independientes:** publicación y consumo de punta a punta desde la región pasiva o una cuenta separada, incluyendo un evento de prueba que no toca el ledger.
- **Señales de negocio y flujo:** antigüedad de eventos aceptados no aplicados, lag de Outbox/replicación, consumo detenido, tasa de error/latencia y crecimiento de DLQ.
- **Control plane:** heartbeat/lease/epoch del Port, salud de la caché y frescura del contrato de routing.

Las alarmas notifican al on-call y abren incidente; no ejecutan por sí solas un failover en Fase 1. El runbook exige confirmar si es caída total, degradación parcial o falso positivo (por ejemplo, con una segunda señal y una sonda independiente), declara el failover con responsable humano, incrementa el epoch, conmuta routing/Port, espera el TTL, promueve us-east-2, drena y reconcilia; registra cada paso para auditoría. Los umbrales numéricos de las alarmas, la ventana de confirmación y el presupuesto de **MTTD/MTTR** se fijan con SRE/negocio y se miden en Game Days: el RTO candidato de ≤15 min incluye detección, confirmación, propagación de TTL, promoción y drenaje, y si la detección consume demasiado presupuesto hay que ajustar señales o evaluar automatización con ARC/safety rules en una fase posterior. El failback exige salud sostenida, backlog drenado y reconciliación cerrada, también con revisión humana.

## 4.3 Observabilidad, operación y performance (700k eventos/día)

### Instrumentación y trazabilidad cross-region

El sobre común del evento es el contrato mínimo para auditar y medir lag entre cuentas y regiones. Campos principales:

| Campo | Uso |
|---|---|
| `event_id` | Identidad estable del evento entre reintentos y copias replicadas; clave de dedupe de recepción y reconciliación. |
| `correlation_id` | Identificador end-to-end de la operación de negocio o del flujo que originó el evento; se propaga a logs, trazas y efectos para reconstruir el recorrido. |
| `causation_id` | Evento o comando que causó este evento, cuando aplica para auditoría de cadenas. |
| `payment_id` / `aggregate_key` | Agregado de negocio; particiona orden, idempotencia de efecto y ownership. |
| `sequence_number` / `aggregate_version` | Secuencia monótona por `payment_id` asignada en la transacción; ordena y descarta eventos viejos o fuera de secuencia. |
| `schema_version` | Versión del contrato validada contra Schema Registry en publicación y consumo. |
| `source_region` / `origin_region` | Región que publica y región donde se originó el evento; permite rastrear el cruce cross-region y evitar bucles de replicación. |
| `epoch` | Época de ownership/región activa; permite fencing y descarte de eventos/escrituras obsoletas. |
| `occurred_at` | Timestamp del evento en el productor; informativo/auditoría, no se usa para ordenar por posibles desfasajes de reloj. |
| `accepted_at` / `published_at` / `replicated_at` | Marcas de plataforma para medir aceptación, publicación, replica y consumo; pueden viajar como metadata de tracing o registrarse en el registro de trazabilidad. |
| `replicated` / `replication_id` / `hop_limit` | Metadata de replicación: evita re-replicar bucles, identifica la copia y acota saltos. |
| `producer` / `trace_id` | Identifica al emisor y permite correlacionar con trazas distribuidas/OpenTelemetry; sin PII en metadata. |

Ejemplo abreviado de envelope (los nombres son los del contrato; el payload de negocio va separado y sin PII en metadata):

```json
{
  "event_id": "evt_01J...",
  "correlation_id": "pay_7f3c...",
  "causation_id": "cmd_...",
  "payment_id": "pay_12345",
  "sequence_number": 7,
  "schema_version": "PaymentUpdated.v2",
  "source_region": "us-east-1",
  "origin_region": "us-east-1",
  "epoch": 12,
  "occurred_at": "2026-12-16T18:00:00Z",
  "accepted_at": "2026-12-16T18:00:00.120Z",
  "published_at": "2026-12-16T18:00:00.450Z",
  "replicated_at": null,
  "replicated": false,
  "replication_id": null,
  "hop_limit": 3,
  "producer": "payments-api",
  "trace_id": "4bf92f3577b34da6"
}
```

El SDK inyecta y valida los campos al publicar; Outbox/CDC preserva el evento; el replicador mantiene `event_id`, `correlation_id` y `origin_region` y agrega `replication_id`/`replicated`/`hop_limit`; los consumidores propagan `correlation_id`/`trace_id` a sus logs, métricas y efectos. La trazabilidad se audita consultando por `correlation_id`, `event_id` o `payment_id` en logs/métricas/Archive (con retención alineada a replay y compliance) y contrastando los contadores aceptados→publicados→replicados→aplicados.

**Medición de replication lag:** se registra el instante de aceptación (Outbox/bus), publicación, llegada a la región pasiva y aplicación/consumo; el lag de replicación se calcula como `replicated_at − accepted_at` (y, separado, `published_at − accepted_at`), y el lag de consumo como `consumed_at − accepted_at`. Para no depender solo de relojes entre regiones, se complementa con watermarks/contadores monótonos por dominio y partición, y con reconciliación de conteos por `event_id` en ventanas de tiempo. Se reporta p50/p95/p99 y máximo por dirección (us-east-1→us-east-2 y viceversa), dominio y partición; se alerta sobre p95 ≤1 min y máximo ≤5 min candidatos a pico 3x, sobre antigüedad de aceptados no aplicados y sobre duplicados o conflictos. A ~8 TPS promedio el volumen permite instrumentar el 100% de la metadata de negocio y muestrear trazas de mayor costo sin comprometer el presupuesto de observabilidad; el costo de logs/métricas en dos cuentas se mide en FinOps.

### Manejo de errores, DLQs, Archives, Replay, Game Days y gobernanza de contratos

Los errores se clasifican por origen y permanencia. Los transitorios (throttling, timeout, fallo de red, cuota temporal) se reintentan con backoff exponencial y jitter, idempotencia y circuito abierto cuando la región activa no responde; los permanentes (esquema inválido, evento venenoso, dato de negocio inválido) no se reintentan indefinidamente: van a una DLQ/cuarentena con contexto para análisis. Un fallo de publicación de Outbox deja el evento en el Outbox; un fallo de consumo no debe bloquear el resto; un fallo de replicación va a DLQ de replicación con redrive.

- **DLQs:** hay DLQ por consumidor/dominio (dueño el squad consumidor), por regla de publicación y por replicación (dueño Plataforma/SRE). Retención candidata de 14 días; alertas por profundidad, edad y tasa de ingreso; redrive/replay con runbook y aprobación para evitar reprocesar un evento venenoso sin corregir; el mensaje conserva `event_id`, `correlation_id`, error y contexto mínimo sin PII innecesaria.
- **Archive y Replay:** Archive de EventBridge con retención candidata de 30 días, filtros por fuente/tipo y por bus; el replay se hace por ventana temporal, filtro o `event_id`, con rate limit, consumidores idempotentes, checkpoint y reconciliación de aceptados/aplicados; se aprueba y registra, y puede dirigirse a un bus de replay o al bus original según el caso. El Archive de la región que falla no sirve solo: la durabilidad de aceptados exige réplica/forwarder o copia en la región pasiva.
- **Game Days:** pruebas periódicas (frecuencia candidata a acordar, por ejemplo mensual o trimestral según criticidad) con prechecks, aprobación, timebox, observadores, rollback y postmortem con acciones. Escenarios mínimos: failover y failback cronometrados, degradación parcial de una región, caché/Port vencido o caído, partición de red/split-brain, falso positivo de alarma, fallo del control plane/ARC, doble publicación/lluvia de duplicados, replay desde DLQ/Archive con verificación de idempotencia y problema de ruteo Canary. Se miden MTTD, tiempo de decisión, propagación de TTL, promoción, drenaje, RPO observado (eventos aceptados perdidos), duplicados, cierre de reconciliación y cumplimiento del RTO candidato ≤15 min; los resultados se registran y alimentan el runbook y las alarmas.
- **Gobernanza de contratos:** EventBridge Schema Registry (JSON Schema) con un dueño por dominio productor, validación en publicación y consumo vía SDK, `schema_version` obligatorio y compatibilidad backward: solo cambios aditivos/opcionales en versiones menores; romper/eliminar/renombrar campos exige nueva versión mayor y ventana de migración/deprecación. Validación del esquema en CI y contract tests entre productor y consumidores; el registry debe estar disponible o cacheado en ambas regiones; la metadata no lleva PII y los datos sensibles se protegen con KMS/mínimo privilegio.

### Canary 90/10

El 10% se asigna por cohorte/dominio/tenant/ruta de productor y publica cross-region hacia el endpoint activo en us-east-1; el home sigue en us-east-1. El Canary valida origen, publicación cross-region, replicación, ruteo y deduplicación, pero **no** valida la promoción del consumidor us-east-2: eso se cubre con standby templado, sondas sintéticas y switchovers programados. En PoC se fijan el presupuesto de latencia p99 cross-region, tasa de error, lag y duplicados; si el Canary resulta permanente o por evento en vez de una ventana transitoria, cambia el costo fijo y se revisa la Fase 2.

## 4.4 Estrategia de plataforma cross y liderazgo técnico

### Abstracción y Developer Experience (DX)

La plataforma entrega a los squads un paquete versionado, no solo documentación:

- **SDK de publicación:** resuelve el bus lógico y la región activa usando el Port cacheado, construye y valida el envelope, valida el esquema contra Schema Registry, integra Outbox cuando el dominio es crítico, aplica reintentos/backoff/circuito abierto, inyecta `correlation_id`/metadata y expone métricas/logs de publicación.
- **Runtime/middleware de consumo:** entrega helpers para dedupe de recepción, verificación de versión/secuencia y huecos, escritura condicional de efecto, manejo de DLQ, propagación de trazabilidad y pruebas de idempotencia; oculta la lectura del Port y el epoch al consumidor.
- **IaC (Terraform/CDK):** módulos con valores seguros por defecto para buses, reglas cross-account/cross-region, colas, DLQ, Archive, KMS, IAM de mínimo privilegio, alarms y wiring de Port/SDK; un «golden path»/plantilla de servicio y ejemplos de eventos de prueba.
- **Developer experience y soporte:** documentación de contratos y guía de adopción, CLI/arquetipo si aporta, test kit local con eventos de ejemplo e inyección de fallos, changelog y versionado semántico del SDK con compatibilidad, canal de soporte y office hours de Plataforma. El dueño del contrato es el dominio productor; Plataforma es dueño del SDK/Port/buses y del on-call de plataforma.
- **Métricas de adopción:** tiempo desde el kickoff hasta el primer evento publicado/consumido en un squad, cantidad de squads migrados, tiempo de soporte por squad, incidencias de contrato y feedback de DX; el prototipo de SDK/plantillas y un dominio piloto validan que la abstracción realmente evita codificar topología. Los productores legados con `PutEvents` directo permanecen en una lane de menor garantía hasta migrar.

### Plan de rollout y migración por fases

El principio es que Pagos siga operando 100/0 en us-east-1 sin interrupción durante todo el rollout; la topología nueva se activa de forma aditiva y por cohortes/dominios con feature flags, contratos retrocompatibles y rollback por dominio. Cada etapa tiene criterios de entrada, validación y salida:

1. **Fase 0 — Fundamentos y línea base (en paralelo con la operación):** relevar estado real de Pagos (región, motor de datos, publicadores, Outbox existente, picos, tamaño de evento, equipo); cerrar gate de Seguridad/PCI; acordar contratos/envelope y Schema Registry; construir idempotencia/versión por agregado, DLQ 14d/Archive 30d/Replay, observabilidad y Game Days locales; mejoras locales del status quo. *Salida:* contratos e idempotencia validados en un dominio piloto y supuestos críticos cerrados o declarados.
2. **Fase 1 — SDK/Port en observación en us-east-1:** desplegar buses/reglas espejadas y el SDK/Port en modo observación, sin cambiar el 100/0 ni la publicación/efectos de Pagos; validar ruteo, contrato, esquemas, métricas y equivalencia en un dominio piloto. Los productores legados siguen por su lane. *Salida:* SDK/plantillas y contrato validados; rollback es desactivar el flag y volver al camino actual.
3. **Fase 1b — Outbox/CDC en dominios críticos:** adoptar Outbox en el flujo crítico de Pagos con validación de equivalencia y sin doble efecto (modo observación/sombra de publicación o consumidor idempotente); medir latencia de escritura, lag, reintentos, DLQ y reconciliación; luego cortar por dominio la publicación directa al bus activo. *Salida:* métricas de Outbox/CDC dentro de umbrales y reconciliación sin diferencias; rollback conserva el Outbox y puede volver al publicador anterior con dedupe.
4. **Fase 1c — Durabilidad de aceptados, standby templado y Canary 90/10:** activar replicación/forwarder de aceptados con lag observable, standby templado que retiene, Canary por cohorte/dominio/ruta y Game Days/switchovers. El failover manual se habilita solo cuando las PoCs de replicación, ARC/Port, standby, runbook y reconciliación cumplen criterios. *Salida:* lag, RTO, reconciliación y runbook dentro de objetivos; si no, se mantiene el tráfico en us-east-1.
5. **Fases 2 y 3 condicionadas:** Fase 2 (Híbrido: ACK Nivel 1/2, réplica coordinada, sombra/read-model, probes, switchovers) si se exige RPO≈0 en críticos, Canary permanente o más robustez; Fase 3 (Cell/Home con ownership por clave, incluida la variante write-partitioned/Active-Active por clave) si se confirma requisito de procesamiento local en us-east-2, Active/Active real por clave, residencia o latencia local. Cada salto tiene gate humano, PoC, métrica de salida, costo de transición y rollback.

La comunicación, capacitación y gestión del cambio las lidera Plataforma con los squads, SRE y Seguridad; ninguna fase cambia el camino de producción de Pagos sin validación previa y ventana de rollback.

## Roadmap evolutivo C → E → D

| Fase | Qué se implementa | Cuándo avanzar | Qué se reutiliza |
|---|---|---|---|
| **Fase 0 — Fundamentos y línea base** | Contratos/Schema Registry, envelope común, idempotencia/versión por agregado, DLQ/Archive/Replay, observabilidad, Game Days; relevamiento de Pagos (estado actual, tamaño real, picos, precios, equipo) y gate de Seguridad | Contratos e idempotencia validados en un dominio piloto; insumos y gate de Seguridad cerrados | Base común para C, E y D; evita trabajo descartable |
| **Fase 1 — Active Routing (C)** | SDK/Port con bus lógico, ARC/Port, Outbox+CDC en críticos, durabilidad de aceptados, standby templado retenedor, Canary 90/10, failover manual y Game Days | PoCs de replicación/ARC/standby/runbook aprobadas; si se exige RPO≈0 en críticos, sombra completa, ACK Nivel 2 generalizado o Canary permanente → evaluar Fase 2 | SDK/Port, envelope, Outbox, DLQ/Archive, métricas de lag/época |
| **Fase 2 — Híbrido (E)** | Outbox durable con ACK graduado Nivel 1/2 (incluido ACK de replicación en críticos), réplica activo→pasivo sin bucles, DLQ de replicación, consumidor sombra con read-model, probes continuos y switchovers programados | Si se exige procesamiento local en us-east-2 o Active/Active real por clave → evaluar Fase 3; si no, E puede ser estado estable | Todo lo de Fase 1 más replicación/ACK y sombra |
| **Fase 3 — Cell/Home (D) con ownership por clave** | Publicación local generalizada, ownership por dominio/clave en el Port, rebalanceo/fencing por clave, standby retenedor por celda, réplica de estado promovible y capacidad de absorción; incluye la variante write-partitioned/Active-Active por clave a evaluar con PoC | Requisito confirmado de procesamiento local en us-east-2, Active/Active por clave, residencia o latencia local; PoCs de replicación/estado/fencing/rebalanceo/Game Days | Outbox/CDC, home/época, replicador, fencing y observabilidad de E |

**B (Dual Publish)** se descarta como camino estratégico: duplica publicación y consumo y choca con el modelo de un solo home/ownership por dominio. Cada fase requiere gate humano, criterios de aceptación de PoCs, métricas de salida y rollback; no avanza automáticamente.

## Diagramas

Los diagramas se generan desde `models/pagos-multiregion/c4.json` con `python3 scripts/render_c4.py --system pagos-multiregion` (Mermaid en `.md` y `.mmd`). Se incluyen embebidos para que este documento se lea sin abrir otros archivos.

### Contexto

```mermaid
flowchart LR
  subgraph ctx["Contexto — Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo)"]
    n_equipo_plataforma(["Equipo de Plataforma Tech Solutions<br/>Opera Port, routing, switchovers, Game Days y observabilidad."])
    n_pagos_multiregion["Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo)<br/>Plataforma cross-region sobre EventBridge con enrutamiento activo, Port lógico con época, Outbox+CDC en dominios críticos, durabilidad de eventos aceptados y camino evolutivo hacia Híbrido y Cell/Home; opera sobre cuentas AWS separadas de productores y consumidores."]
    n_aplicaciones_pagos["Aplicaciones de Pagos (Producers y Consumers)<br/>Dominio Pagos: publica cambios de estado vía SDK y consume eventos como home o standby."]
  end
  class n_equipo_plataforma person;
  class n_pagos_multiregion system;
  class n_aplicaciones_pagos external_system;
  n_equipo_plataforma -->|"Opera routing, switchovers y Game Days [Runbooks / observabilidad]"| n_pagos_multiregion
  n_aplicaciones_pagos -->|"Publica cambios de estado vía SDK [SDK / EventBridge]"| n_pagos_multiregion
  n_pagos_multiregion -->|"Entrega eventos al consumidor home [EventBridge / consumidores]"| n_aplicaciones_pagos
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```

### Contenedores

```mermaid
flowchart LR
  subgraph sys["Sistema: Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo)"]
    n_sdk_port["SDK, Port Lógico e IaC de Plataforma<br/>[SDK/middleware + Terraform/CDK]<br/>Encapsula bus lógico, active_region/home, epoch/TTL, reintentos, idempotencia y validación de esquemas; oculta la topología a los squads."]
    n_outbox_cdc["Outbox + CDC (dominios críticos)<br/>[DynamoDB Streams / RDS Aurora + relay CDC]<br/>Persiste estado y evento en la misma transacción y publica en el bus local/activo con reintentos y DLQ; base de durabilidad de aceptados."]
    n_routing_control["Control de Región Activa (Global Endpoints + ARC + Port)<br/>[EventBridge Global Endpoints + Route 53 ARC / Port]<br/>Resuelve active_region, home por dominio, epoch y TTL 5-30 s; conmuta el routing regional con safety rules y runbook."]
    n_event_bus_us_east_1["Bus EventBridge us-east-1<br/>[Amazon EventBridge]<br/>Bus de la región activa en Normal (outbound/inbound por cuenta, reglas cross-account, Archive y DLQ)."]
    n_event_bus_us_east_2["Bus EventBridge us-east-2<br/>[Amazon EventBridge]<br/>Bus pasivo/standby; recibe eventos replicados y se activa al conmutar la región activa."]
    n_accepted_replicator["Replicación de Eventos Aceptados<br/>[Replicador / Pipes / Archive + forwarder]<br/>Copia eventos aceptados del bus activo al pasivo con lag observable, DLQ y reconciliación por Archive/Replay para evitar eventos varados."]
    n_standby_consumer["Consumidor Standby Templado us-east-2<br/>[SDK + runtime de consumidor]<br/>Valida esquemas, dedupe y conciliación sin efectos de negocio; retiene sin descarte destructivo hasta la promoción."]
    n_observability["Observabilidad, DLQ y Replay<br/>[EventBridge Archives, DLQ, trazas y métricas]<br/>Mide lag de replicación, lease/epoch, antigüedad de aceptados, DLQ, Game Days y replay idempotente."]
    n_schema_registry["Schema Registry<br/>[Registry de esquemas]<br/>Gobierna contratos con compatibilidad backward y schema_version."]
  end
  n_equipo_plataforma(["Equipo de Plataforma Tech Solutions<br/>Opera Port, routing, switchovers, Game Days y observabilidad."])
  n_aplicaciones_pagos["Aplicaciones de Pagos (Producers y Consumers)<br/>Dominio Pagos: publica cambios de estado vía SDK y consume eventos como home o standby."]
  class n_sdk_port container;
  class n_outbox_cdc container;
  class n_routing_control container;
  class n_event_bus_us_east_1 container;
  class n_event_bus_us_east_2 container;
  class n_accepted_replicator container;
  class n_standby_consumer container;
  class n_observability container;
  class n_schema_registry container;
  class n_equipo_plataforma person;
  class n_aplicaciones_pagos external_system;
  n_equipo_plataforma -->|"Define home, epoch y conmutaciones [API / runbooks]"| n_routing_control
  n_equipo_plataforma -->|"Monitorea lag, epoch, DLQ y Game Days [dashboards / alertas]"| n_observability
  n_aplicaciones_pagos -->|"Integra publicación y consumo [SDK/middleware/IaC]"| n_sdk_port
  n_sdk_port -->|"Registra eventos en la transacción (críticos) [Outbox local]"| n_outbox_cdc
  n_sdk_port -->|"Consulta active_region, home y epoch [HTTPS / caché TTL 5-30 s]"| n_routing_control
  n_sdk_port -->|"Publica en el bus lógico activo [PutEvents / Global Endpoint]"| n_event_bus_us_east_1
  n_sdk_port -->|"Publica al conmutar o en Canary [PutEvents / Global Endpoint]"| n_event_bus_us_east_2
  n_outbox_cdc -->|"Despacha eventos con reintentos y DLQ [CDC / EventBridge Pipes]"| n_event_bus_us_east_1
  n_event_bus_us_east_1 -->|"Entrega eventos aceptados para replicar [EventBridge / Pipes]"| n_accepted_replicator
  n_accepted_replicator -->|"Replica eventos aceptados activo a pasivo [transporte durable / HTTPS]"| n_event_bus_us_east_2
  n_event_bus_us_east_1 -->|"Archiva, DLQ y métricas [Archive / DLQ]"| n_observability
  n_event_bus_us_east_2 -->|"Archiva, DLQ y métricas [Archive / DLQ]"| n_observability
  n_accepted_replicator -->|"Reporta lag y DLQ de replicación [métricas / DLQ]"| n_observability
  n_aplicaciones_pagos -->|"Consume eventos del bus home [EventBridge / SQS]"| n_event_bus_us_east_1
  n_event_bus_us_east_2 -->|"Entrega eventos replicados al standby [EventBridge]"| n_standby_consumer
  n_standby_consumer -->|"Consulta home y epoch [HTTPS / caché local]"| n_routing_control
  n_standby_consumer -->|"Reporta validación sombra y conciliación [métricas]"| n_observability
  n_aplicaciones_pagos -->|"Consulta home del dominio [HTTPS / caché local]"| n_routing_control
  n_aplicaciones_pagos -->|"Valida contratos versionados [HTTPS]"| n_schema_registry
  n_sdk_port -->|"Valida esquemas en publicación y consumo [HTTPS / Schema Registry]"| n_schema_registry
  n_routing_control -->|"Resuelve bus lógico activo en us-east-1 [Global Endpoints / ARC]"| n_event_bus_us_east_1
  n_routing_control -->|"Resuelve bus lógico activo en us-east-2 [Global Endpoints / ARC]"| n_event_bus_us_east_2
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```

### Componentes — Outbox + CDC

```mermaid
flowchart LR
  subgraph cont["Contenedor: Outbox + CDC (dominios críticos)"]
    n_outbox_writer["Escritura Transaccional de Outbox<br/>[Escritura local + captura CDC]<br/>Persiste estado y evento atómicamente y captura el cambio para publicación."]
    n_outbox_dispatcher["Despachador con Reintentos y DLQ<br/>[EventBridge Pipes / publicador]<br/>Publica contra el bus lógico activo y marca confirmación según la política del dominio."]
  end
  n_event_bus_us_east_1["Bus EventBridge us-east-1<br/>[Amazon EventBridge]<br/>Bus de la región activa en Normal (outbound/inbound por cuenta, reglas cross-account, Archive y DLQ)."]
  n_observability["Observabilidad, DLQ y Replay<br/>[EventBridge Archives, DLQ, trazas y métricas]<br/>Mide lag de replicación, lease/epoch, antigüedad de aceptados, DLQ, Game Days y replay idempotente."]
  n_aplicaciones_pagos["Aplicaciones de Pagos (Producers y Consumers)<br/>Dominio Pagos: publica cambios de estado vía SDK y consume eventos como home o standby."]
  class n_outbox_writer component;
  class n_outbox_dispatcher component;
  class n_event_bus_us_east_1 container;
  class n_observability container;
  class n_aplicaciones_pagos external_system;
  n_aplicaciones_pagos -->|"Escribe estado y evento en una transacción [transacción local]"| n_outbox_writer
  n_outbox_writer -->|"Entrega cambios por CDC [Streams / Pipes]"| n_outbox_dispatcher
  n_outbox_dispatcher -->|"Publica evento al bus activo [PutEvents]"| n_event_bus_us_east_1
  n_outbox_dispatcher -->|"Envía fallos de publicación a DLQ [DLQ / métricas]"| n_observability
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```

### Componentes — Control de Routing y Época

```mermaid
flowchart LR
  subgraph cont["Contenedor: Control de Región Activa (Global Endpoints + ARC + Port)"]
    n_region_home_resolver["Resolución de Región Activa y Home<br/>[API de routing + caché]<br/>Devuelve active_region, home por dominio y epoch vigente para SDK y consumidores."]
    n_epoch_fencing["Control de Época y Fencing<br/>[Escritura condicional / leases]<br/>Incrementa época en cada conmutación e impide productores o consumidores obsoletos."]
  end
  n_sdk_port["SDK, Port Lógico e IaC de Plataforma<br/>[SDK/middleware + Terraform/CDK]<br/>Encapsula bus lógico, active_region/home, epoch/TTL, reintentos, idempotencia y validación de esquemas; oculta la topología a los squads."]
  n_observability["Observabilidad, DLQ y Replay<br/>[EventBridge Archives, DLQ, trazas y métricas]<br/>Mide lag de replicación, lease/epoch, antigüedad de aceptados, DLQ, Game Days y replay idempotente."]
  n_equipo_plataforma(["Equipo de Plataforma Tech Solutions<br/>Opera Port, routing, switchovers, Game Days y observabilidad."])
  n_aplicaciones_pagos["Aplicaciones de Pagos (Producers y Consumers)<br/>Dominio Pagos: publica cambios de estado vía SDK y consume eventos como home o standby."]
  class n_region_home_resolver component;
  class n_epoch_fencing component;
  class n_sdk_port container;
  class n_observability container;
  class n_equipo_plataforma person;
  class n_aplicaciones_pagos external_system;
  n_equipo_plataforma -->|"Ejecuta switchovers y promociones [runbook / API]"| n_epoch_fencing
  n_epoch_fencing -->|"Incrementa y publica época [configuración]"| n_region_home_resolver
  n_sdk_port -->|"Consulta active_region, home y epoch [HTTPS / caché]"| n_region_home_resolver
  n_aplicaciones_pagos -->|"Consulta home del dominio [HTTPS / caché]"| n_region_home_resolver
  n_region_home_resolver -->|"Emite métricas de routing y epoch [métricas]"| n_observability
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```

### Componentes — Replicación de Eventos Aceptados

```mermaid
flowchart LR
  subgraph cont["Contenedor: Replicación de Eventos Aceptados"]
    n_replication_worker["Replicador de Eventos Aceptados<br/>[Transporte durable / Pipes]<br/>Copia eventos aceptados del bus activo al pasivo con marca de origen y sin bucles."]
    n_lag_monitor["Monitor de Lag y Reconciliación<br/>[Métricas y alertas]<br/>Mide lag por partición/dominio, detecta eventos pendientes y coordina reconciliación/replay."]
  end
  n_event_bus_us_east_1["Bus EventBridge us-east-1<br/>[Amazon EventBridge]<br/>Bus de la región activa en Normal (outbound/inbound por cuenta, reglas cross-account, Archive y DLQ)."]
  n_event_bus_us_east_2["Bus EventBridge us-east-2<br/>[Amazon EventBridge]<br/>Bus pasivo/standby; recibe eventos replicados y se activa al conmutar la región activa."]
  n_observability["Observabilidad, DLQ y Replay<br/>[EventBridge Archives, DLQ, trazas y métricas]<br/>Mide lag de replicación, lease/epoch, antigüedad de aceptados, DLQ, Game Days y replay idempotente."]
  class n_replication_worker component;
  class n_lag_monitor component;
  class n_event_bus_us_east_1 container;
  class n_event_bus_us_east_2 container;
  class n_observability container;
  n_event_bus_us_east_1 -->|"Entrega eventos aceptados [EventBridge]"| n_replication_worker
  n_replication_worker -->|"Publica copia replicada [transporte durable]"| n_event_bus_us_east_2
  n_replication_worker -->|"Envía DLQ y errores de réplica [DLQ]"| n_observability
  n_replication_worker -->|"Emite marcas de replicación y lag [métricas]"| n_lag_monitor
  n_lag_monitor -->|"Reporta lag y antigüedad de aceptados [métricas]"| n_observability
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```

## Costos y qué falta por validar

No hay techo de costo formal ni precios oficiales validados; la comparación es de variables y escenarios relativos, no una factura:

- **Volumen y tamaño:** ~700.000 eventos/día, ~8 TPS promedio, pico 3x y crecimiento 2x a 12 meses. El tamaño real de evento es desconocido: con 1 KB son ~21 GB/mes; con el techo de 64 KB son ~44,8 GB/día y ~1,34 TB/mes por dirección/copia.
- **Variables que más mueven la aguja:** transferencia cross-region y retención en dos regiones; observabilidad (trazas/métricas/logs en dos cuentas); horas-persona de operar control plane, runbook y Game Days; standby templado 24x7; costos fijos de ARC/Global Endpoints o Port propio; costo esperado de una caída regional.
- **Palancas:** Outbox selectivo en dominios críticos, retención configurable, standby mínimo con arranque medido, ACK Nivel 2 sólo para dominios que lo exijan, claim-check para payloads grandes, revisión FinOps con precios reales.
- **Umbrales de pausa:** no pasar de Fase 1 sin capacidad asignada para control plane/guardias/Game Days; si el costo anualizado de C/E supera el presupuesto acordado sin reducir el riesgo esperado, revisar alcance u opción; si el costo de transferencia con el tamaño real supera el presupuesto, revisar retención/claim-check/opción.

## Alternativas y por qué no se eligen

- **Status quo endurecido:** mínimo run-rate cloud y foco en fiabilidad local, pero incumple Canary 90/10 y failover sin pérdida; toda su ventaja depende de relajar requisitos sin evidencia y mantiene el acoplamiento a us-east-1. Queda como Fase 0.
- **Dual Publish:** elimina el switch de publicación y mantiene el evento en ambas regiones, pero la escritura dual no es atómica, el switch se traslada al consumo con riesgo de split-brain, exige dedupe/fencing en cada consumidor y duplica costo/operación todo el tiempo.
- **Cell/Home:** publicación local y ownership explícito son atractivos, pero para ~8 TPS implican mucha complejidad operativa, transferencia/retención y migración riesgosa del camino de escritura de Pagos. Queda como objetivo norte condicionado (Fase 3).
- **Híbrido:** cierra los huecos de C y D y casi empata en la matriz; exige tres planos y un replicador propio probable. Es la Fase 2 natural si cambian los requisitos.

## Gaps declarados y cómo cerrarlos

| Tema a validar | Supuesto actual | Cómo se valida | Señal para revisar la decisión |
|---|---|---|---|
| Estado actual de Pagos | Región única, `PutEvents` directo sin Outbox; motor de datos no relevado | Relevamiento de arquitectura, motor de datos y publicadores | Si ya existe Outbox/CDC, baja el costo de C/D/E |
| Motor de datos y Outbox/CDC | Outbox debe vivir en el almacén transaccional real; DynamoDB Streams o RDS/Aurora + relay a validar | Relevamiento + PoC en flujo crítico midiendo latencia de escritura, lag, DLQ y operación | Si el mecanismo no es financiable u operable, revisar alcance, público de críticos o pasar a Híbrido |
| Detección y presupuesto de failover | Failover manual con señales de salud; sin umbrales ni MTTD confirmados | Taller SRE/negocio + Game Days con alarmas compuestas, sondas sintéticas, ARC/AWS Health y cronometraje por paso | Si detección/confirmación no cabe en RTO ≤15 min, ajustar señales o evaluar automatización con ARC/safety rules |
| Tamaño de evento | Techo 64 KB sin medición real; rango 1–256 KB | Telemetría p50/p95/máx de 30–90 días | Si el promedio es alto, transferencia/retención pueden dominar |
| Precios y costo | Sin precios oficiales ni techo financiero | Cotización AWS/FinOps y modelo relativo con tamaño real | Si el costo supera el umbral, revisar alcance u opción |
| Capacidades de ARC/Global Endpoints | ARC resuelve failover regional; Port puede requerirse para partición/home/época | PoC en cuentas separadas midiendo ruteo 90/10, partición y latencia | Si ARC no cubre partición/epoch, confirmar que hace falta Port y su costo |
| Replicación de aceptados | Replicador/transporte durable alcanza lag p95 ≤1 min/máx ≤5 min a pico 3x | Prueba de carga a ~24 TPS, fallo inyectado, DLQ y reconciliación por `event_id` | Si el lag o el costo no son aceptables, pasar a Híbrido o aceptar RPO mayor con firma |
| Capacidad del equipo | Equipo de plataforma puede operar control plane, standby y Game Days | Inventario de squads, on-call y capacidad; prototipo de SDK/plantillas | Si el equipo es chico, Fase 0/A reforzado en lugar de C Fase 1 |
| Seguridad/PCI/PII | Ausencia de requisitos no verificada; KMS/mínimo privilegio | Gate de Seguridad: IAM cross-account, KMS, auditoría, retención, alcance PCI | Sin gate aprobado no se replica producción a us-east-2 |
| RPO 0 por nivel | Supuesto de comparación RPO ≤5 min/RTO ≤15 min; lag p95 ≤1 min/máx ≤5 min | Taller con negocio y definición por nivel (bus/efecto/estado), medición end-to-end y reconciliación | Si exige RPO 0 en efecto/estado o RTO de segundos, revisar a Híbrido/Dual Publish |
| Write-partitioned / Active-Active por clave | Declarado como variante de Fase 3 (Cell/Home), no evaluado como opción separada | Requisito confirmado del sponsor + PoC de ownership por clave, rebalanceo, fencing y consumidores particionados | Si se exige, abrir evaluación específica de D/write-partitioned con hoja, PoC y posible sensibilidad; C Fase 1 no lo cubre |

## Preguntas abiertas para el sponsor / conversación

- ¿Cuál es el RPO/RTO real del negocio y qué significa RPO 0 por nivel (evento en bus, efecto aplicado, estado replicado)?
- ¿El Canary 90/10 es ventana transitoria, estado permanente o split por evento; se exige consumo local en us-east-2?
- ¿Se acepta la reinterpretación del standby como retención sin descarte destructivo?
- ¿Qué mecanismo de durabilidad de aceptados se financiará y con qué SLO de lag?
- ¿Cuál es el estado actual de Pagos, su motor de datos (DynamoDB o RDS/Aurora), tamaño real de evento, picos y presupuesto; ya existe Outbox/CDC?
- ¿Qué señales, umbrales, responsables y presupuesto de MTTD/confirmación se acuerdan para el failover manual dentro del RTO candidato de 15 min?
- ¿Hay requisitos PCI/PII/KMS/residencia y quién firma el gate de Seguridad?
- ¿Qué capacidad de plataforma/on-call hay para operar el control plane y los Game Days?
- ¿Se requiere Active/Active real por clave (write-partitioned) o procesamiento local en us-east-2, o alcanza con home único y failover?
- ¿Cuándo se activa Fase 2 (Híbrido) y Fase 3 (Cell/Home por clave) según los disparadores?

## Para la conversación de 1h

**Ideas que deberían quedar:** (1) el problema es multi-región con tres estados y un volumen moderado; (2) evaluamos cinco enfoques y la matriz da un empate técnico, no un ganador por 0,05; (3) la propuesta es una Fase 1 mínima de Active Routing con cimientos reutilizables y un roadmap C→E→D; (4) la durabilidad de aceptados, el fencing y la idempotencia son las condiciones técnicas reales; (5) los gaps son de validación con PoCs y gates, no de diseño sin resolver.

**Concesiones que conviene hacer temprano:** la frontera C/E es fina y si C3 se corrige a 2 por A34, E pasa a liderar 3,55 vs 3,45; el Canary no prueba la promoción del consumidor us-east-2; sin precios, tamaño real ni headcount no se puede afirmar que C sea más barata u operable que E; el status quo endurecido no es el estado actual.

**Preguntas para devolver al entrevistador:** ¿qué RPO/RTO y apetito de riesgo tiene Pagos?, ¿qué significa 90/10 y qué debe demostrar el Canary?, ¿cuál es la capacidad real del equipo de plataforma?, ¿qué evidencia de AWS/ARC y de replicación se acepta antes de invertir?

## Cobertura de las Preguntas Guía del intake (4.1–4.4)

| Pregunta puntual del intake | Dónde se responde en este documento |
|---|---|
| 4.1 Evaluación de opciones y trade-offs | «Qué evaluamos y qué decidimos», «Alternativas y por qué no se eligen» y matriz de sensibilidades del dossier. |
| 4.1 Decisión arquitectónica y estrategia evolutiva | «Qué evaluamos y qué decidimos», «Roadmap evolutivo C → E → D» y «Costos y qué falta por validar». |
| 4.2 Outbox + CDC y garantías de entrega | «Outbox + CDC y garantías de entrega» (incluye selección DynamoDB/RDS y PoC). |
| 4.2 Idempotencia, ordenamiento y Tablas Globales | «Idempotencia, ordenamiento y Tablas Globales» (incluye write-partitioned). |
| 4.2 Split-brain, lag de replicación y RPO/RTO | «Split-brain, lag de replicación y RPO/RTO», «Detección, confirmación y declaración de failover» y «Canary 90/10». |
| 4.3 Instrumentación y trazabilidad cross-region | «Instrumentación y trazabilidad cross-region» (envelope, propagación y medición de lag). |
| 4.3 Manejo de errores, DLQs y Game Days | «Manejo de errores, DLQs, Archives, Replay, Game Days y gobernanza de contratos». |
| 4.4 Abstracción y Developer Experience (DX) | «Abstracción y Developer Experience (DX)». |
| 4.4 Plan de rollout y migración por fases | «Plan de rollout y migración por fases» y «Roadmap evolutivo C → E → D». |

## Anexo mínimo de trazabilidad

Este documento es una versión presentacional derivada. Los artefactos de auditoría y decisión son:

- ADR: `05-adr.md` (ADR-0002, `accepted`).
- RFC canónico: `06-rfc.md` (`draft`).
- Brief y criterios: `00-brief.md` (R1–R20 y cobertura de Preguntas Guía 4.1–4.4).
- Evidencia y supuestos: `01-evidence.md` (E1–E16, A1–A51).
- Matriz, sensibilidades y rúbrica: `03-tradeoff.json`.
- Challenge y dissent: `04-challenge/round-1.md`, `04-challenge/dissent.md`.
- Modelo C4 y diagramas: `models/pagos-multiregion/c4.json`, `diagrams/pagos-multiregion/`.
- Defensa simulada local: `07-defense.md`.
- Trail y trazabilidad: `trail.jsonl`, `TRACE.md`.
- Fuente original en `intake/` (PDF de 4 páginas, SHA-256 registrado en el brief).
