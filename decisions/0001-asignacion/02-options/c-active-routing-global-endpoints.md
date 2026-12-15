---
option: C
title: "Active Routing / Global Endpoints — enrutamiento a la región activa"
is_status_quo: false
---

# Opción C — Active Routing / Global Endpoints — enrutamiento a la región activa

## Resumen

La Opción C mantiene una **única región activa/home** para publicación y consumo, y resuelve la topología en una capa de enrutamiento en lugar de dentro de la lógica de negocio (E3, E10). Los productores publican siempre contra la región activa: o bien consultando un **Port/Switch cacheado propio**, o bien usando **EventBridge Global Endpoints + Route 53 Application Recovery Controller (ARC)**. Los consumidores activos permanecen en la región home; los de la región secundaria quedan en standby sin recibir tráfico en estado normal (E10).

En Normal 100/0 todo opera en us-east-1 (E6). En Canary 90/10, el 10% de los eventos originados en productores de us-east-2 se publica cross-region hacia el endpoint activo en us-east-1 —o localmente si el endpoint activo cambiara—, mientras el consumidor home sigue en us-east-1 (E7, E10). En failover, la región activa conmuta a us-east-2, los productores redirigen su publicación, el consumidor standby se activa y los eventos en tránsito deben recuperarse o reproducirse sin pérdida ni corrupción (E8, E16).

La opción prioriza un modelo operativo simple —un solo consumidor activo, una sola dirección de escritura efectiva— a cambio de aceptar una **ventana de conmutación controlada**, dependencia de la capa de routing/control y la necesidad de resolver explícitamente la durabilidad de eventos aceptados por la región activa antes del switch. Como candidatos a validar (A6), y no como garantías: RPO 0 para eventos retenidos en un Outbox durable/replicado y RPO acotado por el lag de replicación —objetivo candidato ≤ 30 s— para eventos ya aceptados por el bus activo; RTO candidato 15–30 min con standby warm y switch automatizado o con aprobación humana, mayor si el standby es frío o el runbook es manual.

## Cómo funcionaría

### 1. Concepto y componentes

- **Fuente de verdad de región activa/home:** un estado compartido que indica región activa, época monotónica (*epoch*), configuración de canary y estado de salud. Ese estado coordina tanto la publicación de productores como la activación de consumidores; no se delega a cada squad.
- **Port de publicación en SDK/middleware:** interfaz estable de publicación que encapsula endpoint, región activa, reintentos, circuito abierto, idempotencia, outbox y metadata (E19). Los squads no conocen topología ni nombres de región; sólo invocan el Port (E3).
- **Topología de buses y cuentas:** cuenta productora con bus outbound por región y cuenta consumidora con bus inbound por región, unidas por reglas cross-account same-region (A1, E24). En estado Normal, el camino activo es `outbound R1 → inbound R1 → consumidor home R1`; el camino de us-east-2 existe pre-aprovisionado vía IaC pero no recibe tráfico.
- **Estado del consumidor:** persistencia replicada hacia la región standby para que el consumidor pueda activarse con estado consistente. Si se usa DynamoDB, se debe evaluar explícitamente la consistencia fuerte multi-región y las escrituras condicionales (E25, A5); no se asume resuelto.
- **Observabilidad y gobierno:** envelope con `correlation_id`, `source_region`, `sequence_number`, `schema_version`, `paymentId`, `version`, `state` e idempotency key (E15, E17, A7); DLQs, Archives, Replay, Game Days y Schema Registry/retrocompatibilidad (E18).

### 2. Variantes de implementación dentro de la Opción C

**C1 — Port/Switch cacheado propio**
- Un almacén de configuración mantenido por la plataforma guarda `active_region`, `epoch`, salud y parámetros de canary. Las actualizaciones usan escritura condicional o mecanismo equivalente para evitar dos activos simultáneos.
- El SDK de productores mantiene una caché local de la configuración con TTL corto y, si es posible, invalidación push. Cada evento lleva la época percibida y `source_region`.
- Ante un switch, la plataforma incrementa la época y cambia la región activa. Los productores refrescan la caché, abren circuito hacia la región degradada y reintentan contra la nueva región activa usando el Outbox.
- Los consumidores validan la época y sólo procesan cuando coinciden con su rol de home activo; un consumidor standby rechaza o postponen eventos de una época obsoleta.
- Fortalezas: control total del mecanismo, independencia de límites de un servicio administrado y posibilidad de operar en cuentas separadas. Costos: construir y mantener control plane, SDK, invalidación, fencing y pruebas de split-brain (A29).

