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
2. **Asegurar aceptación:** en dominios críticos como Pagos, Transactional Outbox + CDC (DynamoDB Streams o RDS/Aurora + EventBridge Pipes) registra el evento en la misma transacción del cambio de estado; para E7 se replica lo aceptado hacia el bus pasivo (o Outbox replicado/Archive+forwarder) con lag observable y replay idempotente (A34, A43).
3. **Consumir:** un único consumidor home por dominio procesa eventos locales y replicados con idempotencia por `event_id`/`payment_id#version`, orden por agregado y single-writer con epoch/fencing (A4, A5, A25). El consumidor standby de us-east-2 se mantiene templado, valida esquemas/dedupe y **retiene sin descarte destructivo** (A3/A30, reinterpretación de E10 pendiente de acuerdo del sponsor); el modo sombra completo con read-model y probes continuos pertenece a Fase 2 (E).
4. **Conmutar:** failover manual con runbook (A7): detección, decisión, incremento de epoch, conmutación de routing/Port, promoción de us-east-2, drenaje y reconciliación; failback planificado con nuevo epoch. Game Days y switchovers programados validan el standby (A38, A44).
5. **Evolucionar:** al construir SDK/Port, envelope, idempotencia y Outbox, la plataforma puede pasar a Híbrido (E: ACK graduado Nivel 1/2, réplica activo→pasivo y standby sombra) si se exige RPO≈0 en críticos o Canary permanente, y luego a Cell/Home (D) con ownership por dominio/clave (A51) si se exige procesamiento local en us-east-2 o Active/Active por clave. B (Dual Publish) queda descartada como camino estratégico.

## Diseño detallado

### 1. Contrato lógico y SDK/Port

- **Bus lógico por dominio:** el productor invoca un nombre lógico; el SDK traduce a la región activa usando el lease cacheado del Port (`active_region`, `home`, `epoch/version`, TTL 5–30 s; A1) o Global Endpoints + ARC (E9). El productor no codifica región ni bus físico (E3).
- **Envelope estándar:** `event_id` determinista y estable entre reintentos, `payment_id`/`aggregate_key`, `aggregate_version`, `schema_version`, `origin_region`, `source_region`, `epoch`, `correlation_id`, `causa` y timestamps; sin PII en metadata y con KMS/mínimo privilegio (A16, A27, E13). Validación de esquema en SDK/plantilla con Schema Registry y compatibilidad backward (A15).
- **Reintentos y fallo:** backoff con jitter, refresco de lease al expirar o ante fallo, circuito abierto si la región activa no responde; si la publicación falla antes de Outbox/confirmación, el evento queda en el Outbox y se reintenta. Eventos con epoch vencido se rechazan/cuarentena o reconcilian según runbook (A25).

### 2. Enrutamiento y plano de control

- **Referencia:** EventBridge Global Endpoints + Route 53 ARC para failover regional con safety rules; **Port/SDK** para bus lógico, home por dominio, Canary por dominio/partición y epoch de aplicación. Validar en PoC si ARC cubre pesos/partición/home/epoch (A35); si no, configuración híbrida ARC (failover regional) + Port (contrato lógico/Canary/fencing).
- **Época y fencing:** cada cambio de ownership/región activa incrementa un epoch monótono; las escrituras de estado/efecto llevan epoch y el almacén rechaza epoch obsoleto (A25). Fail-closed si estado/lease no están frescos (A31), con runbook de contingencia.
- **Failover manual:** runbook con detección, confirmación de caída/drenaje, incremento de epoch, actualización de routing/Port, espera de propagación TTL ≤30 s, promoción del consumidor us-east-2 y drenaje del backlog; failback planificado con reconciliación y nuevo epoch (A7, A44). Objetivo candidato RTO ≤15 min con standby templado (A6/A38), a validar en Game Days.

### 3. Durabilidad de eventos aceptados y Outbox + CDC

- **Problema:** el enrutamiento activo solo cambia publicaciones nuevas; un evento aceptado por `PutEvents` en us-east-1 puede quedar varado si la región cae antes de consumirse. Para cumplir E7 se requiere una de estas rutas (A34): replicación de eventos aceptados bus activo→pasivo con lag acotado; Outbox/CDC replicado en dominios críticos; Archive + forwarder con replay idempotente; o aceptar explícitamente un RPO mayor.
- **Outbox + CDC (R14):** en dominios críticos, la transacción de negocio persiste estado y fila Outbox atómicamente; CDC (DynamoDB Streams o RDS/Aurora + EventBridge Pipes) publica con reintentos y DLQ, eliminando la doble escritura y dando trazabilidad de publicación. Base de la evolución a Cell/Home (A43; hoy A11 supone `PutEvents` directo sin Outbox).
- **Replicación:** mecanismo durable con log en destino, marca de origen (`origin_region`, `replicated=true`, `replication_id`, `hop_limit`), sin bucles, lag medible p50/p95/máx con alarmas, DLQ de replicación con redrive y reconciliación por Archive/Replay en failover (A34, A39, A48; si no hay replicación nativa, replicador propio A49).
- **Confirmación y RPO:** en Fase 1 (C) se confirma tras durabilidad local/Outbox y ACK de bus; la replicación de eventos aceptados (A34) tiene SLO candidato de lag p95 ≤1 min y máximo ≤5 min a pico 3x (A48) dentro del presupuesto de comparación RPO ≤5 min / RTO ≤15 min (A6, no compromiso). El ACK de replicación generalizado/Nivel 2 para RPO≈0 en críticos y la definición de RPO 0 por nivel (bus, efecto, estado; A51) se evalúan en Fase 2 (E).

