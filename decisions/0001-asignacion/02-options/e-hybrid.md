---
option: E
title: "Híbrido — Active Routing + Outbox durable + replicación del bus activo al pasivo"
is_status_quo: false
---

# Opción E — Híbrido — Active Routing + Outbox durable + replicación del bus activo al pasivo

## Resumen

La Opción E combina dos ideas ya definidas en el dossier: el enrutamiento activo de productores y consumo single-active/home de **Active Routing / Global Endpoints** (E10) con la durabilidad de publicación y la réplica asíncrona entre regiones de **Cell/Home-based** (E11). El objetivo es conservar la simplicidad de un único consumidor activo por dominio y de un único punto de publicación activo, pero cerrar el hueco principal de Active Routing puro: eventos ya aceptados por el bus de la región activa que quedarían varados o inaccesibles si esa región falla antes de ser consumidos (observaciones de revisión humana).

En esta opción:

- Los productores escriben estado y un **Outbox transaccional** en la misma transacción, y publican mediante CDC/EventBridge Pipes contra el endpoint global activo (E10, E14). El Outbox retiene y reintenta la publicación hasta la confirmación definida; su durabilidad y recuperabilidad se replican o respaldan según el nivel de criticidad (A30).
- La plataforma mantiene un **replicador activo → pasivo** que copia asíncronamente los eventos aceptados por el bus activo hacia el bus de la región pasiva, con lag medible y observable (A38). La réplica cubre eventos aceptados pero todavía no consumidos.
- El consumo sigue siendo **single-active/home**: un consumidor activo por dominio aplica efectos de negocio; el consumidor de la región pasiva se mantiene tibio con estado replicado y en modo sombra/observación (sin efectos externos) hasta la conmutación (A31). El ownership y el routing se coordinan con época/fencing para evitar split-brain (A33, A34, A39).
- Se cubre el **hueco de standby** con dos mecanismos complementarios: probes sintéticos continuos de bajo costo y **switchovers programados** en ventanas controladas, con verificación de procesamiento, deduplicación y conciliación en us-east-2.

La opción no pretende RPO cero por defecto: propone un RPO acotado por el lag de replicación y por la política de confirmación del Outbox, y un RTO de standby tibio, ambos candidatos a validar (E16, E25, A6). A modo de candidatos iniciales: **RPO ≤ 5 minutos** para dominios estándar (mejorable con confirmación de replicación en eventos críticos) y **RTO ≤ 30 minutos** con consumidor standby tibio (A31), sujetos a PoC y Game Days.

## Cómo funcionaría

### 1. Publicación: Outbox + CDC contra el endpoint activo

1. **Escritura atómica estado + Outbox.** El dominio productor persiste el cambio de estado del pago y el registro de Outbox en la misma transacción. El mecanismo concreto depende de la persistencia real de Pagos, aún no confirmada (A5): DynamoDB Streams si es DynamoDB, o RDS/Aurora + CDC con EventBridge Pipes si es relacional (E14). A40 asume que Pagos puede adoptar Outbox + CDC sin reescritura mayor; esa es una condición de la opción, no un hecho.
2. **Publicación.** El despachador del Outbox publica en el endpoint global activo (EventBridge Global Endpoints + Route 53 ARC, E10, A28) con metadatos de trazabilidad y contrato: `payment_id`, `version`, `state`, `event_id`, `correlation_id`, `source_region`, `sequence_number`, `schema_version` (E17, E26). El endpoint activo en Normal es us-east-1.
3. **Confirmación definida.** La hoja distingue tres niveles, a elegir por dominio:
   - **ACK del bus activo (por defecto):** menor latencia; el Outbox marca enviado cuando el bus acepta. El evento pasa a depender de la replicación activo → pasivo; el RPO queda acotado por el lag de replicación.
   - **ACK de replicación (dominios críticos):** el Outbox no confirma hasta que el evento está durable en la región pasiva (bus pasivo o archivo replicado). Reduce el RPO a costa de latencia y de acoplamiento al plano de replicación.
   - **ACK de consumidor (conciliación):** recibo del consumidor activo para trazabilidad y cierre de conciliación; no es necesario para desacoplar productor y consumidor, y no se usa como camino crítico de publicación.
4. **Reintentos e idempotencia.** Reintentos con el mismo `event_id` y clave de idempotencia; el consumidor deduplica por `payment_id` + `version` (A7, E15). Fallos permanentes van a DLQ (E18) sin bloquear el resto de las particiones.
5. **Outbox durable y recuperable.** El Outbox se conserva hasta la confirmación definida y se elimina o archiva por política de retención. Si se replica con DynamoDB Global Tables u otro almacén replicado, su replicación es asíncrona/eventual (a validar en PoC); por tanto, la garantía de recuperación de eventos no confirmados en una caída regional debe validarse explícitamente (A42, A43). Para dominios críticos, la confirmación de replicación evita depender de que el Outbox local sobreviva.