**C2 — EventBridge Global Endpoints + Route 53 ARC**
- Los productores publican contra un endpoint global estable, con endpoints primario y secundario en us-east-1/us-east-2; ARC y sus routing controls definen cuál está activo, con health checks y safety rules para impedir activaciones simultáneas.
- La variante nativa puede habilitar replicación de eventos hacia la región secundaria para cubrir eventos aceptados por la región primaria antes del failover; el alcance exacto, el lag, el comportamiento cross-account y los costos deben validarse en PoC (A28).
- La activación del consumidor standby se coordina con el mismo cambio de routing control o con un runbook disparado por dicha transición, para evitar que productores y consumidores queden en regiones distintas.
- Fortalezas: menor código propio de routing y failover, uso de mecanismos administrados. Costos y riesgos: dependencia de comportamiento, cuotas, costos fijos y semántica de replicación del servicio; además, la replicación asíncrona deja una ventana de RPO que debe medirse (A28).

El Port puede actuar como interfaz estable y ocultar si el backend es C1 o C2, permitiendo cambiar de implementación sin modificar el contrato de los squads. Esa abstracción es parte del valor de evolución de la opción (E19, C6).

### 3. Flujos por estado operativo

**Normal 100/0**
1. La región activa y home es us-east-1.
2. Los productores de us-east-1 publican localmente en el bus outbound R1; la regla cross-account entrega en inbound R1; el consumidor home de us-east-1 procesa (E6).
3. El estado del consumidor se replica hacia us-east-2; el consumidor de us-east-2 permanece desplegado en standby sin recibir eventos (E10).
4. Los eventos llevan `source_region=us-east-1`, época activa y metadata de trazabilidad.

**Canary 90/10**
1. La región activa/home sigue siendo us-east-1; el 90% de los eventos se origina en productores de us-east-1 y el 10% en productores de us-east-2 (E7).
2. Los productores de us-east-2 publican el 10% a través del Port o del Global Endpoint contra el endpoint activo en us-east-1; el tránsito es cross-region y llevan `source_region=us-east-2` (E10).
3. La regla cross-account en us-east-1 entrega al consumidor home, que sigue procesando en us-east-1. Si el endpoint activo fuera us-east-2, los productores de us-east-2 publicarían localmente, pero el estado descripto mantiene el home en us-east-1.
4. El canary prueba el camino de publicación cross-region y el enrutamiento, pero **no prueba el consumidor standby de us-east-2**, porque éste no recibe eventos en estado normal.

**Failover regional**
1. Se detecta y decide el cambio de región activa a us-east-2; se incrementa la época y se desactiva el routing hacia us-east-1. Si us-east-1 aún responde, se lo congela para evitar escrituras o consumo solapados.
2. Los productores refrescan la configuración o el endpoint global y publican en us-east-2. Los eventos que no habían sido confirmados en el bus se reintentan desde el Outbox; los eventos ya aceptados en us-east-1 deben estar cubiertos por replicación del endpoint global, Archive/Replay o una política de retención/ack equivalente.
3. Se activa el consumidor home de us-east-2 con el estado replicado; los consumidores aplican deduplicación por `paymentId`/`version` y descartan versiones viejas (A7). Los eventos que lleguen desde el replay o la replicación pueden duplicarse, pero no deben corromper el estado.
4. Se reconcilian conteos, lag de replicación, DLQs y versiones rechazadas; se ejecuta replay si corresponde (E18). La región recuperada no vuelve a activarse hasta completar reconciliación y un nuevo switch controlado con época superior.
5. La ventana entre la falla y la activación efectiva es el principal componente del RTO; el lag de replicación de eventos y estado es el principal componente del RPO (E16, A6), ambos a medir con game days.

### 4. Datos, idempotencia, orden y estado

