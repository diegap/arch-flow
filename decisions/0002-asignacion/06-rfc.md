---
id: "0002"
title: "Plataforma de mensajería asíncrona multi-región para Pagos — Active Routing evolutivo"
status: draft
date: 2026-12-16
adr: "0002"
authors: [diego.perez]
---

# RFC-0002: Plataforma de mensajería asíncrona multi-región para Pagos — Active Routing evolutivo

## Resumen

Este RFC desarrolla la decisión del ADR-0002: adoptar la **Opción C — Active Routing / Global Endpoints** (Opción B de la fuente, R10/E9) como **etapa inicial de una arquitectura evolutiva** hacia el Híbrido (E) y Cell/Home con ownership particionado por clave (D). La plataforma expone un bus lógico mediante SDK/Port, enruta la publicación a la región activa con EventBridge Global Endpoints + Route 53 ARC o Port cacheado, mantiene un consumidor home único y un standby templado en us-east-2, y requiere un mecanismo explícito de **durabilidad de eventos aceptados** (A34: replicación/Outbox replicado/Archive+forwarder con replay idempotente) para cumplir E7. Cada etapa reutiliza los mismos cimientos (SDK/Port, envelope común, idempotencia/versionado, Outbox+CDC, DLQ/Archive/Replay, observabilidad y Game Days) y avanza solo con gates y disparadores medibles.

## Motivación

El negocio de pagos mueve ~700.000 eventos diarios (~8 TPS promedio) sobre EventBridge y servicios serverless/distribuidos (E2). Debe operar Normal 100/0 en us-east-1 (E5), Canary 90/10 con 90% de eventos originados en us-east-1 y 10% en us-east-2 y consumidor principal con home en us-east-1 (E6), y Failover regional hacia us-east-2 sin pérdida de eventos en tránsito ni corrupción de estado (E7), sin procesar duplicados desordenados y sin acoplar la lógica de negocio a la topología (E3). El documento pide una evaluación comparativa de alternativas y una arquitectura objetivo **o plan de evolución por fases** justificado por complejidad, costos, RPO y RTO (R13), con un rollout progresivo sin interrumpir Pagos (R20), y exige responder las Preguntas Guía 4.1–4.4 (R12–R20).

La matriz ponderada (`03-tradeoff.json`, pesos confirmados C1 0.25 / C2 0.25 / C3 0.15 / C4 0.15 / C5 0.10 / C6 0.10) dio **C 3.60** frente a **E 3.55**, D 3.20, B 2.95 y A 2.15. El challenge independiente (`04-challenge/round-1.md`) mostró que la ventaja es estrecha y condicional: con RPO 0 obligatorio (A6), Canary permanente (A2), replicación nativa gestionada (A49) o mayor DX en D/E, E lidera; con haircut de supuestos abiertos o fencing no confiable (A25/A31), C se despega. El ADR aceptado adopta C como etapa inicial de un camino evolutivo, no como arquitectura definitiva excluyente, y deja en `04-challenge/dissent.md` los puntos abiertos (criterios/pesos, status quo endurecido, A19–A21, standby reinterpretada de E10, evidencia/precios, opciones faltantes, definición de RPO 0 por nivel A51).

## Guía (explicación de alto nivel)

