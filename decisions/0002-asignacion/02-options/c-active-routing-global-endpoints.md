---
option: C
title: "Active Routing / Global Endpoints — enrutamiento a la región activa"
is_status_quo: false
---

# Opción C — Active Routing / Global Endpoints: enrutamiento a la región activa

## Resumen

Los productores publican **sólo en la región activa** de cada bus o dominio lógico, resolviendo esa región mediante un contrato de enrutamiento cacheado —Port/Switch con `active_region`, `home` por dominio, `epoch/version` y TTL 5–30 s (A1)— o mediante EventBridge Global Endpoints con Route 53 ARC (E9). El consumidor principal vive en la región activa; el de la región pasiva queda en espera sin eventos en Normal (E9). Normal es 100/0 con us-east-1 activo (E5); Canary 90/10 con productores de us-east-2 publicando cross-region o localmente según endpoint activo (E6, E9); Failover mueve el enrutamiento y promueve us-east-2 (E7). C separa enrutamiento de durabilidad de eventos ya aceptados: el enrutamiento activo no garantiza por sí solo que un evento aceptado en la región que falla esté disponible en la pasiva; necesita replicación, Outbox/CDC replicado o Archive/Replay (A34) o aceptar un RPO mayor.

## Cómo funcionaría

- **Contrato de enrutamiento:** bus/dominio lógico con `home` y `active_region`; Port devuelve lease con epoch/version y TTL 5–30 s (A1); el SDK del productor lo cachea y publica contra nombre lógico, con reintentos/backoff y refresco al expirar o fallar. Cada evento lleva metadata de enrutamiento (epoch, dominio, home, correlación) sin PII (A16). El consumidor valida epoch antes de efectos; eventos con epoch vencido se rechazan/cuarentena o reconcilian según runbook.
- **Variantes:** **Port propio** (máxima flexibilidad para home por dominio, Canary por partición y fencing, a costo de control plane crítico); **Global Endpoints + ARC** (failover gestionado, pero la evidencia no acredita home por dominio/partición Canary/epoch de aplicación; probablemente requiera SDK/Port complementario); **híbrida** ARC para failover regional + Port/SDK para contrato lógico, Canary y fencing. Failover manual con runbook y enfriamiento (A7).
- **Normal 100/0:** us-east-1 activo; productores locales → bus outbound local → inbound R1 → consumidor home; consumidor us-east-2 templado sin eventos; sin salto cross-region en camino caliente (E5).
- **Canary 90/10:** la lectura coherente con home us-east-1 es que el 10% originado en us-east-2 publique cross-region hacia us-east-1 (vínculo punteado "a definir" en E15, a implementar y probar; A35), manteniendo consumidor home en us-east-1 y standby sin activar. Un canary local en us-east-2 exigiría cambio de home/activo por dominio o partición y activar su consumidor, o reenviar eventos a us-east-1 (E6, E9).
- **Failover:** runbook: incrementar epoch, marcar us-east-2 activa, actualizar routing control/Port; productores refrescan lease o reintentan contra endpoint global; us-east-2 publica local y us-east-1 superviviente cross-region; se promueve consumidor us-east-2; us-east-1 queda fenced por epoch. Failback planificado con réplica y colas reconciliadas, nuevo epoch y enfriamiento (A7).
- **Durabilidad de aceptados:** rutas posibles: replicación activo→pasivo de eventos aceptados con lag acotado (A8, A34); Outbox+CDC replicado en productor (hoy Pagos no tiene Outbox, A11); Archive 30d + forwarder/replay idempotente (A14); o reconocer explícitamente RPO mayor. El enrutamiento cambia publicaciones nuevas, no mueve eventos ya aceptados.
- **Consumo/orden:** idempotencia/effect single-writer por `payment_id` (A4); orden por agregado con versión, no global (A5); válvula FIFO regional: no asumir replicación de SQS FIFO; reconstruir/reencolar desde réplica/replay respetando versión y clave (A36). Global Tables replica estado/idempotencia/checkpoints para lectura y promoción, con lag medido (A37); fencing por epoch evita efectos concurrentes en transición.
- **Observabilidad/gobernanza:** métricas de lease/expiración/epoch vencido, reintentos, latencia cross-region, antigüedad de aceptados no consumidos, lag de réplica/Global Tables, checkpoints, DLQ 14d/Archive 30d/replay idempotente y Game Days (A14, E13); tablero activo/pasivo y log de cambios de epoch.

## Costos