**Routeo: Global Endpoints + ARC versus Port/Switch cacheado.** La opción usa Global Endpoints + ARC como mecanismo por defecto para enrutar la publicación y ejecutar el cambio de región, y evaluar el Port cacheado propio como alternativa o complemento (E27, A4, A28, A29). El Port/Switch cacheado sería preferible si se necesita: ownership por dominio con época/fencing, enrutamiento selectivo por dominio o por porcentaje de Canary, semántica que ARC no exprese directamente, o control de estado compartido entre productores y consumidores. Su costo es la ventana de caché con dos regiones potentialmente activas, la invalidación y la operabilidad (observaciones de revisión humana, A29). ARC/Global Endpoints reduce esa carga operativa, pero **no resuelve por sí solo el fencing del consumidor ni la propiedad del dominio**: la opción necesita un control de época/ownership compartido o integrado, y debe validar que safety rules y routing control no dejen una ventana con dos activos (A33).

### 2. Replicación del bus activo al pasivo

- **Qué se replica:** los eventos aceptados en el bus activo que todavía no fueron consumidos, más los que sí lo fueron para permitir replay/auditoría (E18). El punto canónico de replicación es el bus activo de cada dominio (respetando cuentas separadas de productores y consumidores, E24/A1); se debe definir en diseño si se replica el bus outbound, el inbound o ambos, y con qué reglas cross-account.
- **Mecanismo:** replicador propiedad de la plataforma que consume del bus activo y publica en el bus pasivo, o equivalente (regla cross-region, EventBridge Pipes, o Archive + Replay; el dossier no afirma replicación nativa de buses entre regiones, por lo que el mecanismo es un supuesto a validar con PoC en condiciones de carga y picos —A41—). No se asume que la replicación sea nativa ni instantánea.
- **Sin bucles:** cada evento replicado lleva marca de origen/replicación (`origin_region`, `replicated_from`, `event_id` original); el replicador ignora eventos ya replicados y solo existe un replicador activo en la dirección activa → pasiva. Al conmutar, la dirección se invierte y se protege con la misma época/fencing del control.
- **Lag y RPO:** se mide replicación por evento y por partición con `sequence_number` y timestamps (E17); alertas si el lag supera el SLO. RPO candidato: el lag de replicación más la ventana de eventos no confirmados que no estén recuperables. Para eventos críticos, la confirmación de replicación reduce la exposición.
- **DLQ y fallos de replicación:** los eventos que el replicador no pueda entregar van a una DLQ de replicación con alerta y reintento; no se descarta silenciosamente. Se debe validar que una DLQ en la región activa sea recuperable tras failover (archivado replicado o reproceso desde el Outbox).
- **Convivencia con el endpoint global:** el endpoint global decide dónde publican los productores; la replicación decide dónde hay copia para consumo y replay. Son dos planos coordinados por el mismo control de época: si el endpoint conmuta a us-east-2 antes de que el consumidor de us-east-2 esté activo, los eventos nuevos quedan retenidos en el bus de us-east-2; si el consumidor conmuta antes que el endpoint, no recibe eventos nuevos hasta que el enrutamiento cambie. La ventana de transición es tolerable si el bus es durable y el fencing impide que el consumidor viejo siga aplicando efectos.

### 3. Consumo single-active/home

- **Un consumidor activo por dominio**, en la región home (Normal: us-east-1). Aplica efectos de negocio, escribe su estado replica y su registro de idempotencia (E11, E15).
- **Consumidor standby en us-east-2:** recibe los eventos replicados y se mantiene tibio. La opción propone un modo **sombra/observación**: actualiza proyecciones y verifica deduplicación y conciliación sin invocar efectos externos de negocio (p. ej. no ejecuta llamadas de liquidación). Alternativa dentro de la opción: modo ack/descarte puro como en Cell/Home (E11), más simple y barato, pero deja el camino de procesamiento standby más frío y menos verificado. La elección de modo es por dominio y debe validarse contra el RTO objetivo (A31).
- **Estado replicado:** el estado de lectura y la deduplicación se replican a us-east-2 (DynamoDB Global Tables si se usa DynamoDB, con réplica asíncrona/eventual; evaluar consistencia fuerte multi-región solo si el dominio la exige, con su costo de latencia, conflictos y complejidad —E25, A5, A36—). La opción prefiere escritor único por `payment_id`/partición y escrituras condicionales con fencing antes que consistencia fuerte multi-región generalizada.
- **Fencing y ownership:** cada activación incrementa la época/lease; las escrituras del consumidor llevan token de fencing y el almacén rechaza escrituras de épocas viejas (A34, A39). El mismo control emite la señal de routing y el ownership. Esto reduce el split-brain, pero no elimina mágicamente la ventana de transición: la idempotencia y la deduplicación por versión son la última barrera.
- **Idempotencia y orden:** versionado `payment_id`/`version`/estado, dedupe por última versión aplicada (A7, E26); idempotencia de recepción separada del efecto de negocio (E15); SQS FIFO selectivo por `payment_id` solo para consumidores que no toleran desorden, recordando que el orden es a escala regional y que ir a DLQ lo rompe (A12, E26). Para el resto, versiones y descarte de versiones viejas.

### 4. Escenarios operativos

