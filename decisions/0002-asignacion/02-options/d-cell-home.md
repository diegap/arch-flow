---
option: D
title: "Cell / Home-based — publicación local, replicación y consumo por ownership"
is_status_quo: false
---

# Opción D — Cell / Home-based: publicación local, replicación y consumo por ownership

## Resumen

Cada región publica localmente y cada dominio consumidor tiene una región **home** explícita (E10). Los productores escriben en su almacén local y un Outbox + CDC publica en el bus outbound de su propia región (E10, E15); la plataforma replica asíncronamente los eventos al inbound de la región par con lag medido y RPO/RTO declarados (A6), y los consumidores resuelven su home desde un Port cacheado (A1). La celda home procesa locales y replicados con idempotencia y orden por agregado (A4, A5); la standby no aplica efectos pero **retiene** los eventos que recibe en lugar de descartarlos destructivamente (A3), para poder promoverla sin perder eventos en tránsito (E7). En Normal y Canary el home del consumidor principal sigue en us-east-1 (E5, E6, E15). La variante avanzada —ownership particionado por clave dentro del dominio— queda como evolución para procesamiento local o Active/Active real por clave.

## Cómo funcionaría

- **Publicación local con Outbox + CDC:** en dominios críticos la transacción escribe estado y fila Outbox atómicamente (`event_id`, `aggregate_key`, `aggregate_version`, `schema_version`, `produced_at`, metadata); CDC (DynamoDB Streams o RDS + EventBridge Pipes) publica al bus outbound local con reintentos y DLQ (A14). Elimina escritura dual y garantiza evento atómico con el pago. Dominios no críticos/legado (Pagos hoy con `PutEvents` directo sin Outbox, A11) publican local con misma metadata/at-least-once y pueden migrar después (A43). El bus outbound tiene regla cross-account same-region a inbound local (E15) y regla de replicación cross-region al inbound par (A18, A39).
- **Replicación bidireccional activa/pasiva (A8):** en Normal sólo R1→R2 lleva tráfico; R2→R1 se habilita para Canary y failback. Preserva `event_id`/metadata y agrega `origin_region`, `replicated_at`; lag medido por dirección y dominio (Outbox a bus, bus sin replicar, inbound destino), alarmas vs RPO/RTO (A6, A39).
- **Durabilidad por dominio:** baseline ACK local (RPO = lag de replicación no entregado, objetivo ≤5 min); estricto ACK replicado para dominios que exijan RPO≈0 (espera evidencia de durable en log de réplica; cuesta latencia y acoplamiento; se decide por dominio). Retención en destino alineada al menos con Archive 30d (A14).
- **Consumo por ownership:** SDK/Port cachea `home`, `active_region`, `epoch` con TTL 5–30 s (A1), expone `isHome(dominio)`. Home consume inbound local (locales + replicados), aplica efectos con idempotencia por `event_id` y versión por agregado (A4, A5, A29). Standby consume inbound local, no aplica efectos, persiste en log de retención, avanza checkpoint "recibido pendiente" y hace **ack con retención** sólo tras append durable (resuelve tensión con A3; cuesta almacenamiento y drenaje; A30). Si el Port no responde, home sigue con último epoch cacheado y standby no se autopromueve; promoción vía runbook y nuevo epoch (A7, A46).
- **Idempotencia/orden:** copias comparten `event_id`; registro de procesados con retención ≥ ventana replay (A28); versión asignada en transacción Outbox, consumidor aplica condicional y rechaza versiones viejas; orden sólo por `aggregate_key` (particionado por hash), no global (A5); single-writer por agregado/epoch con escrituras condicionales (A25); efectos externos con claves de idempotencia (A29).
- **Split-brain/fencing/failover:** epoch monótono por dominio en Port; cada escritura de estado/efecto lleva epoch y el almacén rechaza epoch menor (A25); failover manual con runbook: confirmar caída/drenaje, emitir epoch nuevo, esperar propagación TTL ≤30 s, habilitar nueva home (A7, A44). Región recuperada no reasume ownership hasta replicar faltante y recibir epoch nuevo; failback planificado con drenaje/verificación.
- **Estados:** Normal 100/0 home us-east-1, standby us-east-2 retiene; Canary 90/10 90% R1 y 10% R2 publican local, home sigue us-east-1 procesando 90% local + 10% replicado (se ejercita publicación remota/CDC/réplica inversa; opcional mover home de dominio no crítico); Failover 100% procesado en us-east-2 con backlog retenido y estado réplica promovido; Failback con reconciliación bidireccional.
- **Observabilidad/DX:** metadata (`event_id`, `aggregate_key`, `aggregate_version`, `schema_version`, `origin_region`, `home_domain`, `epoch`, timestamps, trace_id); métricas de lag CDC/replicación/estado, edad pendiente más antiguo, propagación Port, rechazos por epoch, duplicados, conflictos, DLQ/Replay, retención (A14, E13). SDK/plantillas Outbox, runtime consumidor con dedupe/versión/fencing/DLQ/replay; Schema Registry backward (A15); KMS/mínimo privilegio/sin PII (A16); plataforma dueña buses/Port/replicación y squads dueñas contratos/consumidores (A17).