1. **Publicar:** los squads usan el SDK/Port con un **bus lógico**; el Port resuelve `active_region`, `home` por dominio, `epoch/version` y TTL 5–30 s (A1). En Normal los productores publican localmente en us-east-1; en Canary el 10% originado en us-east-2 publica cross-region hacia us-east-1 o según el endpoint activo.
2. **Asegurar aceptación:** en dominios críticos como Pagos, Transactional Outbox + CDC (DynamoDB Streams + Pipes/worker, o RDS/Aurora + relay/CDC) registra el evento en la misma transacción del cambio de estado; para E7 se replica lo aceptado hacia el bus pasivo (o Outbox replicado/Archive+forwarder) con lag observable y replay idempotente (A34, A43).
3. **Consumir:** un único consumidor home por dominio procesa eventos locales y replicados con idempotencia por `event_id`/`payment_id#version`, orden por agregado y single-writer con epoch/fencing (A4, A5, A25). El consumidor standby de us-east-2 se mantiene templado, valida esquemas/dedupe y **retiene sin descarte destructivo** (A3/A30, reinterpretación de E10 pendiente de acuerdo del sponsor); el modo sombra completo con read-model y probes continuos pertenece a Fase 2 (E).
4. **Conmutar:** failover manual con runbook (A7): detección, decisión, incremento de epoch, conmutación de routing/Port, promoción de us-east-2, drenaje y reconciliación; failback planificado con nuevo epoch. Game Days y switchovers programados validan el standby (A38, A44).
5. **Evolucionar:** al construir SDK/Port, envelope, idempotencia y Outbox, la plataforma puede pasar a Híbrido (E: ACK graduado Nivel 1/2, réplica activo→pasivo y standby sombra) si se exige RPO≈0 en críticos o Canary permanente, y luego a Cell/Home (D) con ownership por dominio/clave (A51) si se exige procesamiento local en us-east-2 o Active/Active por clave. B (Dual Publish) queda descartada como camino estratégico.

## Diseño detallado

### 1. Contrato lógico y SDK/Port

- **Bus lógico por dominio:** el productor invoca un nombre lógico; el SDK traduce a la región activa usando el lease cacheado del Port (`active_region`, `home`, `epoch/version`, TTL 5–30 s; A1) o Global Endpoints + ARC (E9). El productor no codifica región ni bus físico (E3).
- **Envelope estándar:** `event_id` determinista y estable entre reintentos, `correlation_id`, `causation_id`, `payment_id`/`aggregate_key`, `sequence_number`/`aggregate_version`, `schema_version`, `origin_region`, `source_region`, `epoch`, `occurred_at`, marcas de aceptación/publicación/réplica (`accepted_at`, `published_at`, `replicated_at`), `replicated`/`replication_id`/`hop_limit`, `producer` y `trace_id`; sin PII en metadata y con KMS/mínimo privilegio (A16, A27, E13). Validación de esquema en SDK/plantilla con Schema Registry y compatibilidad backward (A15). La metadata completa y la medición de lag se detallan en la sección 6.
- **Reintentos y fallo:** backoff con jitter, refresco de lease al expirar o ante fallo, circuito abierto si la región activa no responde; si la publicación falla antes de Outbox/confirmación, el evento queda en el Outbox y se reintenta. Eventos con epoch vencido se rechazan/cuarentena o reconcilian según runbook (A25).

### 2. Enrutamiento y plano de control

- **Referencia:** EventBridge Global Endpoints + Route 53 ARC para failover regional con safety rules; **Port/SDK** para bus lógico, home por dominio, Canary por dominio/partición y epoch de aplicación. Validar en PoC si ARC cubre pesos/partición/home/epoch (A35); si no, configuración híbrida ARC (failover regional) + Port (contrato lógico/Canary/fencing).
- **Época y fencing:** cada cambio de ownership/región activa incrementa un epoch monótono; las escrituras de estado/efecto llevan epoch y el almacén rechaza epoch obsoleto (A25). Fail-closed si estado/lease no están frescos (A31), con runbook de contingencia.
- **Failover manual:** runbook con detección, confirmación de caída/drenaje, incremento de epoch, actualización de routing/Port, espera de propagación TTL ≤30 s, promoción del consumidor us-east-2 y drenaje del backlog; failback planificado con reconciliación y nuevo epoch (A7, A44). Objetivo candidato RTO ≤15 min con standby templado (A6/A38), a validar en Game Days.
- **Detección y confirmación:** las señales no pueden depender de la región supuestamente caída. Se combinan alarmas de CloudWatch (métricas y alarmas compuestas en la región/cuenta pasiva o cuenta de operación separada), errores/throttling de `PutEvents`, salud de Global Endpoints/Route 53 health checks, AWS Health y safety rules/routing controls de ARC; sondas sintéticas end-to-end desde la región pasiva; métricas de flujo (aceptados no aplicados, lag de Outbox/replicación/consumo, DLQ, error/latencia) y heartbeat/lease/epoch del Port. Las alarmas notifican al on-call y abren incidente; el failover sigue siendo manual y confirmado por una persona, con registro de cada paso. Los umbrales numéricos y el presupuesto de MTTD/MTTR se fijan con SRE/negocio y se miden en Game Days: el RTO candidato ≤15 min incluye detección, confirmación, propagación de TTL, promoción y drenaje. Automatización con ARC/safety rules queda para una fase posterior si el presupuesto de detección lo exige.

