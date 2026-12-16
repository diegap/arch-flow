---
option: B
title: "Dual Publish — publicación simultánea en ambas regiones"
is_status_quo: false
---

# Opción B — Dual Publish: publicación simultánea en ambas regiones

## Resumen

Cada productor publica **cada evento simultáneamente** en el bus lógico de us-east-1 y en el de us-east-2, sin switch de publicación (E8). Los consumidores están desplegados en ambas regiones y consultan estado (región home/activa, epoch, versión; A1) para decidir si procesan, descartan/dedupean o ejecutan en sombra; el standby no descarta destructivamente eventos no procesados (A3). En Normal 100/0 procesa us-east-1 y us-east-2 observa/dedupea; en Canary 90/10 el 10% originado en us-east-2 también se publica en ambas regiones y el home sigue en us-east-1; en Failover el estado promueve us-east-2 y su consumidor procesa copias ya disponibles (E5, E6, E7). El evento nace en ambas regiones, pero se duplica mensajería/consumo y la garantía depende de publicación parcial, dedupe global, orden por agregado y fencing.

## Cómo funcionaría

- **Publicación:** SDK/Port de publicación dual (A17) envía a ambos destinos; envelope con `event_id`, `payment_id`, `aggregate_version`, `schema_version`, `occurred_at`, `producer_region`, `correlation_id` (A12, A27). Las dos publicaciones son independientes; el SDK mantiene registro durable local de pendientes y reintentos hasta confirmar ambas regiones o agotar política (A26). Si una falla, los reintentos usan el mismo `event_id` y el dedupe absorbe la reentrega.
- **Estado y autorización:** el Port (A1) expone región activa, home, epoch/version y TTL 5–30 s para el consumo; antes de efectos el consumidor valida un lease/fencing autoritativo por agregado/dominio con epoch y escritura condicional (A25). Si el estado/lease no está fresco, aplica fail-closed (A31).
- **Consumidores:** activo aplica efectos y registra dedupe por `event_id` y `payment_id#version`; standby/sombra valida esquema, dedupe, orden y reglas sin efectos, o mantiene buffer durable sin descarte destructivo (A3, A30). Single-writer por agregado (A4); Global Tables para lectura/réplica, no como bloqueo; dedupe/marcadores replicados con retención (A28) y efectos externos idempotentes (A29).
- **Fallo parcial:** si ambas aceptan, RPO 0 para ese evento; si una falla, queda sólo en una región y se reintenta desde el registro durable (A26); si el crash ocurre entre llamadas sin registro durable, hay hueco. Publicar primero la región standby reduce la ventana de pérdida pero posterga procesamiento; en paralelo es más simple.
- **Canary:** 90% origen us-east-1 y 10% us-east-2, ambos publican a ambas regiones; home sigue us-east-1; validación del consumidor us-east-2 con sombra avanzada o tráfico sintético (A33).
- **Failover:** estado promueve us-east-2 con epoch nuevo y lease; us-east-1 queda fenced; consumidor us-east-2 adquiere lease, drena backlog y reconcilia. Failback planificado (A7).
- **DLQ/Replay/Observabilidad:** DLQ 14d/Archive 30d/replay idempotente por región (A14); Schema Registry backward (A15); métricas de publicaciones parciales/pendientes, rol/lease, epoch, duplicados, fuera de orden, DLQ y diferencias sombra/activo (E13).

## Costos

- **Mensajería:** dos publicaciones por evento, dos reglas/targets, dos rutas federadas (A18/E15) y transferencia cross-region/cross-account; con E2 son ~1,4M eventos/día (~16 TPS prom.) y ~42M/mes; pico 3x ~49 TPS (A10). Son cifras de diseño, no factura.
- **Consumo:** dos despliegues; sombra completa duplica cómputo de negocio; buffer/dedupe baja cómputo pero sube almacenamiento/retención.
- **Estado/dedupe:** Port, tablas de marcadores, Global Tables, escrituras condicionales.
- **Almacenamiento/operación:** Archive/DLQ en ambas regiones, replays, dos stacks/pipelines, on-call, runbooks y Game Days (A13, A14, A17). Canary no reduce el run-rate porque Dual Publish está siempre activo.

## Riesgos y mitigaciones

| Riesgo | Efecto | Mitigación |
|---|---|---|
| Publicación parcial / crash entre llamadas | Evento sólo en una región; pérdida si cae antes del reintento | Registro durable local, reintentos independientes, métrica de pendientes y política de éxito (A26); prueba de caos |
| Split-brain por TTL de estado | Dos consumidores creen ser activos y aplican efectos | Lease autoritativo con epoch, escrituras condicionales, fail-closed y fencing (A25, A31) |
| Réplica atrasada de marcadores | Al promover us-east-2 reprocesa eventos ya aplicados | Dedupe local+réplica, idempotencia downstream, consulta de versión y reconciliación (A28, A29) |
| Descarte destructivo en standby | Pérdida de eventos no procesados por activo | Standby guarda/valida sin borrar; retención/Archive y buffer (A3, A30) |
| Desorden entre copias/drenaje | Estado de pago incorrecto | Versión por agregado, buffer de reordenamiento, FIFO por `payment_id`, cuarentena de huecos (A5) |
| Dependencia del Port/lease | Bloqueo o promoción lenta | Caché de rol, lease separado, fail-closed, runbook y pruebas de degradación (A1, A25, A31) |
| Costo/cuotas al pico y crecimiento | Throttling o factura no prevista | Pruebas de carga, cuotas, backpressure, presupuesto y alertas (A10, A13, A32) |
| Replay duplicado desde dos regiones | Tormenta de duplicados | Replay coordinado, idempotente, con fencing y ventana de dedupe (A14, A28) |

## Capacidades y limitaciones