- **Outbox + CDC:** la aplicación escribe su cambio de dominio y el evento en un Outbox local; CDC mediante DynamoDB Streams/RDS y EventBridge Pipes publica hacia el endpoint activo y marca el Outbox tras la confirmación del bus (E14). Esto desacopla la aplicación de la topología y evita publicar directo desde la lógica de negocio.
- **Durabilidad del Outbox:** si la región del productor falla, el Outbox debe sobrevivir (almacén replicado, backup recuperable o equivalente). Un Outbox local no replicado no garantiza RPO 0 para eventos que aún no salieron del productor (A30).
- **Idempotencia:** se distingue idempotencia de recepción (no procesar dos veces el mismo evento) de idempotencia de efecto de negocio (no aplicar dos veces un débito, una notificación o un cambio de estado) (E15). El consumidor guarda la última versión por `paymentId` y descarta duplicados o versiones anteriores; las escrituras se hacen con condición de versión.
- **Orden:** no todos los consumidores requieren orden estricto (A7, E26). Para los que sí lo requieren, se puede usar SQS FIFO agrupado por `paymentId` en la región activa, con la limitación de que el orden es a escala regional y el paso a DLQ lo rompe (A12). El failover y el replay pueden introducir desorden entre regiones; el versionado protege el último estado, pero no necesariamente todas las transiciones intermedias ni los efectos laterales.
- **Estado del consumidor:** en Normal sólo escribe el consumidor home; el standby recibe réplica. Durante la conmutación puede haber un solapamiento breve o estado atrasado; se mitiga con fencing por época, escrituras condicionales, deduplicación por versión y reconciliación. La consistencia fuerte multi-región de DynamoDB, si se elige, se evalúa y valida (A5, A34).

### 5. Operación, observabilidad y migración

- **Runbooks y game days:** el switch de región es una operación de plataforma, no de cada squad; requiere runbook, criterios de salud, aprobación cuando corresponda, comunicación y revisión posterior. Se recomiendan game days periódicos que incluyan fallo de región activa, caché obsoleta, split-brain simulado y replay desde DLQ/Archive (E18).
- **Observabilidad:** métricas de región activa/época, estado de routing control, antigüedad de caché de productores, éxito y latencia de publicación local y cross-region, lag de replicación de eventos y estado, lag de consumidor, duplicados/versiones descartadas, profundidad de DLQ y estado de replay; trazas con `correlation_id` y auditoría de cada switch (E17).
- **Contratos:** Schema Registry y retrocompatibilidad; validación del envelope en el SDK; pruebas de contrato por squad (E18).
- **Migración progresiva:** llevar los buses y reglas actuales a us-east-2 vía IaC; introducir el Port o el endpoint global detrás de feature flags; migrar productores squad-by-squad; habilitar canary 90/10; ejecutar game days antes de declarar el failover operativo; mantener la operación actual de Pagos en us-east-1 sin corte durante la transición (E20, A9). Rollback: volver al endpoint/región anterior con nueva época y reconciliación.

## Costos

- **Base de mensajería:** el dossier indica que EventBridge tiene costo moderado/bajo al volumen actual de ~700.000 eventos/día (~8 TPS promedio) (E2, A3). El volumen promedio es manejable; los picos no están especificados y deben validarse.
- **Publicación cross-region:** en Canary, el 10% originado en us-east-2 viaja cross-region hacia us-east-1; en otros estados, los productores de la región secundaria también pueden requerir ese salto. Esto suma transferencia, latencia y reintentos. El impacto debe medirse con el volumen y los picos reales (A32).
- **Variante nativa (Global Endpoints + ARC):** agrega costos de routing/health checks/ARC, posible replicación de eventos al secundario y costos asociados al endpoint global. No hay cifras en el dossier; deben obtenerse con estimación de precios y PoC (A28).
- **Variante Port/Switch propio:** el almacén de configuración y las lecturas de caché son de bajo costo unitario al volumen actual, pero el costo dominante es el esfuerzo de ingeniería: diseño y mantenimiento del SDK, control plane, invalidación, fencing, pruebas de fallo y runbooks. Con un equipo de 5–6 developers Senior (E23, A2), ese esfuerzo compite con la entrega de producto.
- **Standby y duplicación:** mantener consumidores, buses, reglas, DLQs, Archives y estado replicado en us-east-2 tiene costo aun sin tráfico. Si se reduce el standby a “frío” para ahorrar, el RTO aumenta y se deben desplegar/verificar componentes durante la emergencia.
- **Operación y game days:** observabilidad distribuida, ensayos de failover, reconciliación y soporte cross-account son costos recurrentes de personas y herramientas, no sólo de infraestructura.
- **Balance relativo:** al volumen actual, el costo variable de EventBridge no parece dominante (E2); los factores decisivos serán los costos fijos de ARC/Global Endpoints o del control plane propio, el standby warm y, sobre todo, el costo de ingeniería y operación de la conmutación. Sin presupuesto ni plazo fijados (A2), la comparación debe ser relativa y validada con supuestos explícitos.

## Riesgos y mitigaciones