**Normal (100/0).** Todos los productores de us-east-1 publican contra el endpoint activo de us-east-1; los consumidores activos están en us-east-1; la plataforma replica los eventos al bus de us-east-2; el consumidor de us-east-2 corre en modo sombra/observación. Probes sintéticos recorren periódicamente el camino productor → bus → réplica → standby sombra y miden latencia, lag y deduplicación.

**Canary (90/10).** El dominio consumidor principal mantiene home en us-east-1. El 90% de los eventos se originan en productores de us-east-1 y publican localmente; el 10% restante se origina en productores de us-east-2 y, por defecto, publica **cross-region** contra el endpoint activo de us-east-1 (E7, E10, A32). La réplica copia todos los eventos aceptados, incluidos los originados en us-east-2, de vuelta al bus pasivo de us-east-2: es un “boomerang” cross-region que debe evaluarse en latencia y costo (A48). El consumidor activo sigue siendo us-east-1 y el de us-east-2 no aplica efectos de negocio; la deduplicación por `event_id`/`payment_id`+versión evita efectos dobles si un evento llega por réplica y también por reintento del Outbox local. Si el 90/10 se interpreta de otra forma (p. ej. porcentaje de productores o de tráfico, A8), el diseño debe ajustar el enrutamiento; no se asume una única lectura.

**Failover regional (us-east-1 degradado/caído).** Secuencia propuesta:
1. Detección de fallo con health checks de ARC/safety rules o mecanismo de control (A33).
2. Fence de la época del consumidor activo en us-east-1 (las escrituras de la época vieja son rechazadas si la región todavía responde parcialmente).
3. Conmutación del endpoint global hacia us-east-2.
4. Activación del consumidor de us-east-2 con época nueva: a partir de ese momento aplica efectos de negocio, drenando primero los eventos replicados pendientes y continuando con los nuevos.
5. Productores: los Outbox no confirmados reintentan contra el nuevo endpoint; los eventos ya confirmados en bus activo que estén replicados son consumidos desde el bus pasivo; los eventos aceptados y no replicados son la exposición de RPO acotada al lag (o eliminada para dominios con confirmación de replicación).
6. Replay desde Archive/Replay y DLQ si hay huecos o eventos en cuarentena (E18); conciliación de estado por `payment_id` y versión; verificación de recuentos y alertas.
7. Cierre con reporte de eventos reconciliados, descartados por versión y pendientes; auditoría de la época.

**Retorno/failback.** Solo como **switchover programado**: se verifica que us-east-1 está sano, que la replicación hacia us-east-1 está al día o que el lag es aceptable, se fencea la época activa en us-east-2, se conmuta el endpoint, se activa el consumidor de us-east-1 con época nueva, se drena la réplica y se concilia. us-east-2 vuelve a modo standby. No se admite doble activo permanente ni failback automático sin verificación.

**Partición de red sin fallo total.** Si ambas regiones se ven sanas pero no se comunican, la regla de safety de ARC debe impedir dos activos; si el mecanismo no puede garantizarlo en todos los casos, la opción degrada a un lado fenced (se elige disponibilidad o consistencia según dominio). Esta es una decisión explícita a validar con Game Day.

### 5. Cubrir el hueco de standby: probes sintéticos y switchovers programados

**Probes sintéticos continuos.** Eventos con `correlation_id` sintético, prefijo de aislamiento y flag `is_synthetic`, publicados periódicamente por un tenant/lane de plataforma a través del mismo endpoint, bus, replicador y consumidor standby (o un consumidor sintético equivalente en us-east-2). No deben generar efectos de negocio: tablas, claves de idempotencia y DLQ sintéticas o prefijas, y filtros que impidan que se mezclen con pagos reales. Verifican: salud del enrutamiento, latencia end-to-end, lag de replicación, funcionamiento del dedupe sombra y capacidad de respuesta del standby. Criterios de aceptación: latencia dentro del SLO, lag por debajo del umbral, cero contaminación de datos/alertas de producción, y resolución automática de fallos con alerta al equipo.

**Switchovers programados.** Con periodicidad a definir por dominio (candidato: mensual o trimestral para dominios críticos), en ventana de bajo tráfico y con aprobación humana registrada: se conmuta el ownership/endpoint a us-east-2 durante un intervalo controlado, se inyectan eventos sintéticos y, si el dominio lo permite, se procesa una porción controlada de eventos reales; se verifica que el consumidor de us-east-2 procesa, deduplica, concilia y responde dentro del RTO, y se vuelve a us-east-1 con el procedimiento de failback. Prechecks automatizados (lag de réplica en cero o acotado, estado replicado al día, health checks, versiones de contrato compatibles); aprobación humana para el corte; rollback automatizable y reversible. Costo: bajo en infraestructura si la frecuencia es baja, alto en coordinación y riesgo operativo si se hace sobre producción sin aislamiento. La opción requiere tratar estos ensayos como Game Days formales (E18), empezando por dominios no críticos y midiendo RTO/RPO reales.

### 6. Migración progresiva