- **Pie pasivo permanente:** buses, reglas, colas, consumidores standby templados y réplica de estado en us-east-2 aun sin procesar en Normal (E9, A4, A38).
- **Replicación de aceptados:** transferencia cross-region, almacenamiento/Archive, relay/replicador y monitoreo de lag (A8, A14, A34).
- **Publicación cross-region:** 10% Canary us-east-2→us-east-1 y productores vivos en failover (A32, A35).
- **Control plane:** Port propio (desarrollo, salud, consistencia, auditoría, on-call) o Global Endpoints/ARC (cargos gestionados, health checks, posible Port complementario).
- **Operación:** runbooks failover/failback, Game Days, doble observabilidad y guardias (A17, A13). Run-rate esperado superior al single-region; aceptabilidad depende del valor de E7; sin tarifas no se puede afirmar más/menos barato que otras opciones.

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Eventos aceptados varados al fallar región activa | Pérdida/indisponibilidad; incumple E7 | Replicar aceptados, Outbox/CDC replicado o Archive+forwarder; replay idempotente y reconciliación (A34) |
| Caché de enrutamiento vencida/partición → dos regiones activas | Publicaciones cruzadas, duplicados, efectos concurrentes | TTL 5–30 s con refresco, epoch monotónico, fencing en consumidor, único plano autoritativo, failover manual con enfriamiento (A1, A7, A25) |
| Canary local en us-east-2 sin home/consumidor | Eventos sin consumidor principal | Canary cross-region a us-east-1 por defecto; si local, mover home por dominio/partición y activar consumidor o reenviar (A33, A35) |
| Global Endpoints/ARC no expresan dominio/partición/epoch | Opción incompleta o Port no presupuestado | PoC AWS; híbrido ARC+Port/SDK; documentar qué resuelve cada capa (A35) |
| Port propio como punto único de falla/operación crítica | Indisponibilidad o cambios erróneos de región | Lease cacheado, contingencia/runbook, auditoría de cambios, quórum/consistencia, pruebas de caos (A1, A17) |
| Cola FIFO/estado de consumo no transferidos | Reordenamiento/duplicados/bloqueo | Reconstruir/reencolar desde réplica/Archive respetando versión y clave; checkpoint replicado; idempotencia (A36) |
| Global Tables con lag/conflictos en transición | Estado desactualizado o doble efecto | Single-writer, fencing por epoch, condicionales, promover tras catch-up, medir lag (A37) |
| Standby frío/desactualizado | RTO >15 min al promover | Standby templado, drift checks, pruebas de promoción y Game Days (A38) |
| Migración de `PutEvents` directo sin Outbox | Adopción parcial/garantías incompletas | Rollout por cohortes, modo observación, SDK/plantillas, Outbox en Pagos crítico, contratos neutrales (A11, A15, A17) |

## Capacidades y limitaciones

**Capacidades:** oculta topología al productor con bus lógico/SDK (E3); Normal 100/0 sin tráfico cross-region de negocio (E5); Canary 90/10 vía enrutamiento con 10% us-east-2 publicando cross-region (E6, E9); failover explícito a us-east-2 con standby promovido; single-writer/idempotencia/orden por versión (A4, A5); estado replicado con Global Tables para lectura/promoción (A4); enrutamiento gestionado vía ARC (a validar); observabilidad/gobernanza con DLQ/Archive/Replay/Schema Registry/Game Days (A14, A15); DX razonable con SDK/plantillas; migración por fases sin interrumpir Pagos.

**Limitaciones:** no es Active/Active de escritura; no ofrece orden global; FIFO regional/replay requieren reconstrucción; no resuelve durabilidad de aceptados sin replicación/Outbox/Archive; standby templado y Port/ARC tienen costo/operación 24x7; dependencia de capa de routing/control crítica; Global Tables async con lag/conflictos; el enrutamiento puro no da RPO 0; migración desde `PutEvents` directo sin Outbox es cambio real en Pagos.

## Evidencia y supuestos

**Hechos:** E1-E7, E9, E11-E16 (estados, definición Active Routing, preguntas guía y diagrama). **Supuestos existentes:** A1-A18 según corresponda. **Supuestos nuevos:** A34 (replicación/copia de aceptados con lag ≤5 min y replay idempotente), A35 (ARC y/o Port representan partición Canary/home por dominio y vínculo us-east-2→inbound us-east-1), A33 (definición y validación de Canary), A36 (consumo ordenado/checkpoint reconstruible o transferible sin perder orden por agregado), A37 (lag Global Tables/replicación ≤5 min y estado replicado promovible sin corrupción), A38 (standby us-east-2 templado y promovible ≤15 min sin aprovisionamiento manual), A25 (fencing por epoch).