### 4. Consumo, idempotencia y orden

- **Home único y single-writer:** un consumidor activo por dominio aplica efectos; single-writer por agregado (`payment_id`) con escritura condicional y fencing por epoch (A4, A25). Global Tables se usa para réplica de estado/read-models/checkpoints, con lag medido (A37), no como árbitro de ownership.
- **Idempotencia real:** dedupe de recepción por `event_id` y dedupe de efecto/última versión por `payment_id#version`; registro de dedupe con retención ≥ ventana de replay (30 días; A28); efectos externos idempotentes por clave de idempotencia (A29).
- **Orden:** at-least-once con orden solo por agregado mediante `version`/`sequence_number` y buffer/cuarentena de huecos; no hay orden global (A5). Si se usa SQS FIFO, el orden es regional y el paso a DLQ lo rompe; el failover reconstruye/reencola desde réplica/Archive respetando versión y clave (A36, R15, R17, E13).
- **Standby templado:** consumidor de us-east-2 desplegado y templado (configuración, secretos, permisos, esquemas, réplica de estado al día; A38), consume copia replicada en validación básica sin efectos y retiene sin descarte destructivo (A3/A30); se promueve con epoch nuevo y drena backlog. El modo sombra completo con read-model y probes continuos se incorpora en Fase 2 (E).

### 5. Observabilidad, errores y gobernanza

- **Trazabilidad:** metadata uniforme (E13/R17) y propagación cross-region; dashboards de lease/expiración, publicaciones con epoch vencido, latencia cross-region, antigüedad de eventos aceptados no consumidos, lag de replicación/Global Tables, checkpoints, duplicados/conflictos y DLQ.
- **Errores y reproceso:** DLQ de publicación/consumo y de replicación con retención 14d, Archive 30d, replay idempotente y runbook de reconciliación (A14); Schema Registry compartido entre regiones con retrocompatibilidad (A15).
- **Game Days:** failover/failback, caché vencida, partición de red, doble publicador, replay desde DLQ/Archive y switchovers programados con prechecks, aprobación humana, timebox y rollback (A7/A44).
- **Seguridad:** IAM cross-account de mínimo privilegio y resource policies de buses/DLQ/Archives; KMS y gestión de claves; auditoría de accesos y de cada cambio de epoch; break-glass; retención y clasificación de datos de Pagos/PCI (A16). No se asume cumplimiento por la ausencia de restricción regulatoria.

### 6. Escenarios y roadmap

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
    n_outbox_cdc["Outbox + CDC (dominios críticos)<br/>[DynamoDB Streams / RDS Aurora + EventBridge Pipes]<br/>Persiste estado y evento en la misma transacción y publica en el bus local/activo con reintentos y DLQ; base de durabilidad de aceptados."]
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

Sin interrumpir la operación actual de Pagos (R20, E14), con fases y gates humanos:

1. **Fase 0 — Fundamentos:** Schema Registry/contratos y envelope común, idempotencia/versión por agregado, DLQ 14d/Archive 30d/Replay, observabilidad y Game Days locales; relevar estado real de Pagos (A11), tamaño real de evento (A40), picos (A10), capacidad del equipo (A17), precios oficiales (A42) y cerrar gate de Seguridad (A16). En paralelo, mejoras locales del status quo endurecido.
2. **Fase 1 — C controlado:** desplegar buses/reglas espejadas y SDK/Port en modo observación (mismo us-east-1, sin cambiar 100/0); validar A25/A34/A35/A38/A44 con PoCs; incorporar Outbox+CDC en dominios críticos y durabilidad de aceptados; activar Canary 90/10; ejecutar Game Days y switchovers; habilitar failover manual solo con criterios de aceptación cumplidos.
3. **Fase 2 — Híbrido (E) condicionado:** si se exige RPO≈0 en críticos, Canary permanente o más robustez, agregar Outbox durable con ACK Nivel 1/2, réplica activo→pasivo con DLQ/lag y standby sombra/switchovers; reutilizar contratos y Port de Fase 1.
4. **Fase 3 — Cell/Home (D) condicionado:** si se exige procesamiento local en us-east-2, Active/Active por clave o residencia/latencia local, habilitar publicación local y ownership por dominio/clave (A51) con rebalanceo y capacidad de absorción; reutilizar Outbox, home/epoch, replicador y fencing.
5. **Compatibilidad y rollback:** cada fase se habilita por cohortes/dominios con feature flags y modo observación; contratos retrocompatibles; rollback a la fase anterior sin cambiar contratos de negocio; coexistencia de productores legados en lane de menor garantía hasta migrar (A27). Comunicación a squads, SRE/Plataforma, Seguridad y referentes por los canales habituales; este RFC queda en `draft` para revisión.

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

## Referencias

- ADR dueño: `05-adr.md` (ADR-0002, `accepted`).
- Brief: `00-brief.md` (R1–R20, análisis de intake, correspondencia de etiquetas, checklist de cobertura 4.1–4.4).
- Evidencia y supuestos: `01-evidence.md` (E1–E16, A1–A51).
- Matriz y sensibilidad: `03-tradeoff.json`.
- Challenge: `04-challenge/round-1.md`, `04-challenge/dissent.md`.
- Hojas de opción: `02-options/a-status-quo.md` a `e-hybrid.md`.
- Modelo C4: `../../models/pagos-multiregion/c4.json`; diagramas Mermaid en `../../diagrams/pagos-multiregion/`.
- Trail: `trail.jsonl`.
- Fuente original: `intake/Challenge Tech Leader - Tech Solutions (Event-Driven Multi-Región).pdf`, SHA-256 registrado en `00-brief.md` (E16).