## Costos

- **Outbox+CDC:** streams/Pipes/invocaciones/almacenamiento Outbox sólo en dominios críticos.
- **Transferencia cross-region:** R1→R2 de todo en Normal, 10% inverso en Canary y failback; con techo 64KB (A12) una copia diaria son ~44,8 GB y ~1,34 TB/mes; tamaño promedio real desconocido (A40). Con 700k/día ~8 TPS, 21M/mes; pico 3x ~24 TPS, crecimiento 2x ~48 TPS (A10).
- **Retención standby (14–30d):** se paga por retener eventos no procesados en Normal (A14, A30); réplica de estado consumidor (A4, A41); cómputo standby mínimo escalable para drenaje; control plane Port (A46); observabilidad; replay/drenaje.
- **Lectura relativa:** D sube run-rate por tránsito, retención y control plane; concentra costo en almacenamiento/transferencia más que cómputo de negocio; sin tarifas no cuantificable en dólares (A42). Palancas: Outbox selectivo, retención configurable, standby mínimo, ACK replicado selectivo.

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Split-brain por TTL/partición | Doble escritura/efectos duplicados | Epoch en Port, fencing en cada escritura/almacén (A25), promoción manual con runbook (A7), verificación de drenaje |
| Pérdida de eventos no replicados antes de caída | RPO>0 | Lag ≤5 min con alarmas (A6, A39), ACK replicado por dominio para criticidad alta, retención/replay |
| Estado consumidor replicado con atraso | Reproducción o pérdida de efectos | Reproceso idempotente desde log, dedupe, idempotency keys (A28, A29, A41), validar lag de estado |
| Backlog de drenaje > RTO | Failover lento | Capacidad drenaje precalculada (A45), alarmas de edad, Game Days |
| Replicación detenida/backpressure | Lag creciente y riesgo RPO | Alarmas, DLQ replicación, reintentos; retención/Outbox en origen |
| Complejidad operativa/dev | Lentitud/errores home/epoch | Plantillas/SDK/defaults, plataforma dueña (A17), migración por fases |
| Port caído/desactualizado | Home estancado o promoción bloqueada | Caché TTL corto, camino de control separado, runbook (A46) |
| Migración Outbox toca escritura de Pagos | Riesgo sobre Pagos | Migración dominio a dominio, validación equivalencia, feature flag/fallback (A11, A43) |
| Canary no prueba failover consumidor | Falsa confianza | Game Days obligatorios antes de cutover, métricas de promoción |

## Capacidades y limitaciones

**Capacidades:** publicación local sin llamada cross-region en camino crítico; Outbox+CDC elimina escritura dual en dominios críticos; ownership explícito desacoplado de topología (A1, E3); failover con standby tibio y retención sin descarte destructivo (A3, E7); idempotencia/versión/orden por agregado como contrato de plataforma; replay/DLQ/Archive por celda; evolución a ownership particionado por clave; migración progresiva aditiva sin gran bang.

**Limitaciones:** RPO>0 con replicación async; RPO≈0 sólo con ACK replicado (latencia/acoplamiento); sin orden global; home único concentra procesamiento y en Canary el 10% us-east-2 paga latencia de réplica hasta us-east-1; RTO incluye detección/decisión humana/TTL/drenaje; ack con retención implica almacenamiento y drenaje; fencing/idempotencia tan fuertes como adherencia de cada consumidor/almacén; alta complejidad operativa/cognitiva; Canary no ejercita promoción/fencing; ownership por clave no diseñado en detalle.

## Evidencia y supuestos

**Hechos:** E1-E7, E10, E11-E16. **Supuestos existentes:** A1-A18 según corresponda. **Supuestos nuevos:** A25 (fencing epoch en almacenes/consumidores), A39 (mecanismo de replicación con log durable en destino y lag acotado a pico 3x), A40 (tamaño promedio real de evento/distribución), A41 (estado del consumidor replicable y promovible dentro del RPO), A28 (retención dedupe ≥ ventana replay), A29 (efectos externos idempotentes), A42 (tarifas para cuantificar run-rate), A43 (adopción de Outbox+CDC sin impacto inaceptable en escritura ni interrupción), A44 (runbook de promoción cabe en RTO ≤15 min), A45 (capacidad de drenaje del standby dentro del RTO), A46 (Port de ownership HA y modo degradado sin promociones ambiguas), A30 (ack con retención viable).