| Riesgo | Cómo se manifiesta | Mitigación |
|---|---|---|
| **Caché obsoleta de región activa** | Tras un switch, productores siguen publicando en la región degradada durante el TTL de caché o por falla de propagación. | TTL corto y configurable, invalidación push cuando esté disponible, circuito abierto hacia la región no saludable, reintentos con Outbox, métricas de antigüedad de caché y pruebas de switch bajo carga (A29). |
| **Split-brain / doble región activa** | Error operativo, falso positivo de health check, partición de red o cachés divergentes hacen que productores o consumidores operen en ambas regiones. | Fuente de verdad única con escritura condicional y época monotónica; una sola activación por transición; safety rules de ARC o equivalente; fencing por época en consumidores; congelar la región saliente cuando sea alcanzable; game days de split-brain (A33). |
| **Pérdida de eventos en tránsito durante el switch** | Eventos aceptados por el bus de us-east-1 antes de la falla no fueron replicados ni procesados; eventos en DLQ o en vuelo se pierden o quedan inaccesibles. | Habilitar y medir replicación de eventos del Global Endpoint o mecanismo equivalente; retener en Outbox hasta confirmación; Archive/Replay; reconciliación de conteos; aceptar y documentar el RPO real medido (A28, A30, E16). |
| **Outbox no durable ante falla regional** | El productor confirmó el cambio de dominio pero el evento aún no salió; si el almacén del Outbox está sólo en la región caída, el evento se pierde. | Outbox en almacén replicado o respaldado con recuperación verificada; definir semántica de confirmación (bus vs procesamiento); pruebas de fallo en cada punto del flujo (A30). |
| **Duplicados por reintento, replicación o replay** | El mismo evento llega dos veces al consumidor o desde dos caminos durante la conmutación. | Idempotencia de recepción y de efecto de negocio; clave de idempotencia; deduplicación por `event_id` y por `paymentId`/`version`; escrituras condicionales; efectos laterales idempotentes (E15, A7). |
| **Desorden tras failover, cross-region o DLQ** | Un evento de versión nueva llega antes que uno viejo; el replay o el paso a DLQ rompen el orden; SQS FIFO sólo ordena a escala regional. | Versionado por pago y descarte de versiones viejas; FIFO por `paymentId` sólo para consumidores que lo requieran; reproceso version-aware; documentar que no hay orden global garantizado y evaluar consumidores que necesiten todas las transiciones (A7, A12, E26). |
| **Estado del consumidor atrasado o en conflicto** | El standby tiene réplica desactualizada o hay escrituras concurrentes breves durante el switch; Global Tables puede resolver conflictos de forma no deseada. | Evaluar consistencia fuerte multi-región y escrituras condicionales si se usa DynamoDB; fencing por época; un solo escritor activo; reconciliación post-switch; validar el modelo de consistencia elegido (A5, A34, E25). |
| **Publicación cross-region fallida o lenta desde us-east-2** | En Canary, los productores de us-east-2 dependen de us-east-1; timeouts o latencia afectan su disponibilidad y experiencia. | Publicación asíncrona con Outbox, reintentos y circuito abierto; SLO de latencia medido; validar si se requiere procesamiento local en algún escenario (A32). |
| **Consumidor standby frío o no probado** | El canary 90/10 no envía tráfico al consumidor de us-east-2; al activarlo puede fallar despliegue, permisos, escalado o conexión a estado. | Mantener standby warm con paridad IaC; smoke tests y health checks; switchovers programados en ventanas controladas por dominio verificando que el consumidor de us-east-2 procesa, deduplica y concilia; eventos sintéticos end-to-end para validar el camino standby de forma continua; game days periódicos; medir tiempo real de activación y backlog (A31). |
| **Dependencia del control plane o de ARC/Global Endpoints** | Una falla o limitación del servicio de routing, health checks o control plane impide publicar o conmutar; también puede haber falsos positivos que disparen failover innecesario. | Caché de última configuración conocida; fallback manual documentado; health checks con histéresis y aprobación humana cuando corresponda; validar cuotas, límites y comportamiento en PoC; evitar consultar el control plane en cada publicación (A28, A29). |
| **Deriva de configuración entre cuentas/regiones** | Faltan reglas cross-account, DLQs, Archives, permisos o parámetros en us-east-2; el failover descubre el faltante en caliente. | Todo aprovisionado por IaC en ambas regiones; detección de drift; pipeline de despliegue y checklist de failover; pruebas de paridad entre cuentas (E19, E24). |
| **Observabilidad insuficiente y troubleshooting cross-account** | No se distingue un problema de publicación, replicación, consumo o versión; la investigación cruza cuentas y regiones. | Envelope con metadata (E17); trazas y dashboards por cuenta/región; alarmas de lag, DLQ, edad de caché y estado de routing; auditoría de switches y runbooks de investigación (E18). |
| **Gobernanza de contratos** | Un cambio incompatible de esquema rompe consumidores en la región activa o en el replay. | Schema Registry, retrocompatibilidad, validación en SDK y pruebas de contrato; versionado de esquema en el envelope (E18). |
| **Interrupción durante la migración** | La introducción del endpoint/Port o del switch afecta el flujo actual de Pagos. | Rollout por fases con feature flags, migración squad-by-squad, canary 90/10, rollback ensayado y operación actual preservada en us-east-1 (E20, A9). |