### 3. Durabilidad de eventos aceptados y Outbox + CDC

- **Problema:** el enrutamiento activo solo cambia publicaciones nuevas; un evento aceptado por `PutEvents` en us-east-1 puede quedar varado si la región cae antes de consumirse. Además, publicar directo desde la aplicación introduce doble escritura: el estado confirma pero la publicación falla o queda en timeout (evento perdido), o el evento sale y la transacción hace rollback (evento fantasma), sin reintento durable ni auditoría. Para cumplir E7 se requiere una de estas rutas (A34): replicación de eventos aceptados bus activo→pasivo con lag acotado; Outbox/CDC replicado en dominios críticos; Archive + forwarder con replay idempotente; o aceptar explícitamente un RPO mayor.
- **Outbox + CDC (R14):** en dominios críticos, la transacción de negocio persiste estado y fila Outbox atómicamente; un despachador lee el Outbox y publica contra el bus lógico activo con reintentos, backoff y DLQ, marca publicado tras el ACK del bus y permite auditoría/replay. Entrega at-least-once; los duplicados se absorben con idempotencia de efecto; no es exactly-once de transporte. El Outbox debe vivir en el almacén transaccional real de Pagos: en DynamoDB se escribe con `TransactWriteItems` y se captura con DynamoDB Streams + Pipes/worker (cuidar retención de Streams de 24 h, Archive/DLQ y validar target/checkpoint de Pipes en PoC); en RDS/Aurora se escribe en la misma transacción ACID y se publica con un relay/CDC intermedio (polling transaccional con `SKIP LOCKED` o CDC lógico/Debezium/DMS hacia Kinesis/Kafka/SQS y de ahí a EventBridge), porque EventBridge Pipes no se conecta directo a RDS/Aurora. Regla: usar el motor existente, reutilizar Outbox si ya existe y validar latencia/lag/retención en PoC sobre Pagos (A43; hoy A11 supone `PutEvents` directo sin Outbox).
- **Replicación:** mecanismo durable con log en destino, marca de origen (`origin_region`, `replicated=true`, `replication_id`, `hop_limit`), sin bucles, lag medible p50/p95/máx con alarmas, DLQ de replicación con redrive y reconciliación por Archive/Replay en failover (A34, A39, A48; si no hay replicación nativa, replicador propio A49).
- **Confirmación y RPO:** en Fase 1 (C) se confirma tras durabilidad local/Outbox y ACK de bus; la replicación de eventos aceptados (A34) tiene SLO candidato de lag p95 ≤1 min y máximo ≤5 min a pico 3x (A48) dentro del presupuesto de comparación RPO ≤5 min / RTO ≤15 min (A6, no compromiso). El ACK de replicación generalizado/Nivel 2 para RPO≈0 en críticos y la definición de RPO 0 por nivel (bus, efecto, estado; A51) se evalúan en Fase 2 (E).

### 4. Consumo, idempotencia y orden