Sin interrumpir la operación actual de Pagos (E20, A9): (1) acordar contratos, versionado y Schema Registry; (2) adoptar Outbox + CDC en un dominio/productor piloto, en dual-run con el mecanismo actual; (3) hacer idempotente al consumidor y versionar eventos; (4) habilitar replicación activo → pasivo y consumidor standby sombra con probes sintéticos; (5) incorporar Global Endpoints/ARC o Port para el enrutamiento y el fencing; (6) ejecutar switchovers programados y Game Days; (7) expandir squad por squad mediante SDK/middleware e IaC que encapsulan Port, idempotencia, publicación y validación (E19). Cada fase es reversible con feature flags y no cambia el contrato de negocio.

## Costos

No hay presupuesto ni plazo numérico fijado (E23, A2), por lo que corresponde un modelo de costo relativo a validar en PoC y con FinOps; a continuación, los conductores de costo al volumen actual (~700.000 eventos/día, ~8 TPS promedio, E2, A3):

- **EventBridge base:** el dossier lo señala como de costo moderado/bajo (E2). La opción mantiene dos regiones y buses duplicados por cuenta (E24), más eventos de replica y archives; el volumen es bajo en términos absolutos, pero se duplica el almacenamiento y el tráfico.
- **Tráfico cross-region y “boomerang” de Canary:** el 10% de eventos originados en us-east-2 viaja a us-east-1 y vuelve replicado a us-east-2. En Normal, la réplica cruza una vez por evento. Es el principal costo variable a medir (A48).
- **Replicación y CDC:** invocaciones de Streams/Pipes/Lambda del Outbox y del replicador, más almacenamiento de Outbox y reintentos. A 8 TPS promedio el cómputo es acotado, pero los picos (no especificados, A3) y la retención definen el costo.
- **Global Endpoints + ARC versus Port cacheado:** ARC tiene costo de routing control y health checks; el Port propio traslada el costo a desarrollo, caché, almacén de control y operación (A4, A28, A29). La opción usa ARC por defecto y reserva el Port para casos que lo justifiquen; la comparación económica debe hacerse en PoC.
- **Persistencia e idempotencia:** DynamoDB Global Tables (si aplica) duplica almacenamiento y escrituras replicadas; la consistencia fuerte multi-región, si se evaluara, agregaría latencia y complejidad de coordinación (E25, A36). El registro de idempotencia con TTL y la conciliación tienen costo de almacenamiento y lectura.
- **Consumidor standby tibio:** aunque no aplique efectos de negocio, consume réplica y actualiza proyecciones; es el precio de un RTO de 15–30 minutos (A31). Un standby frío sería más barato pero con RTO mayor y más riesgo de verificación.
- **Observabilidad:** trazas por `correlation_id`, métricas de lag, logs y dashboards en dos regiones y dos cuentas pueden costar tanto o más que el bus al volumen actual; el muestreo y la retención deben diseñarse con cuidado (E17, E5).
- **DLQ, Archive, Replay y Schema Registry:** almacenamiento y retención (E18); bajo a este volumen, pero con costo operativo de gobierno.
- **Costo humano y operativo:** 5–6 developers senior (E23) con tres planos que operar (Outbox/CDC, enrutamiento/ARC, replicación/fencing) y dos regiones. La inversión principal es tiempo de ingeniería y riesgo operativo, mitigado por SDK/IaC (E19) y automatización de runbooks. Frente a Dual Publish, esta opción evita que cada productor publique dos veces; frente a Cell/Home, mantiene a los productores apuntando a un endpoint activo en lugar de publicar localmente (E9, E11). El ahorro o sobrecosto frente a esas alternativas depende de la madurez de los equipos y del costo de replicación, y debe validarse.

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Split-brain entre enrutamiento y ownership (dos regiones “activas”) | Procesamiento duplicado, corrupción de estado, pagos duplicados | Control único de época/lease que gobierna endpoint y consumidor; safety rules de ARC; fencing en escrituras; dedupe por `payment_id`+versión; runbook de transición y Game Days (A33, A34, A39) |
| Eventos aceptados por el bus activo y no replicados al fallar la región (RPO) | Pérdida de eventos en tránsito (E8) | Confirmación de replicación para eventos críticos; Outbox retenido hasta confirmación y recuperable; Archive/Replay; SLO de lag con alertas; RPO candidato explícito y validado (A42, A43) |
| Replicación asíncrona del Outbox o del estado con lag no acotado | Reintentos duplicados o pérdida de última versión | Medir y alarmar lag por partición; confirmación por dominio; conciliación post-failover; idempotencia de efecto en consumidor y claves de idempotencia hacia sistemas externos (E15, A38) |
| Bucles de replicación | Tormenta de eventos, costos, desorden | Metadatos de origen y marca de replicado; un solo replicador activo por dirección; el replicador ignora eventos replicados; épocas controlan la dirección |
| Duplicados y desorden durante failover/Canary | Efectos dobles, versiones viejas aplicadas | Versionado por `payment_id`, dedupe por última versión, escrituras condicionales; SQS FIFO selectivo solo para consumidores que lo requieren, con advertencia de DLQ (A7, A12, E26) |
| Replicación nativa no disponible o con límites (eventos/throughput) | Lag o pérdida de cobertura | PoC del mecanismo elegido (regla/Pipes/Archive); pruebas a picos; capacidad y backpressure; fallback a Archive+Replay; monitoreo de DLQ de replicación (A41) |
| Dependencia de ARC/Global Endpoints: health checks imprecisos, flapping, límites de cuentas | Failover erróneo o lento | Afinar health checks; safety rules; validar A28; tener mecanismo alternativo con Port/Switch cacheado o runbook manual |
| Costos de observabilidad, tráfico cross-region y standby tibio por encima de lo previsto | Presupuesto y complejidad crecientes sin valor proporcional | Modelo de costo por dominio, muestreo, retención acotada, alarmas de costo; revisar costo por fase y comparar con alternativas |
| Consumidor standby “caliente” pero no verificado | RTO incumplido en failover real | Switchovers programados con aprobación humana; probes sintéticos continuos; medición de RTO/RPO real; rollback y runbooks |
| Contaminación de datos/alertas por eventos sintéticos | Conciliación sucia, incidentes falsos | Namespace, header, particiones y tablas aisladas; filtros y purga; IDs sintéticos irreconciliables con pagos reales; monitoreo separado |
| Switchovers programados afectan producción | Incidente en ventana controlada | Bajo tráfico, prechecks automatizados, aprobación humana, dominios no críticos primero, feature flags, rollback y timebox |
| Adopción de Outbox+CDC en persistencia actual | Retrabajo o bloqueo de migración | PoC por persistencia, adaptador por dominio, dual-run con el flujo actual, migración por squad (A5, A9, A40) |
| Sobrecarga del equipo de 5–6 seniors | Retraso, deuda operativa | Plataforma que provee SDK/middleware e IaC; fases, ownership claro, automatización de runbooks, alcance inicial acotado a dominios críticos |