## Capacidades y limitaciones

**Capacidades**

- **Modelo de consumo simple:** un solo consumidor activo/home evita doble procesamiento simultáneo y la complejidad de resolver conflictos entre consumidores activos en ambas regiones.
- **Desacoplamiento de topología:** el Port y el SDK encapsulan endpoint, reintentos, idempotencia y metadata; los squads no codifican regiones ni reglas cross-account (E3, E19).
- **Cobertura de los estados operativos:** soporta Normal 100/0, Canary 90/10 y failover regional con un mecanismo explícito de conmutación (E1, E6, E7, E8, E10).
- **Aprovechamiento de servicios administrados:** la variante nativa usa EventBridge Global Endpoints y ARC para enrutamiento y failover, reduciendo código propio de routing si el comportamiento y los costos validan (A28).
- **Durabilidad y recuperación diseñables:** Outbox + CDC, Archive/Replay, DLQs y versionado permiten construir un esquema recuperable y auditable, con RPO/RTO medibles (E14, E16, E18).
- **Costo variable moderado al volumen actual:** el volumen es bajo/moderado para EventBridge (E2, A3); el foco de costo se desplaza a ingeniería, standby y operación.
- **Evolutividad:** el Port como interfaz permite cambiar el backend de routing o migrar productores por fases sin romper contratos (E19, E20).

**Limitaciones**

- **No es Active/Active de procesamiento:** en Normal toda la publicación y el consumo dependen lógicamente de us-east-1; los productores de us-east-2 tienen un salto cross-region en Canary y el failover es un evento operativo crítico (E6, E7, E10). Cumple el 90/10 de origen de la fuente mediante publicación cross-region al endpoint activo en us-east-1; no ofrece consumo local activo en us-east-2 ni ejercita el standby, por lo que no satisface una lectura de «90/10 regional» como procesamiento activo en ambas regiones.
- **RPO no es trivialmente cero para eventos aceptados por el bus:** con replicación asíncrona existe una ventana entre aceptación y réplica; sin replicación/replay o retención end-to-end, esa ventana puede convertirse en pérdida. La variante de Port propio no resuelve por sí sola la durabilidad del bus (A28, A30).
- **El Outbox debe sobrevivir la falla regional:** un Outbox local no replicado no garantiza recuperación de eventos aún no publicados (A30).
- **Orden limitado:** no hay orden global; SQS FIFO ordena por `paymentId` sólo a escala regional y el DLQ rompe el orden (A12). El versionado protege el último estado, pero puede no satisfacer consumidores que necesiten procesar todas las transiciones o efectos laterales en orden (A7, E26).
- **Standby no ejercitado por el canary:** el 90/10 prueba origen y publicación cross-region, no el consumo en us-east-2; el RTO real depende de game days, de mantener el standby warm y de mitigar el hueco con switchovers programados en ventanas controladas que verifiquen que el consumidor de us-east-2 procesa, deduplica y concilia, apoyados con eventos sintéticos end-to-end (A31).
- **Dependencia de la capa de routing/control:** tanto el control plane propio como ARC/Global Endpoints son puntos críticos que requieren alta disponibilidad, runbooks y validación de límites; el control plane propio agrega costo de construcción y mantenimiento (A28, A29).
- **Consistencia multi-región no resuelta por defecto:** si se usa DynamoDB, la consistencia fuerte multi-región y el manejo de escrituras concurrentes deben evaluarse y validarse; no se asumen garantías (A5, A34, E25).
- **Costo y latencia cross-region:** los productores de la región secundaria dependen de un salto cross-region cuando la región activa es la primaria; esto puede ser aceptable al volumen actual, pero debe validarse con picos y SLOs (A3, A32).
- **Poco adecuada si el futuro exige procesamiento local simultáneo en ambas regiones:** el modelo single-active requeriría rediseño para pasar a consumo activo/activo por dominio.