## Steelman: la mejor versión a favor de la opción

La mejor versión de C es un **contrato de enrutamiento con hogar lógico autoritativo por dominio**, SDK que oculta topología, ARC para failover gestionado, Port/SDK para epoch/Canary/home y un mecanismo explícito de durabilidad de aceptados. Bajo esa versión: elimina concurrencia de escritores en régimen normal (un solo consumidor activo, single-writer por agregado; A4/A5); mantiene camino caliente local en Normal 100/0; da un failover comprensible y operable con runbook manual, epoch, TTL 5–30 s y standby templado (RTO 15 min plausible; A6/A7/A38); es natural para la restricción de home us-east-1 del Canary (10% us-east-2 publica cross-region, sin activar segundo consumidor ni duplicar procesamiento); aprovecha la escala moderada (~8 TPS, pico 3x, crecimiento 2x; E2/A10); tiene DX/evolución defendibles con bus lógico, SDK, Schema Registry (A15, A17); y no exige RPO 0 para ser valiosa si el negocio acepta RPO de minutos y RTO de 15 min con replicación asíncrona de aceptados y standby templado.

## ¿Qué tendría que ser verdad para que esta opción gane?

- Un solo hogar activo por dominio es aceptable; no se requiere escritura independiente en us-east-2 en Normal ni ambas regiones activas (E5, E9).
- El Canary 90/10 se implementa como publicación cross-region del 10% us-east-2→us-east-1 o cambio de home por dominio/partición con consumidor activado; el vínculo punteado E15 se implementa y prueba (A33, A35).
- Los eventos aceptados se replican/Outbox replicado/Archive con lag acotado y replay idempotente/orden por agregado; sin esto E7 no se cumple (A34, A36, A37).
- El standby us-east-2 se mantiene templado y promovible dentro de 15 min (detección, decisión humana, epoch, catch-up y backlog; A6, A7, A38).
- Fencing por epoch/version funciona en productores/consumidores durante la ventana de caché y el control no permite dos activos (A1, A25).
- Orden/idempotencia por agregado son suficientes; no se exige orden global (A4, A5).
- ARC y/o Port satisfacen dominio/Canary/epoch con costo/operabilidad aceptables (A35); costo incremental del pie pasivo/replicación/control plane aceptable (A13); migración desde `PutEvents` directo sin interrumpir Pagos (A11, E14).

## Objeciones: por qué podría ser descartada

1. **No resuelve por sí sola la pérdida de aceptados:** un `PutEvents` exitoso en us-east-1 puede quedar varado si la región cae antes de procesar; el enrutamiento sólo cambia publicaciones nuevas. Sin replicar/retención garantizada, C no cumple E7; añadirla erosiona su simplicidad (A34).
2. **Canary y home us-east-1 en tensión:** si el 10% publica local sin mover home/consumidor, quedan eventos sin consumidor; si publica cross-region depende de un vínculo punteado y no prueba consumo local us-east-2; un endpoint global que mueva toda la región no resuelve 90/10 sin routing por dominio/partición (A33, A35).
3. **Port propio es control plane crítico difícil:** error de caché/partición/epoch puede publicar en región equivocada o generar dos escritores; ARC reduce riesgo pero no cubre necesariamente dominio/partición/epoch y puede terminar pagándose ambos (A25, A35).
4. **Standby sin eventos en Normal es promesa difícil:** consumidor ocioso no prueba failover (permisos, secretos, esquemas, réplica, colas, runbooks desactualizados); mantenerlo templado cuesta 24x7 y el catch-up puede superar RTO 15 min (A38).
5. **Orden cross-region y colas FIFO punto débil:** SQS FIFO es regional y no se garantiza replicación; replay/replica puede reordenar/duplicar si no se controla por agregado; Global Tables no replica eventos ni colas (A36, A37).
6. **Costo del pie pasivo/replicación puede ser desproporcionado:** duplica buses/reglas/colas/consumidores/réplicas/observabilidad y suma transferencia; sin cifras no se demuestra run-rate aceptable.
7. **Migración desde Pagos actual costosa:** `PutEvents` directo sin Outbox exige SDK/proxy, epoch/reintentos, idempotencia/versionado; productores legacy retrasan garantías (A11, A17).
8. **Si el requisito real es Active/Active o RPO 0, C es estructuralmente insuficiente:** está diseñada para hogar único y failover controlado; no debe forzarse para un problema distinto (E1, E7, A6).