**Capacidades:** RPO 0 para eventos con doble confirmación; sin switch de publicación; us-east-2 con datos calientes; standby observable/validable; desacoplamiento razonable vía SDK/Port; evolución para nuevos consumidores; canary por origen; alineado a at-least-once + dedupe si se cumplen los supuestos.

**Limitaciones:** no es exactly-once; no garantiza RPO 0 en publicación parcial; no hay orden global; estado no instantáneo (TTL 5–30 s + fencing); no resuelve failover de productores caídos; canary no prueba consumidor us-east-2; costo y huella duplicados; dependencia de SDK/Port y de versiones compatibles en ambas regiones; supuestos de idempotencia/Global Tables/capacidad no verificados.

## Evidencia y supuestos

**Hechos:** E1-E8, E11-E16 (contexto, estados, definición Dual Publish, preguntas guía y diagrama). **Supuestos existentes:** A1-A18 según corresponda (Port, Canary, standby, single-writer, orden, RPO/RTO, failover manual, replicación, pico, estado actual, tamaño, costo, retención, Schema Registry, seguridad, ownership, buses federados). **Supuestos nuevos:** A25 (lease/fencing autoritativo con epoch), A26 (registro durable de pendientes y reintentos duales), A27 (envelope estándar común), A28 (dedupe/marcadores replicados con retención y conflictos condicionales), A29 (efectos externos idempotentes), A30 (standby consume/retiene sin descarte destructivo con capacidad/costo aceptados), A31 (fail-closed y runbook), A32 (publicación cross-region viable a pico 3x con cuotas/latencia/enlaces), A33 (definición de Canary y validación de standby con sombra/sintéticos).

## Steelman: la mejor versión a favor de la opción

Dual Publish es la interpretación más directa de E3/E8: si un evento nunca debe perderse cuando una región cae, la forma más robusta es que **exista en ambas regiones antes del incidente**. No hay que replicar el bus después del desastre ni conmutar al productor: cuando us-east-1 se degrada, la copia de us-east-2 ya está allí. La región pasiva deja de ser infraestructura dormida y se convierte en réplica caliente del flujo de eventos.

La fortaleza principal es la separación de responsabilidades: el productor publica y no necesita saber qué región es home ni quién consume; el estado sólo decide el rol activo. Con SDK/Port que esconda los buses, la lógica de negocio no se acopla a topología (E3). Encaja con entrega at-least-once + dedupe + versión por agregado + single-writer (A4, A5) sin coordinación transaccional entre regiones; Global Tables cubre lectura/réplica y Archive/Replay reconcilia. En el mejor caso ofrece RPO 0 con doble confirmación, RTO de minutos y failover más parecido a promover un consumidor que a migrar.

## ¿Qué tendría que ser verdad para que esta opción gane?

- El contrato del Port (A1) es confiable con home/epoch frescos y promoción fenced sin depender sólo de la caché.
- El SDK dual con registro durable (A26) está adoptado por todos los productores relevantes, incluidos los de Pagos que hoy usan `PutEvents` directo sin Outbox (A11).
- La publicación parcial es rara o se acepta el RPO de pendientes no recuperados dentro de A6; Capacidad/cuotas cross-region soportan pico 3x y crecimiento 2x con enlaces definidos (A32).
- Los consumidores aplican idempotencia real por `payment_id#version` y efectos externos toleran reintentos (A29); dedupe/marcadores replicados con retención suficiente (A28).
- El standby consume/valida sin descarte destructivo con costo/retención aceptados (A30); fail-closed y runbook son aceptados (A31).
- El failover manual (A7) y RTO ≤15 min (A6) son aceptables; el canary se complementa con sombra/sintéticos (A33).

## Objeciones: por qué podría ser descartada

1. **«Sin switch» es sólo de publicación; el switch se mudó al consumo y es más peligroso:** con TTL 5–30 s dos consumidores pueden creerse activos; un split-brain de consumo duplica efectos o corrompe estado en silencio. Sin fencing confiable, B es más riesgoso que una conmutación explícita (A25, A31).
2. **Doble escritura sin atomicidad; RPO 0 condicional y puede ser falso:** un productor puede aceptar en R1 y fallar en R2, o caer entre llamadas; sin registro durable (A26), hereda el peor caso de A11.
3. **Dedupe global y orden no resueltos por el patrón:** Global Tables eventual, marcadores en conflicto, idempotencia real de consumidores como supuesto (A4, A29). Un consumidor no idempotente produce duplicados; huecos de versión pueden bloquear o ir a DLQ.
4. **Costo y complejidad se duplican:** dos publicaciones, transferencia cross-region, dos DLQ/Archives, sombra y dedupe replicado. El canary no reduce el run-rate.
5. **El canary no prueba al consumidor que se promoverá:** home sigue en us-east-1; sin sombra avanzada/sintéticos se descubre en el incidente real (A33).
6. **Dilema del standby:** consumir/guardar todo cuesta; descartar pierde eventos no procesados (A3, A30); dos activos reintroduce doble escritor.
7. **No resuelve falla de productores ni eventos que no nacieron:** se necesita continuidad de productores en us-east-2 y el plano de estado/lease se vuelve dependencia crítica.
8. **Acoplamiento si el SDK no es obligatorio:** clientes propios, versiones asimétricas o consultas manuales de estado reintroducen acoplamiento (A27).
9. **DLQ/Replay duplicados:** dos DLQ, dos Archives, replays potencialmente duplicados; gobernanza y auditoría más complejas.
10. **La promesa de «sin switch» puede ser una virtud de presentación:** multiplica caminos de publicación, enlaces "a definir" y consumidores que deben entender su rol; un referente legítimamente preguntará si esa complejidad vale más que publicación única con replicación controlada y conmutación explícita.