- **Home único y single-writer:** un consumidor activo por dominio aplica efectos; single-writer por agregado (`payment_id`) con escritura condicional y fencing por epoch (A4, A25). Global Tables se usa para réplica de estado/read-models/checkpoints, con lag medido (A37), no como árbitro de ownership.
- **Idempotencia real:** dedupe de recepción por `event_id` en inbox/dedupe con retención ≥ ventana de replay (30 días candidato; A28), y protección del efecto en la transacción de negocio con escritura condicional sobre `payment_id`/`last_applied_version` y epoch; un duplicado tardío sigue siendo inocuo aunque el dedupe de recepción haya expirado. Efectos externos idempotentes por clave de idempotencia y patrón Outbox/step (A29). Distinguir explícitamente recepción de efecto.
- **Orden:** at-least-once con orden solo por agregado mediante `sequence_number`/`version` monótona; el consumidor descarta versiones viejas, aplica la esperada y guarda futuros con huecos en buffer/cuarentena con timeout, esperando o pidiendo replay; `occurred_at` es auditoría, no criterio de orden por desfase de relojes; no hay orden global (A5). Si se usa SQS FIFO, el orden es regional y el paso a DLQ lo rompe; el failover reconstruye/reencola desde réplica/Archive respetando versión y clave (A36, R15, R17, E13).
- **Global Tables:** réplica asíncrona sin consenso, sin transacciones/unicidad condicional cross-region y con last-writer-wins ante escrituras concurrentes en ambas regiones; se usa para read-models/checkpoints/proyecciones con lag medido y reconciliación, nunca como árbitro de ownership, lease, secuencia o idempotencia (A37).
- **Write-partitioned/Active-Active por clave:** variante avanzada de Cell/Home con región dueña por clave/partición; no evaluada como opción separada ni incluida en Fase 1 porque exige mapa de ownership, lease/epoch por clave, rebalanceo/migración de rangos, manejo de hot keys, consumidores particionados y orden por clave (EventBridge no particiona/ordena por clave de negocio de forma nativa). Queda en Fase 3 (D) y, si el sponsor la exige, se abre evaluación específica con PoC.
- **Standby templado:** consumidor de us-east-2 desplegado y templado (configuración, secretos, permisos, esquemas, réplica de estado al día; A38), consume copia replicada en validación básica sin efectos y retiene sin descarte destructivo (A3/A30); se promueve con epoch nuevo y drena backlog. El modo sombra completo con read-model y probes continuos se incorpora en Fase 2 (E).

### 5. Split-brain, lag de replicación y RPO/RTO por enfoque

- **Tres niveles de RPO:** (i) evento aceptado durable en Outbox/bus/log destino; (ii) efecto aplicado en el consumidor home; (iii) estado/read-model/checkpoint replicado y promovible. «RPO 0» debe definirse por nivel con negocio (A6/A51); el presupuesto de comparación RPO ≤5 min/RTO ≤15 min y el lag candidato p95 ≤1 min/máx ≤5 min a pico 3x (A48) no son compromiso.
- **Estimaciones candidatas por enfoque (no SLA; a validar en taller/Game Days):** A (status quo) sin RPO/RTO garantizado, depende de backup/restore y suele quedar muy por encima del presupuesto; B (Dual Publish) RPO 0 condicional con doble confirmación de bus y registro durable de pendientes, RTO de minutos con standby caliente/objetivo ≤15 min; C (Active Routing Fase 1) RPO acotado por lag de replicación de aceptados + réplica de estado/checkpoint, sin cota si falta durabilidad de aceptados, RTO candidato ≤15 min con standby templado y failover manual; D (Cell/Home) RPO de lag asíncrono (candidato ≤5 min en pico) + estado, con ACK replicado por dominio cerca de RPO≈0 solo para evento en destino, RTO candidato ≤15 min con standby retenedor y drenaje; E (Híbrido) Nivel 1 lag de replicación (candidato ≤5 min), Nivel 2 casi cero para críticos confirmados en bus pasivo (efecto/estado siguen su lag), RTO candidato ≤15 min con failover manual asistido/sombra.
- **Ventana de conmutación con estado cacheado (fuente B = C; fuente C = D):** Port con TTL 5–30 s, epoch monótono autoritativo, escrituras condicionales que rechazan epoch viejo, fail-closed si lease/estado no está fresco, espera de propagación del TTL antes de promover, fencing de la región anterior y verificación de home/epoch por lote. Ante partición de red no se confía solo en el TTL: confirmación humana + autoridad del runbook; eventos aceptados se recuperan de Outbox/Archive/réplica y se reprocesan idempotentemente por `event_id`/versión; failback con nuevo epoch, backlog drenado y reconciliación cerrada (A7, A25, A31, A44).

### 6. Observabilidad, errores y gobernanza