## Evidencia y supuestos

**Hechos (E#)**

- La operación prevé Active/Active y Active/Standby entre us-east-1 y us-east-2 para alta disponibilidad, resiliencia y Canary (E1), con estados Normal 100/0 (E6), Canary 90/10 (E7) y failover regional (E8).
- Pagos mueve ~700.000 eventos/día (~8 TPS promedio) con EventBridge y servicios serverless/distribuidos; el costo de EventBridge se describe como moderado/bajo al volumen actual (E2).
- El objetivo es una plataforma y patrones cross que permitan operar sin perder eventos, sin procesar duplicados desordenados y sin acoplar lógica de negocio a la topología (E3), con un entregable comparativo ante Head de Tecnología y referentes (E4) que cubra trade-offs, idempotencia/orden, gobernanza, costos, failover con RPO/RTO, descubrimiento, observabilidad y rollout por fases (E5).
- La Opción C se define por publicación únicamente en la región activa usando un Port/Switch cacheado o EventBridge Global Endpoints + ARC; en Canary los productores de us-east-2 publican cross-region o localmente según el endpoint activo, y los consumidores de us-east-2 quedan en standby sin eventos en Normal (E10).
- El análisis debe cubrir pros/contras y modos de falla (E12), estimar RPO/RTO por enfoque y evitar pérdida/duplicación en la ventana de conmutación (E16), contemplar Outbox + CDC (E14), idempotencia real y orden por versiones (E15), metadata de trazabilidad (E17), DLQs/Archives/Replay/Game Days/Schema Registry (E18), encapsulamiento en SDK/middleware/IaC (E19) y migración progresiva sin interrumpir Pagos (E20).
- El diagrama de referencia describe cuentas separadas, buses outbound/inbound y vínculos cross-region a definir (E21), con fuente PDF archivada y SHA-256 (E22).
- Restricciones y aportes: equipo de 5–6 developers Senior y ausencia de presupuesto/plazo numérico (E23); cuentas AWS separadas para productores y consumidores (E24); evaluar DynamoDB incluida la consistencia fuerte multi-región y proponer RPO/RTO (E25); no todos los consumidores requieren orden, versionado por pago y evaluación de SQS FIFO por `paymentId` con limitaciones regionales y de DLQ (E26); evaluar el trade-off entre Port/estado cacheado y Global Endpoints + ARC (E27); sin restricción regulatoria que impida replicar entre regiones (E28).

**Supuestos existentes relevantes (A#)**

- A1: cuentas separadas y buses con reglas cross-account (validado).
- A2: sin restricción numérica de presupuesto/plazo; equipo 5–6 Sr; análisis relativo.
- A3: ~8 TPS promedio; picos no especificados; volumen moderado/bajo.
- A4: trade-off entre Port cacheado propio y Global Endpoints + ARC abierto.
- A5: persistencia de Pagos no confirmada; evaluar DynamoDB, Streams, Global Tables y consistencia fuerte multi-región frente a RDS/Aurora + Pipes (abierto).
- A6: RPO/RTO no fijados; proponer candidatos y validar (en_validacion).
- A7: no todos los consumidores requieren orden; versionado por pago y dedupe por última versión (en_validacion).
- A8: el 90/10 del Canary se refiere a eventos originados en us-east-1/us-east-2 (abierto).
- A9: la operación actual de Pagos puede mantenerse en us-east-1 durante la migración sin corte (abierto).
- A10: la diferencia de estilo de flechas cross-region en el diagrama es ilustrativa (abierto).
- A11: sin restricción regulatoria (validado).
- A12: SQS FIFO por `paymentId` ordena sólo a escala regional y el paso a DLQ rompe el orden (abierto).

**Supuestos nuevos registrados en `01-evidence.md` (A#):** A28 (Global Endpoints + ARC enrutan y replican con lag/costos aptos), A29 (Port/Switch cacheado propio con época, TTL, invalidación y escritura condicional operable), A30 (Outbox durable/replicado que retiene y reintenta contra la nueva región activa), A31 (consumidores standby warm con estado replicado y activación en RTO candidato de 15 a 30 min), A32 (publicación cross-region desde us-east-2 aceptable en latencia, disponibilidad y costo; sin requisito de procesamiento local), A33 (conmutación coordinada con ARC/safety rules o runbook sin split-brain en el RTO), A34 (consistencia y control de concurrencia alcanzables con versiones, escrituras condicionales y fencing o almacén alternativo; strong consistency multi-región no asumida).

## Steelman: la mejor versión a favor de la opción

La mejor versión de Active Routing mantiene un único escritor y consumidor activo por dominio, lo que reduce la superficie de conflictos y hace que el modelo mental y los runbooks sean simples. El enrutamiento y la conmutación quedan encapsulados en plataforma —con EventBridge Global Endpoints + Route 53 ARC o un Port/Switch cacheado bien diseñado— y no en la lógica de negocio ni en cada consumidor. Evita duplicar consumo pasivo en el estado Normal, concentra el costo variable en el bajo volumen actual de EventBridge y cubre el Canary 90/10 mediante publicación cross-region desde us-east-2 hacia el home us-east-1 sin activar el standby. Si se acepta un RPO acotado por el lag de replicación para eventos aceptados por el bus y un RTO de 15–30 minutos con standby warm, ofrece el mejor balance entre simplicidad operativa, costo y control explícito del failover para un equipo de 5–6 seniors.

## ¿Qué tendría que ser verdad para que esta opción gane?

1. **RPO/RTO aceptables con conmutación controlada:** los responsables aceptan un RTO candidato de 15–30 min con standby warm y un RPO que, para eventos ya aceptados por el bus, depende del lag de replicación —idealmente acotado a segundos—, mientras que los eventos retenidos en Outbox durable tienen RPO 0 (A6, A30, A31, E16). Si se exige RPO 0 estricto para todo evento aceptado por el bus o RTO de pocos minutos, la opción necesita replicación/retención end-to-end y automatización muy fuerte, y debe demostrarlo.
2. **Single-active es suficiente:** el negocio y los referentes aceptan que sólo haya un consumidor activo/home a la vez y que us-east-2 permanezca en standby en Normal y Canary (E10). Si se requiere procesamiento activo simultáneo por dominio o baja latencia local obligatoria en us-east-2, la opción pierde atractivo.
3. **El canary 90/10 es principalmente de origen:** el 10% de us-east-2 puede publicar cross-region hacia us-east-1 sin violar SLOs de latencia ni costo, y no se espera que el canary valide el consumo standby (A8, A32). Si el canary debe incluir consumo real en us-east-2, hace falta un mecanismo adicional.
4. **La capa de routing es confiable y económica:** Global Endpoints + ARC cumple comportamiento, límites, cuentas separadas, lag y costos (A28), o el Port/Switch propio puede construirse y operarse sin volverse un lastre para 5–6 Sr (A29, E23). El split-brain debe poder prevenirse o detectarse con época, safety rules, fencing y game days (A33).
5. **Durabilidad de eventos en tránsito resuelta:** existe un mecanismo validado —replicación del endpoint global, Archive/Replay, Outbox durable con política de confirmación— que cubre eventos aceptados por la región activa y eventos aún no publicados (A28, A30). Sin esto, la pérdida en el switch es un riesgo directo para C1 y E8.
6. **Idempotencia y versionado suficientes:** los consumidores pueden operar con `paymentId` + `version`, descartar duplicados/versiones viejas y mantener efectos de negocio idempotentes (A7, E15); los consumidores que requieren orden pueden resolverse con SQS FIFO por `paymentId` o un mecanismo equivalente, aceptando que el orden es regional y que el DLQ lo rompe (A12, E26). El estado del consumidor puede escribirse con control de concurrencia y consistencia validada (A5, A34).
7. **Operación y observabilidad sostenibles:** el equipo puede mantener el control plane o la configuración ARC, el SDK/Port, los runbooks, la observabilidad cross-account y los game days periódicos (E17, E18, E19, E23). La opción gana si se valora un modelo operativo simple con un conjunto claro de operaciones críticas bien ensayadas.
8. **Migración gradual sin afectar Pagos:** es posible introducir el endpoint/Port, migrar productores por fases y habilitar el canary sin interrumpir la operación actual (A9, E20). Si la migración exigiera un corte o un cambio masivo de productores, C3/C6 se deterioran.
9. **Los pesos favorecen el modelo:** con C1 (0.25) y C2 (0.25) como criterios principales, la opción gana si su simplicidad de consumo compensa la ventana de failover y la dependencia de routing; con C3 (0.15), C4 (0.15), C5 (0.10) y C6 (0.10), debe demostrar que el Port/SDK y la operación no consumen más tiempo-to-market del que ahorra en complejidad de consumo.

## Objeciones: por qué podría ser descartada

El mejor argumento contra la Opción C es que **resuelve la topología con una región activa única y, por lo tanto, no elimina el punto único lógico de falla: lo traslada a la capa de routing y al momento de la conmutación**. El caché de estado deja una ventana en la que productores y consumidores pueden operar con visiones distintas y convivir dos regiones «activas»; los eventos ya aceptados pueden quedar varados en la región degradada y **cambiar el routing no recupera los eventos atrapados**; el switch admite una ventana de split-brain si la época, el fencing o las safety rules fallan. Sobre el 90/10: cumple la definición de origen de la fuente (10% de eventos originados en us-east-2 publicados cross-region al endpoint activo en us-east-1), pero **no ofrece consumo ni procesamiento local activo en us-east-2 ni ejercita el standby**; si «90/10 regional» se interpreta como procesamiento activo en ambas regiones, entonces no lo cumple. En estado Normal, todos los productores y consumidores dependen de us-east-1; los productores de us-east-2 deben cruzar la región para publicar en Canary, y si us-east-1 se degrada, la operación depende de que el switch, la caché de routing, la replicación y la activación del standby funcionen exactamente cuando el sistema está bajo estrés. La alta disponibilidad puede quedar “en el papel” si el failover no se ensaya con frecuencia: el canary 90/10 no ejercita al consumidor standby de us-east-2 y no demuestra que el RTO sea alcanzable.

En segundo lugar, la opción **no ofrece RPO 0 de forma natural para eventos aceptados por el bus activo**. La replicación desde la región primaria hacia la secundaria es asíncrona y tiene un lag; los eventos que estaban en el bus, en una regla, en una cola o en un DLQ de la región que falla pueden perderse o quedar inaccesibles si no hay replicación, Archive/Replay o una retención end-to-end muy cuidadosa. La variante de Port/Switch propio no resuelve por sí sola la durabilidad del bus: sólo enruta. Si se exige no perder ni un evento aceptado, habría que retener el Outbox hasta confirmación de procesamiento —acoplando al productor con el consumidor y afectando latencia y complejidad— o construir replicación adicional; en ese punto, la promesa de simplicidad de C se debilita.

En tercer lugar, el **costo de ingeniería y operación puede ser mayor que el ahorro en lógica de consumo**. El Port/Switch propio es un plano de control distribuido hecho a medida: caché, invalidación, épocas, fencing, escritura condicional, SDK multi-squad y pruebas de split-brain. La variante Global Endpoints + ARC terceriza parte de eso, pero agrega dependencia de un servicio administrado cuyos límites, comportamiento cross-account, costos fijos y semántica de replicación deben validarse; además, un falso positivo de health check puede disparar un failover innecesario y un error de safety rule puede habilitar dos regiones activas. Con un equipo de 5–6 Senior, sostener esto junto con la operación actual y los game days puede consumir el tiempo-to-market que la opción prometía ahorrar.

En cuarto lugar, el **versionado no resuelve todos los problemas de orden ni de efectos**. Sirve para deduplicar y conservar la última versión de un pago, pero si un consumidor necesita procesar todas las transiciones en orden, o si el efecto de negocio no es idempotente por sí mismo, el descarte de versiones viejas o el desorden durante failover/replay puede ser inaceptable. SQS FIFO por `paymentId` sólo ordena a escala regional y el paso a DLQ rompe el orden (A12); si varios consumidores críticos necesitan orden estricto por pago a través de regiones, C requiere rediseños costosos o no cumple.

En quinto lugar, un enfoque **active/active con procesamiento local y resolución de conflictos por versión/replicación** podría evitar el salto cross-region obligatorio para productores de us-east-2, reducir el tiempo de conmutación a “cero switch” y distribuir mejor el riesgo regional. Esa alternativa tiene sus propios costos de consistencia y duplicados, pero quien priorice RTO muy bajo, ausencia de un “día del switch” y evolución hacia consumo activo en ambas regiones podría considerar a C una solución intermedia que conserva demasiadas características de un standby tradicional.

Por último, C podría descartarse si **requisitos no fijados aún resultan más estrictos** que los candidatos: RTO de minutos o segundos, RPO 0 para cualquier evento aceptado, latencia cross-region inaceptable para us-east-2 o necesidad de operar ambos centros de costo activamente. En ese escenario, o C necesita inversiones adicionales que erosionan su simplicidad, o directamente no es la forma más natural de cumplir el objetivo.