## Capacidades y limitaciones

**Capacidades**

- **Resiliencia (C1):** cubre eventos aceptados pero no consumidos mediante réplica + replay + Outbox, y eventos no aceptados mediante reintentos del Outbox. Ofrece un RPO/RTO explícito y medible, con standby tibio (A31) y switchovers verificados (E16).
- **Consistencia e idempotencia (C2):** el consumo single-active/home evita conflictos de escritura concurrente entre regiones; el versionado por `payment_id` y el dedupe por última versión resuelven duplicados y desorden; fencing evita escritores viejos. El orden regional se preserva mejor que en activo-activo.
- **Costo y simplicidad operativa (C3):** al volumen actual el bus es de costo moderado/bajo (E2); evita doble publicación en cada productor y mantiene una sola ruta de consumo activa. A cambio, agrega replicador y standby.
- **Desacoplamiento y DX (C4):** los productores publican contra un endpoint lógico y no conocen la topología ni la región activa; el SDK/IaC encapsula Outbox, idempotencia y publicación (E19). El consumo no cambia de contrato al conmutar.
- **Observabilidad y gobernanza (C5):** metadatos de trazabilidad (E17), lag medible, DLQ, Archive, Replay, Schema Registry y Game Days (E18); conciliación por versión y `correlation_id`.
- **Evolutividad y migración (C6):** se adopta por dominio/squad, con dual-run y feature flags; no exige reescribir la operación actual de Pagos (E20). Si en el futuro se requiere procesamiento local en us-east-2, el ownership por dominio y la réplica existente son base para evolucionar hacia Cell/Active/Active.

**Limitaciones**

- **RPO no es cero por defecto:** la replicación es asíncrona; el RPO depende del lag y de la política de confirmación. Los eventos aceptados y no replicados en la región que falla son una pérdida potencial acotada, salvo confirmación de replicación.
- **No es Active/Active de negocio:** en Normal y Canary el consumo activo sigue en us-east-1; us-east-2 es standby tibio, no procesa negocio. Si el requisito fuera capacidad de escritura local o baja latencia en us-east-2 en Normal, esta opción no lo satisface sin evolucionar.
- **Complejidad de tres planos coordinados:** Outbox/CDC + enrutamiento/ARC + replicación/fencing. Exige disciplina operativa y automatización; con 5–6 seniors es el principal desafío de entrega.
- **Dependencia de supuestos no validados:** replicación disponible y con lag aceptable (A41), RPO/RTO (A6), ARC/Global Endpoints (A28), Outbox adoptable (A40), standby tibio en RTO (A31).
- **Costo de standby y observabilidad:** mantener us-east-2 tibio y trazabilidad completa en dos regiones tiene costo no trivial aun con bajo volumen.
- **Consistencia fuerte multi-región no viene gratis:** si un dominio la requiere, debe evaluarse aparte; el diseño base prioriza escritor único y fencing (A36, E25).

## Evidencia y supuestos