- **Trazabilidad:** envelope con `event_id`, `correlation_id`, `causation_id`, `payment_id`/`aggregate_key`, `sequence_number`/`aggregate_version`, `schema_version`, `source_region`/`origin_region`, `epoch`, `occurred_at`, marcas de aceptación/publicación/réplica, `replicated`/`replication_id`/`hop_limit`, `producer` y `trace_id`; el SDK lo inyecta, Outbox/CDC lo preserva, el replicador agrega metadata de réplica y los consumidores propagan `correlation_id`/`trace_id` a logs y métricas. Auditoría por `correlation_id`/`event_id`/`payment_id`; sin PII en metadata (E13/R17, A27).
- **Medición de lag:** registro de `accepted_at`/`published_at`/`replicated_at`/`consumed_at`; lag de replicación = `replicated_at − accepted_at` (y publicación = `published_at − accepted_at`), lag de consumo = `consumed_at − accepted_at`; complementado con watermarks/contadores monótonos por dominio/partición y reconciliación de conteos por `event_id` por posibles desfases de reloj. Métricas p50/p95/p99/máx por dirección/dominio/partición; alarmas candidatas p95 ≤1 min/máx ≤5 min, antigüedad de aceptados no aplicados, lease/epoch vencido, duplicados/conflictos y DLQ.
- **Errores y reproceso:** reintentos con backoff/jitter/circuito abierto para transitorios; DLQ/cuarentena para permanentes/venenosos; DLQ por consumidor/dominio (dueño squad) y por publicación/replicación (dueño Plataforma), retención candidata 14 días, alertas por profundidad/edad/tasa, redrive con runbook y aprobación. Archive 30 días candidato con replay por filtro/ventana/`event_id`, rate limit, consumidores idempotentes, checkpoint y reconciliación; el Archive de la región activa debe replicarse o tener forwarder para sobrevivir su caída (A14).
- **Game Days:** frecuencia candidata a acordar (p. ej. mensual/trimestral según criticidad); escenarios de failover/failback cronometrados, degradación regional, caché/Port vencido o caído, partición de red/split-brain, falso positivo de alarma, fallo del control plane/ARC, doble publicador/lluvia de duplicados, replay DLQ/Archive y ruteo Canary; prechecks, aprobación, timebox, rollback, observadores y postmortem con acciones; métricas MTTD, decisión, TTL, promoción, drenaje, RPO observado, duplicados, cierre de reconciliación y cumplimiento del RTO candidato (A7/A44).
- **Gobernanza de contratos:** EventBridge Schema Registry con dueño por dominio productor, `schema_version` obligatorio, validación en publicación/consumo vía SDK y en CI, contract tests, compatibilidad backward con cambios aditivos/opcionales; ruptura exige versión mayor y ventana de deprecación/migración; registry disponible/cacheado en ambas regiones (A15).
- **Seguridad:** IAM cross-account de mínimo privilegio y resource policies de buses/DLQ/Archives; KMS y gestión de claves; auditoría de accesos y de cada cambio de epoch; break-glass; retención y clasificación de datos de Pagos/PCI (A16). No se asume cumplimiento por la ausencia de restricción regulatoria.

### 7. SDK, DX y paquete de plataforma

- **SDK de publicación:** resuelve bus lógico/región activa con Port cacheado, construye/valida el envelope, valida esquema contra Schema Registry, integra Outbox en críticos, aplica reintentos/backoff/circuito abierto, inyecta trazabilidad y expone métricas/logs.
- **Runtime de consumo:** helpers de dedupe de recepción, verificación de versión/secuencia y buffer de huecos, escritura condicional de efecto, DLQ, propagación de trazabilidad y test kit de idempotencia; el Port/epoch queda encapsulado.
- **IaC y golden path:** módulos Terraform/CDK con buses, reglas cross-account/cross-region, colas, DLQ, Archive, KMS, IAM, alarms y wiring de Port/SDK; plantilla de servicio, ejemplos de eventos y documentación de contratos.
- **Versionado y soporte:** SDK con versionado semántico y compatibilidad, changelog, deprecación, canal de soporte/office hours; dueño de contrato = dominio productor, dueño de SDK/Port/buses/on-call = Plataforma. Métricas de adopción: tiempo al primer evento publicado/consumido, squads migrados, tickets de soporte e incidencias de contrato; prototipo de SDK/plantillas + dominio piloto validan la abstracción y los productores legados quedan en lane de menor garantía (A17, R19).

### 8. Escenarios y roadmap