## Steelman: la mejor versión a favor de la opción

D toma en serio «sin acoplar la lógica de negocio a la topología» (E3) y lo convierte en mecanismo: cada dominio tiene home explícito y cada consumidor pregunta al Port si es home, sin codificar regiones. En escritura es la más resiliente: **publicar es local**; un productor en us-east-2 nunca depende de us-east-1 para publicar y viceversa. El Outbox+CDC elimina escritura dual en dominios críticos: el pago confirmado tiene evento atómico y auditable, y el lag CDC es métrica observable en vez de pérdida silenciosa; los dominios que no lo necesiten siguen con `PutEvents` directo (A11). En failover la región pasiva recibe y **retiene** lo que no procesa (A3): al promoverse tiene locales y replicados, drena con idempotencia/versión y la única pérdida posible es el lag no replicado, acotado por RPO y reducible a casi cero con ACK replicado en dominios exigentes. El control de ownership con epoch/runbook/fencing hace del split-brain un riesgo gestionado y ensayable en Game Days (E14). Encaja con preguntas guía 4.2–4.4 y deja puerta abierta a ownership por clave sin reescritura.

## ¿Qué tendría que ser verdad para que esta opción gane?

1. Lag de CDC/replicación observable dentro de RPO ≤5 min con pico 3x y crecimiento 2x (A6, A10, A39).
2. Fencing efectivo de punta a punta: almacenes/consumidores rechazan epoch menor; runbook/TTL/Port no dejan ventana de doble escritura no detectada (A25, A7, A44).
3. Ack con retención viable: retención cubre detección/replay/promoción y drenaje entra en RTO ≤15 min (A3, A14, A30, A45).
4. Estado del consumidor promovible con lag compatible con RPO y sin conflictos, apoyado en idempotencia de efectos (A4, A29, A41).
5. Dominios críticos adoptan Outbox+CDC sin impacto inaceptable en latencia de escritura ni interrupción de Pagos, con rollback por dominio (A11, A43).
6. Economía aceptable del sobrecosto de tránsito/retención frente al valor de resiliencia; palancas funcionan (A13, A40, A42).
7. Madurez operativa para operar dos celdas, Port, réplica y Game Days con squads usando SDK/plantillas (A17).
8. Ponderación favorable: C1+C2 (0.50) pesan más que C3+C4 (0.30); si costo/time-to-market suben, la ventaja de D se reduce.

## Objeciones: por qué podría ser descartada

- **Complejidad desproporcionada:** Outbox+CDC, replicación bidireccional, log retención standby, plano de control Port, epoch/fencing, réplica de estado y Game Days; muchos mecanismos/modos de falla para ~8 TPS (E2).
- **Split-brain no resuelto por TTL del Port:** caché 5–30 s es ventana donde dos celdas podrían creerse home; si Port falla o región está particionada y sigue procesando, la seguridad depende de confirmación humana (A7) y de que todos los almacenes honren epoch (A25); un consumidor que no lo haga rompe la garantía.
- **RPO cero no gratuito:** async pierde no replicados al caer región; ACK replicado lleva latencia cross-region a escritura y puede impedir publicar si región par no responde; perilla por dominio fácil de configurar mal.
- **Réplica de estado agrega RPO propio:** estado puede no incluir últimos efectos; promoción depende de reproceso idempotente/efectos externos idempotentes (A29, A41).
- **Costo recurrente en Normal:** se replica 100% para standby que no procesa y se retiene hasta 30d (A14, A30); techo ~1,34 TB/mes por copia a 64KB; run-rate visiblemente mayor.
- **DX/carga cognitiva:** squads deben entender home, epoch, copias, versiones, orden y reproceso; sin plantillas aparecen bugs y se encarece time-to-market.
- **Canary no valida lo más riesgoso:** home sigue us-east-1; promoción/fencing/drenaje sólo se ejercitan en Game Days o failover real.
- **Migración costosa en camino de escritura:** Pagos hoy sin Outbox (A11); introducirlo toca transacción de negocio; si squads no priorizan, D queda a medio construir.
- **Ownership por dominio grueso:** si se pide procesamiento local/Active-Atlantic real, home único concentra todo en una región y el 10% us-east-2 paga latencia; ownership por clave agrega rebalanceo/tabla no diseñados en detalle.
- **Si pesos/apetito cambian hacia costo/simplicidad/time-to-market, las objeciones pesan más que ventajas.**