**Hechos citados (E#)**

- E1: operación multi-región Active/Active y Active/Standby us-east-1/us-east-2 para HA, resiliencia y Canary 90/10.
- E2: Pagos ~700.000 eventos/día (~8 TPS promedio) con EventBridge y serverless/distribuido; costo moderado/bajo en EventBridge.
- E3: objetivo de plataforma y patrones cross sin pérdida, sin duplicados desordenados y sin acoplar lógica de negocio a topología.
- E4: entregable de evaluación comparativa y arquitectura objetivo ante Head de Tecnología y referentes.
- E5: cobertura exigida de trade-offs, idempotencia/orden, gobernanza de contratos, costos al volumen, failover con RPO/RTO, descubrimiento, observabilidad distribuida y rollout por fases.
- E6/E7/E8: estados Normal 100/0, Canary 90/10 y failover regional sin pérdida de eventos en tránsito ni corrupción de estado.
- E9: definición de Dual Publish (otra alternativa).
- E10: definición de Active Routing / Global Endpoints; en Canary 90/10 los productores de us-east-2 publican cross-region o localmente según endpoint activo; consumidores de us-east-2 standby.
- E11: definición de Cell/Home-based con publicación local, Outbox+CDC en dominios críticos, réplica asíncrona y consumidor home/standby.
- E12/E13: necesidad de analizar pros/contras y modos de falla, y proponer arquitectura objetivo o evolución por fases.
- E14: Outbox + CDC en AWS (DynamoDB Streams / RDS + EventBridge Pipes) y qué problema resuelve.
- E15: idempotencia real, escrituras concurrentes en DynamoDB Global Tables y orden fuera de secuencia con versiones.
- E16: estimar RPO/RTO por enfoque y evitar pérdida/duplicación en la ventana de conmutación.
- E17: metadata (`correlation_id`, `source_region`, `sequence_number`, `schema_version`) para trazabilidad y replication lag.
- E18: DLQ, EventBridge Archives, Replay, Game Days y Schema Registry/retrocompatibilidad.
- E19: encapsular Port, idempotencia, publicación y validación en SDK/middleware/IaC para adopción squad-by-squad.
- E20: plan de migración progresivo sin interrumpir la operación actual de Pagos.
- E21: diagrama de referencia con cuentas separadas, buses por región, reglas cross-account y estado de región activa/home.
- E23: equipo de 5–6 developers senior; sin presupuesto/plazo numérico indicado.
- E24: cuentas AWS separadas para productores y consumidores.
- E25: evaluar persistencia; si DynamoDB, evaluar strong consistency multi-región; RPO/RTO a proponer y validar.
- E26: no todos los consumidores requieren orden; versionado y dedupe por última versión; SQS FIFO por `payment_id` con orden regional y ruptura por DLQ.
- E27: evaluar trade-off Port/estado cacheado vs EventBridge Global Endpoints + Route 53 ARC.
- E28: sin restricción regulatoria que impida replicar entre us-east-1 y us-east-2.

**Supuestos existentes utilizados (A#)**

- A1: cuentas separadas y reglas cross-account (validado).
- A2: sin presupuesto/plazo numérico; equipo 5–6 senior.
- A3: ~8 TPS promedio; picos no especificados.
- A4: trade-off Port cacheado vs Global Endpoints + ARC (abierto).
- A5: persistencia de Pagos no confirmada; evaluar DynamoDB (Global Tables, consistencia fuerte multi-región) y RDS/Aurora + Pipes (abierto).
- A6: RPO/RTO no fijados; proponer y validar (en validación).
- A7: no todos los consumidores requieren orden; versionado y dedupe por última versión (en validación).
- A8: significado del 90/10 (abierto).
- A9: operación actual puede mantenerse sin corte durante la migración (abierto).
- A11: sin restricción regulatoria (validado).
- A12: SQS FIFO por `payment_id`: orden regional, DLQ rompe orden (abierto).
- A24: estado home replicable multi-región y legible durante caída de us-east-1.
- A28: EventBridge Global Endpoints + ARC enrutan y replican con lag/costos aptos (PoC).
- A29: Port/Switch cacheado propio con época, TTL, invalidación y escritura condicional operable.
- A30: Outbox durable/replicado retiene y reintenta contra la nueva región activa tras failover.
- A31: consumidores standby tibios con estado replicado, activación en RTO 15–30 min.
- A32: publicación cross-region desde us-east-2 aceptable en latencia/disponibilidad/costo; sin requisito de procesamiento local.
- A33: conmutación coordinada con ARC/safety rules o runbook sin split-brain en RTO.
- A34: consistencia/control de concurrencia con versiones, escrituras condicionales y fencing o almacén alternativo.
- A36: escritor único por `payment_id`/partición o conflicto con consistencia fuerte multi-región.
- A38: replicación asíncrona activo → pasivo sostiene SLO de lag en Normal/Canary/picos y es observable.
- A39: ownership con época/lease y fencing, staleness acotada, sin split-brain.
- A40: Pagos adopta Outbox + CDC sobre persistencia actual sin reescritura mayor; consumidores idempotentes y última versión replicable.

**Supuestos nuevos registrados en `01-evidence.md` (A#):** A41 (existe mecanismo de replicación activo → pasivo sin bucles, con lag medible y sostenible en Normal, Canary y picos), A42 (política de confirmación del Outbox y RPO candidato ≤ 5 min estándar / confirmación de replicación para críticos son sostenibles), A43 (Outbox retenido y recuperable cubre la ventana de failover sin pérdida no acotada), A44 (control único de época/fencing puede gobernar ARC/Global Endpoint y ownership de consumidores sin dos activos), A45 (modo sombra del standby mantiene estado útil sin efectos externos y sin procesar dos veces al activarse), A46 (probes sintéticos y switchovers programados son aislables, aceptables en producción y económicamente razonables), A47 (costo total de réplica, standby, observabilidad y operación es aceptable al volumen actual frente al riesgo evitado), A48 (el “boomerang” cross-region de Canary es tolerable en latencia y costo).

## Steelman: la mejor versión a favor de la opción

La mejor versión de esta opción sostiene que es el punto de equilibrio más defendible entre las alternativas puras:

1. **Corrige la debilidad fatal de Active Routing sin pagar el precio de Active/Active.** Active Routing puro acepta eventos en el bus activo y, ante un failover, los eventos ya aceptados pueden quedar varados; además, el caché de routing puede dejar dos regiones activas. Esta opción agrega Outbox durable y replicación del bus activo al pasivo, de modo que todo evento aceptado tiene una segunda oportunidad de ser consumido en la región pasiva, y todo evento no aceptado sigue en el Outbox para reintentar contra el nuevo endpoint.
2. **Evita la complejidad de Dual Publish y de Cell/Home-based.** No obliga a cada productor a publicar dos veces (E9) ni a publicar localmente y asumir replicación asíncrona en cada dominio consumidor (E11). Los productores siguen usando un endpoint lógico; la plataforma se hace cargo de la réplica y del fencing. El consumo conserva un único activo por dominio, lo que elimina conflictos de escritura concurrente entre regiones y facilita el orden regional.
3. **Aprovecha el volumen y el costo actual.** Con ~700.000 eventos/día y ~8 TPS (E2), la componente EventBridge es de costo moderado/bajo; el gasto adicional de una réplica y de un standby tibio es pequeño en comparación con el costo de perder o duplicar pagos, y menor que el de sostener dos regiones completamente activas. No hay presupuesto fijado, pero tampoco un plazo que obligue a la solución más barata a corto plazo (E23).
4. **Da un RPO/RTO honesto y verificable.** En lugar de prometer cero pérdida sin prueba, define un RPO acotado por el lag de replicación y un RTO de standby tibio (A31), y los valida con probes sintéticos y switchovers programados. El hueco de standby se convierte en una capacidad ejercitada, no en una hipótesis.
5. **Es la opción que mejor madura hacia el futuro.** Si el negocio luego exige procesamiento local en us-east-2 o Active/Active, el ownership por dominio, la época/fencing, el Outbox y la réplica ya están en producción como cimientos; no se descarta la inversión. Si no lo exige, se queda en una arquitectura más simple que un Active/Active completo.
6. **Gobernanza y DX fuertes.** Metadatos E17, Archive/Replay, Schema Registry, DLQ y Game Days (E18) más SDK/IaC (E19) permiten que los squads consuman la plataforma sin acoplarse a la topología, cumpliendo el objetivo de E3 y el despliegue progresivo sin cortar Pagos (E20).

En síntesis: la opción asume que la combinación de single-active/home, Outbox durable y réplica del bus es suficiente para alcanzar un RPO/RTO competitivo al volumen actual, sin la complejidad de conflictos multi-región ni el costo de doble publicación, y con un camino de evolución claro hacia escenarios más exigentes.

Esta opción puede verse como la **etapa desplegable inicial de Cell/Home**: reutiliza Outbox/CDC, versionado/idempotencia, época/fencing, Port/ownership, replicación, standby sombra y switchovers; el paso posterior a Cell/Home consistiría en habilitar publicación local por región y ownership particionado por clave (cada pago con home) solo si el requisito exige procesamiento local en us-east-2 o Active/Active literal (E29, E30, A51).

## ¿Qué tendría que ser verdad para que esta opción gane?

- **Replicación activo → pasivo viable y observable:** debe existir un mecanismo (regla cross-region, Pipes, Archive/Replay o equivalente) que copie eventos del bus activo al pasivo sin bucles, con lag medible y SLO sostenible en Normal, Canary y picos (A38, A41).
- **RPO/RTO candidatos validados:** que el RPO acotado por el lag (y por la confirmación de Outbox/replicación en críticos) y el RTO de 15–30 minutos con standby tibio se demuestren en PoC y Game Days (A6, A31, A42).
- **Outbox adoptable en Pagos sin reescritura mayor:** que la persistencia actual permita Outbox + CDC con DynamoDB Streams o RDS/Aurora + Pipes según corresponda, sin interrumpir la operación (A5, A40, A9).
- **Control único de routing y ownership:** que ARC/Global Endpoints o el Port cacheado puedan coordinar el enrutamiento de publicación y el ownership del consumidor con época/fencing, sin split-brain en la ventana de conmutación y dentro del RTO (A28, A29, A33, A34, A39, A44).
- **Standby tibio útil y verificable:** que el consumidor de us-east-2 pueda mantener estado replicado en modo sombra sin efectos de negocio y activarse sin doble procesamiento, y que los switchovers programados más eventos sintéticos validen el camino con costo y riesgo aceptables (A24, A31, A45, A46).
- **Cross-region aceptable en Canary:** que los productores de us-east-2 puedan publicar cross-region al endpoint activo en us-east-1 sin incumplir latencia/disponibilidad/costo, y que el “boomerang” de réplica sea tolerable (A32, A48, A8).
- **Costo total razonable:** que el costo de réplica, buses duplicados, standby, observabilidad y operación sea aceptable al volumen actual y frente al riesgo evitado (E2, E23, A47), aunque no haya presupuesto numérico fijado.
- **Equipo suficiente con automatización:** que 5–6 seniors, apoyados por SDK/IaC y runbooks, puedan operar los tres planos sin comprometer el time-to-market ni la operación actual (E19, E23).
- **Sin restricción regulatoria:** que replicar datos y eventos entre us-east-1 y us-east-2 siga siendo aceptable (E28, A11).
- **Que los consumidores toleren single-active/home:** que ningún dominio crítico exija en Normal escritura/procesamiento local en us-east-2 ni orden global fuera de la región activa; si lo exigiera, la opción necesitaría evolucionar hacia Cell/Active/Active (E7, E10, A32).

## Objeciones: por qué podría ser descartada

1. **Complejidad operativa desproporcionada para 5–6 seniors.** La opción opera simultáneamente un plano de Outbox/CDC, un plano de enrutamiento global con health checks y safety rules, y un plano de replicación/fencing con dos regiones y dos cuentas. Cada plano agrega modos de falla; el riesgo de que la complejidad supere el beneficio al volumen actual (~8 TPS) es real. Un Active Routing con Outbox y Archive/Replay, o un Cell/Home-based más acotado, podrían lograr un RPO/RTO similar con menos piezas.
2. **El RPO sigue siendo un hueco no eliminado, solo acotado.** La réplica es asíncrona y el Outbox puede replicarse de forma eventual; si us-east-1 cae justo después de aceptar un evento y antes de replicarlo, ese evento se pierde salvo confirmación de replicación. Para pagos críticos, “RPO ≤ 5 minutos” puede ser inaceptable, y forzar confirmación de replicación en todos los eventos convierte a la opción en una arquitectura sincrónica cross-region con latencia y disponibilidad peores. El Outbox replicado puede compartir el mismo lag que el resto del almacén.
3. **Depende de supuestos no validados de ARC/Global Endpoints y de la replicación.** El dossier no demuestra que Global Endpoints + ARC cubran fencing de consumidor, ownership por dominio, routing de Canary y replicación con el lag y costo necesarios (A28, A4). Tampoco demuestra que EventBridge replique buses entre regiones de forma nativa; si hay que construir un replicador custom con DLQ, orden, bucles y backpressure, el costo y el riesgo aumentan. Un Port/Switch cacheado propio reintroduce la ventana de dos regiones activas señalada por la revisión humana.
4. **La ventana de conmutación sigue siendo peligrosa.** Aunque haya fencing, entre la detección del fallo, el cambio de routing and la activación del consumidor de us-east-2 existen instantes con productores publicando en una región y consumidores aún no activos, o con el consumidor viejo aplicando efectos si la región está degradada pero responde. La deduplicación y la conciliación pueden detectar daños posteriores, pero no garantizan un RPO/RTO limpio; los eventos externos con efectos secundarios (liquidaciones) requieren idempotencia en el destino, fuera del control de esta arquitectura.
5. **Canary 90/10 encarece y complica el camino normal.** Obligar a los productores de us-east-2 a publicar cross-region hacia us-east-1 crea un “boomerang” de eventos de vuelta a us-east-2 vía réplica, con latencia y costo adicionales, sin procesamiento local. Si el objetivo del 90/10 es validar capacidad operativa en us-east-2 o acercar cómputo a esa región, esta opción no lo logra en Normal; Cell/Home-based o Dual Publish podrían ser más directos según el significado real del 90/10 (A8).
6. **El hueco de standby no se cierra gratis.** Los switchovers programados tocan producción, requieren aprobación humana, ventanas controladas y coordinación entre equipos; si se hacen poco frecuentes, el standby vuelve a ser “teórico”; si se hacen frecuentes, el costo operativo y el riesgo de incidentes crecen. Los eventos sintéticos verifican transporte y deduplicación, pero no sustituyen el procesamiento real con volumen y estado reales; el modo sombra puede divergir sin que se note hasta el failover.
7. **Puede quedar dominada por alternativas más simples o más completas.** Si la conciliación desde el Outbox y el Archive/Replay alcanzan para recuperar eventos varados, la replicación del bus activo al pasivo puede ser redundante. Si se necesita Active/Active con procesamiento local y baja latencia en ambas regiones, esta opción se queda corta frente a Dual Publish o Cell/Home-based con réplica y ownership bien resueltos (E9, E11). Si se necesita RPO muy bajo en críticos, la consistencia fuerte multi-región y el escritor único por partición (A36) agregan complejidad que la opción evita al costo de un RPO mayor.
8. **Costo oculto en observabilidad y duplicación.** A dos regiones y dos cuentas, duplicar buses, archives, métricas, trazas y registros de idempotencia puede costar más que el bus base (E2); a bajo TPS, el peso relativo de la operación y el costo fijo de ARC, standby y observabilidad puede erosionar el argumento de simplicidad económica.