- **Normal 100/0:** región activa us-east-1; productores locales; reglas cross-account same-region; consumidor home us-east-1; standby us-east-2 templado; replicación de aceptados R1→R2; probes sintéticos.
- **Canary 90/10:** 90% origen us-east-1 y 10% origen us-east-2; el 10% publica cross-region al endpoint activo us-east-1 (vínculo E15 a implementar) o se mueve home por dominio/partición y se activa su consumidor; home principal sigue us-east-1; validar latencia/costo y consumidor standby (A2/A33/A35).
- **Failover:** runbook manual con epoch nuevo, conmutación de routing/Port, promoción us-east-2, drenaje de eventos replicados y reconciliación de no replicados vía Archive/Outbox; us-east-1 fenced; failback planificado.
- **Roadmap evolutivo (ADR-0002):** Fase 0 fundamentos/status quo endurecido → Fase 1 C (esta etapa) → Fase 2 E (Outbox durable, ACK Nivel 1/2, réplica activo→pasivo, standby sombra, switchovers) si RPO≈0/Canary permanente/necesidad de más robustez → Fase 3 D Cell/Home con ownership particionado por clave si se exige procesamiento local en us-east-2, Active/Active real o residencia/latencia local. Cada fase reutiliza los cimientos y se gobierna con gate humano, PoCs, métricas y rollback.

## Modelo de costo relativo

Sin techo de costo formal (A13) y con precios oficiales no verificados (A42), la comparación es de drivers y escenarios relativos; las cifras son derivadas de diseño, no factura.

| Variable | Base / rango | Impacto en la decisión |
|---|---|---|
| Volumen `N` | ~700.000 eventos/día, ~8 TPS; 21M/mes; pico 3x ~24 TPS; crecimiento 2x a 12m | Base de dimensionamiento y pruebas de carga (E2, A10) |
| Tamaño de evento `S` | Desconocido; techo de servicio 64 KB (A12); rango 1–256 KB a verificar (A40) | Con 1 KB ~21 GB/mes; con 64 KB ~1,34 TB/mes por copia/dirección: puede dominar transferencia/retención |
| Transferencia cross-region | Réplica de aceptados en Normal; 10% inverso en Canary; replays | Principal sensibilidad de costo de C/E/D |
| Replicación y buses | Buses duplicados/reglas por cuenta (A18); replicación de aceptados; endpoint/ARC/Port | Costo fijo + variable a cotizar |
| Outbox/CDC | Tabla Outbox, streams/Pipes, relays, retención/redrive (A47) | Incremental en dominios críticos; esfuerzo de adopción por squad |
| Observabilidad | Trazas, métricas, dashboards, alertas en dos regiones/cuentas | Candidato a superar al bus base |
| Standby y retención | Consumidor templado, réplica de estado, Archive 30d/DLQ 14d (A14/A30) | Costo 24x7 aunque no procese en Normal |
| Control plane | ARC/Global Endpoints y/o Port propio, health checks, HA/on-call | Costo fijo + ingeniería; validar A35/A46 |
| Costo de falla | P(caída) × impacto; A19/A21/A23 | Si se incluye, el status quo deja de ser "barato"; validar con Riesgo |
| Horas-persona | Convergencia de fases, runbooks, Game Days, guardias (A17, A44) | Costo dominante probable; validar capacidad del equipo |

Expresión orientativa: `C_total ≈ N × (C_bus + x_replica × C_repl + C_storage) + C_standby + C_obs + C_route + C_replay + H_eng/H_ops × tarifa + Risk_exp`. Umbrales de pausa: sin capacidad asignada para control plane/Game Days no pasar de Fase 1; si el costo anualizado de C/E supera el de A o el presupuesto acordado sin reducir el riesgo esperado, revisar alcance; si el costo de transferencia con S real supera el presupuesto, evaluar claim-check/retención menor o revisar opción.

## Diagramas

Modelo C4 fuente: [`../../models/pagos-multiregion/c4.json`](../../models/pagos-multiregion/c4.json). Los bloques Mermaid siguientes se incluyen embebidos para que se rendericen inline en GitHub/IDE; las versiones generadas por `python3 scripts/render_c4.py --system pagos-multiregion` están en `diagrams/pagos-multiregion/*.md` (vista previa individual) y `*.mmd` (fuente Mermaid). No editar a mano: se regeneran desde el JSON.

### Contexto — sistema, equipo de plataforma y aplicaciones de Pagos

[Vista previa individual](../../diagrams/pagos-multiregion/pagos-multiregion-c4-context.md) · [Fuente Mermaid](../../diagrams/pagos-multiregion/pagos-multiregion-c4-context.mmd)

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

### Contenedores — SDK/Port, Outbox+CDC, routing, buses, replicación de aceptados, standby, observabilidad y Schema Registry

[Vista previa individual](../../diagrams/pagos-multiregion/pagos-multiregion-c4-container.md) · [Fuente Mermaid](../../diagrams/pagos-multiregion/pagos-multiregion-c4-container.mmd)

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

[Vista previa individual](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-outbox-cdc.md) · [Fuente Mermaid](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-outbox-cdc.mmd)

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

[Vista previa individual](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-routing-control.md) · [Fuente Mermaid](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-routing-control.mmd)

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

[Vista previa individual](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-accepted-replicator.md) · [Fuente Mermaid](../../diagrams/pagos-multiregion/pagos-multiregion-c4-component-accepted-replicator.mmd)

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

## Alternativas y drawbacks

- **A — Status quo endurecido:** menor run-rate cloud y simplicidad; no cumple E6/E7 cross-region, depende de A19–A21 sin evidencia y mantiene acoplamiento a us-east-1. Queda como Fase 0 del roadmap.
- **B — Dual Publish:** evento en ambas regiones y sin switch de publicación; pero doble escritura no atómica, costo 2x, split-brain de consumo y dedupe/fencing en cada consumidor; descartada como camino estratégico.
- **D — Cell / Home-based:** publicación local y ownership explícito por dominio/clave, standby retenedor; pero complejidad operativa y costo de transferencia/retención altos para ~8 TPS y migración riesgosa del camino de escritura de Pagos. Queda como Fase 3 (objetivo norte condicionado) reutilizando cimientos de C/E.
- **E — Híbrido:** cierra eventos varados con Outbox durable + réplica activo→pasivo + standby sombra; casi empata con C (3.55 vs 3.60) y es la Fase 2 natural si RPO≈0/Canary permanente/más robustez. Drawbacks: tres planos, replicador propio probable (A49), más supuestos abiertos y costo humano.
- **Drawbacks de C (decisión vigente):** el enrutamiento no da durabilidad por sí solo (requiere A34), Port/ARC puede ser doble control plane, standby templado 24x7, SQS FIFO regional, DX media por adopción de SDK/Port, y la ventaja de 0.05 sobre E no es robusta. El roadmap y las sensibilidades son parte de la mitigación.

## Estrategia de adopción y migración

Sin interrumpir la operación actual de Pagos (R20, E14), con fases, gates humanos, criterios de salida y rollback por dominio/cohorte:

1. **Fase 0 — Fundamentos y línea base:** Schema Registry/contratos y envelope común, idempotencia/versión por agregado, DLQ 14d/Archive 30d/Replay, observabilidad y Game Days locales; relevar estado real de Pagos (A11), tamaño real de evento (A40), picos (A10), capacidad del equipo (A17), precios oficiales (A42) y cerrar gate de Seguridad (A16). En paralelo, mejoras locales del status quo endurecido. *Salida:* contratos e idempotencia validados en dominio piloto y supuestos críticos cerrados o declarados.
2. **Fase 1 — SDK/Port en observación:** desplegar buses/reglas espejadas y SDK/Port en modo observación en us-east-1, sin cambiar el 100/0 ni la publicación/efectos de Pagos; validar ruteo, esquema, métricas y equivalencia en dominio piloto; productores legados siguen en su lane. *Salida:* SDK/plantillas y contrato validados; rollback desactiva el flag y vuelve al camino actual (A25/A35).
3. **Fase 1b — Outbox/CDC en críticos:** adoptar Outbox/CDC en el flujo crítico de Pagos con validación de equivalencia y sin doble efecto (observación/sombra de publicación o consumidor idempotente); medir latencia de escritura, lag, reintentos, DLQ y reconciliación; cortar por dominio la publicación directa. *Salida:* métricas dentro de umbrales y reconciliación sin diferencias; rollback conserva el Outbox y permite volver al publicador anterior con dedupe (A43).
4. **Fase 1c — Durabilidad de aceptados, standby y Canary:** activar replicación/forwarder de aceptados con lag observable, standby templado que retiene, Canary 90/10 y Game Days/switchovers; habilitar failover manual solo con PoCs de replicación, ARC/Port, standby, runbook y reconciliación aprobadas (A34/A38/A44). *Salida:* lag, RTO, reconciliación y runbook dentro de objetivos; si no, el tráfico permanece en us-east-1.
5. **Fase 2 — Híbrido (E) condicionado:** si se exige RPO≈0 en críticos, Canary permanente o más robustez, agregar Outbox durable con ACK Nivel 1/2, réplica activo→pasivo con DLQ/lag y standby sombra/switchovers; reutilizar contratos y Port de Fase 1.
6. **Fase 3 — Cell/Home (D) condicionado:** si se exige procesamiento local en us-east-2, Active/Active por clave (incluida variante write-partitioned), residencia/latencia local, habilitar publicación local y ownership por dominio/clave (A51) con rebalanceo y capacidad de absorción; reutilizar Outbox, home/epoch, replicador y fencing.
7. **Compatibilidad, comunicación y rollback:** cada fase se habilita por cohortes/dominios con feature flags y modo observación; contratos retrocompatibles; rollback a la fase anterior sin cambiar contratos de negocio; coexistencia de productores legados en lane de menor garantía hasta migrar (A27). Plataforma lidera comunicación/capacitación con squads, SRE/Plataforma, Seguridad y referentes; este RFC queda en `draft` para revisión.

## Preguntas abiertas

- ¿Cuál es el objetivo real de RPO/RTO y la definición de RPO 0 por nivel (bus, efecto, estado/read-model)? (A6, A51)
- ¿El Canary 90/10 es ventana transitoria, permanente o split por evento; se exige consumo local en us-east-2? (A2, A20, A33)
- ¿ARC/Global Endpoints cubren pesos/partición/home/epoch o se requiere Port propio complementario? (A35)
- ¿Qué mecanismo de durabilidad de aceptados se financiará (replicación, Outbox replicado, Archive+forwarder) y cuál es su lag? (A34, A39)
- ¿Pagos ya tiene Outbox/CDC y cuál es su motor de datos real? (A11, A43)
- ¿Cuál es el tamaño real de evento, pico/crecimiento y presupuesto mensual? (A10, A40, A42)
- ¿Capacidad del equipo/plataforma para operar routing, Port, replicación y Game Days? (A17)
- ¿Requisitos de seguridad/PCI/PII, KMS multi-región y residencia? (A16)
- ¿Se acepta la reinterpretación de standby como ack con retención (A3/A30) y la definición de Canary? (E10)
- ¿Cuándo se activa Fase 2 (E) y Fase 3 (D) según los disparadores del ADR? (A2/A6/A33/A51)
- ¿Qué política de contrato/registry se usará y quién es dueño del contrato? (A15)
- ¿Qué señales, umbrales y presupuesto de MTTD/confirmación se acuerdan con SRE/negocio para el failover manual y el RTO candidato ≤15 min? (A7/A44)

## Referencias

- ADR dueño: `05-adr.md` (ADR-0002, `accepted`).
- RFC presentacional autocontenido: `rfc-multi-region-async-payments.md`.
- Brief: `00-brief.md` (R1–R20, análisis de intake, correspondencia de etiquetas, checklist de cobertura 4.1–4.4).
- Evidencia y supuestos: `01-evidence.md` (E1–E16, A1–A51).
- Matriz y sensibilidad: `03-tradeoff.json`.
- Challenge: `04-challenge/round-1.md`, `04-challenge/dissent.md`.
- Hojas de opción: `02-options/a-status-quo.md` a `e-hybrid.md`.
- Modelo C4: `../../models/pagos-multiregion/c4.json`; diagramas Mermaid en `../../diagrams/pagos-multiregion/`.
- Trail: `trail.jsonl`.
- Fuente original: `intake/Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región).pdf`, SHA-256 registrado en `00-brief.md` (E16).
