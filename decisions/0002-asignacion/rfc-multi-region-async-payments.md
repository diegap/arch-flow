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

Los squads publican contra un **bus lógico** usando un SDK/Port que encapsula la región activa, el home del dominio, la época, el TTL de caché, los reintentos y la validación de esquemas. El enrutamiento se resuelve con **EventBridge Global Endpoints + Route 53 ARC** para el failover regional y/o un **Port cacheado** (`active_region`, `home`, `epoch/version`, TTL 5–30 s) para el contrato lógico, Canary y fencing; una PoC debe confirmar hasta dónde ARC cubre dominio/partición/época y si hace falta Port complementario.

El sobre común del evento incluye identidad estable (`event_id`), agregado (`payment_id`), versión del agregado, versión de esquema, región de origen, época y correlación. La lógica de negocio no codifica regiones ni nombres de bus.

### Consumo, idempotencia y orden

Hay un **consumidor activo/home por dominio** con single-writer por agregado y escritura condicional/fencing por época. La idempotencia se implementa en dos capas: deduplicación de recepción por `event_id` y deduplicación de efecto/última versión por `payment_id#version`. El orden es por agregado con versión/secuencia y buffer de huecos; no hay orden global. Si se usa SQS FIFO, el orden es regional y el paso a DLQ lo rompe. Global Tables se usa para réplica de lectura/estado, no como árbitro de ownership.

El consumidor standby de us-east-2 se mantiene templado, valida esquemas y retención, y **retiene sin descarte destructivo** hasta la promoción. Esta es una reinterpretación explícita de la letra «ack o descarta» de la opción fuente y requiere acuerdo del sponsor.

### Durabilidad de eventos aceptados y Outbox + CDC

El enrutamiento activo por sí solo cambia el destino de las publicaciones nuevas, no mueve eventos ya aceptados por la región que falla. Para cumplir el requisito de no pérdida se incorpora como requisito de implementación la **durabilidad de eventos aceptados**: replicar los eventos aceptados del bus activo al pasivo, o usar Outbox/CDC replicado o Archive con forwarder, con lag observable, replay idempotente y reconciliación por `event_id`.

En dominios críticos como Pagos, un **Transactional Outbox** persiste el cambio de estado y el evento en la misma transacción; un mecanismo CDC (DynamoDB Streams o RDS/Aurora + EventBridge Pipes) publica con reintentos y DLQ. En Fase 1 se confirma tras durabilidad local/Outbox y ACK de bus, con replicación asíncrona de aceptados. El ACK de replicación generalizado/Nivel 2 y RPO≈0 en efecto/estado corresponden a Fase 2 (Híbrido).

### Failover, Canary y observabilidad

- **Failover:** runbook manual con detección, confirmación de caída o drenaje, incremento de época, conmutación de routing/Port, propagación del TTL, promoción del consumidor us-east-2, drenaje del backlog y reconciliación; failback planificado con nuevo epoch y reconciliación. Objetivo candidato: RTO ≤15 min con standby templado.
- **Canary 90/10:** el 10% se asigna por cohorte/dominio/tenant/ruta de productor y publica cross-region hacia el endpoint activo en us-east-1; el home sigue en us-east-1. El Canary valida origen, publicación cross-region, replicación y dedupe, pero no la promoción del consumidor us-east-2: eso se valida con standby templado, probes y switchovers programados.
- **Observabilidad y errores:** metadata de trazabilidad, lag de Outbox/replicación/estado, antigüedad de eventos aceptados no consumidos, lease/época, duplicados y DLQ; Archive 30 días, DLQ 14 días, replay idempotente, Schema Registry con retrocompatibilidad y Game Days de failover/failback.

## Roadmap evolutivo C → E → D

| Fase | Qué se implementa | Cuándo avanzar | Qué se reutiliza |
|---|---|---|---|
| **Fase 0 — Fundamentos y línea base** | Contratos/Schema Registry, envelope común, idempotencia/versión por agregado, DLQ/Archive/Replay, observabilidad, Game Days; relevamiento de Pagos (estado actual, tamaño real, picos, precios, equipo) y gate de Seguridad | Contratos e idempotencia validados en un dominio piloto; insumos y gate de Seguridad cerrados | Base común para C, E y D; evita trabajo descartable |
| **Fase 1 — Active Routing (C)** | SDK/Port con bus lógico, ARC/Port, Outbox+CDC en críticos, durabilidad de aceptados, standby templado retenedor, Canary 90/10, failover manual y Game Days | PoCs de replicación/ARC/standby/runbook aprobadas; si se exige RPO≈0 en críticos, sombra completa, ACK Nivel 2 generalizado o Canary permanente → evaluar Fase 2 | SDK/Port, envelope, Outbox, DLQ/Archive, métricas de lag/época |
| **Fase 2 — Híbrido (E)** | Outbox durable con ACK graduado Nivel 1/2 (incluido ACK de replicación en críticos), réplica activo→pasivo sin bucles, DLQ de replicación, consumidor sombra con read-model, probes continuos y switchovers programados | Si se exige procesamiento local en us-east-2 o Active/Active real por clave → evaluar Fase 3; si no, E puede ser estado estable | Todo lo de Fase 1 más replicación/ACK y sombra |
| **Fase 3 — Cell/Home (D) con ownership por clave** | Publicación local generalizada, ownership por dominio/clave en el Port, rebalanceo/fencing por clave, standby retenedor por celda, réplica de estado promovible y capacidad de absorción | Requisito confirmado de procesamiento local en us-east-2, Active/Active por clave, residencia o latencia local; PoCs de replicación/estado/fencing/rebalanceo/Game Days | Outbox/CDC, home/época, replicador, fencing y observabilidad de E |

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

## Adopción y migración

El principio es que Pagos siga publicando y consumiendo en us-east-1 durante todas las fases; la topología nueva se activa de forma aditiva. La migración es por cohortes/dominios con feature flags, contratos retrocompatibles, modo observación del SDK/Port y rollback por dominio. Los productores legados con `PutEvents` directo conviven en una lane de menor garantía hasta migrar. La secuencia propuesta es: fundamentos y contratos → SDK/Port en observación en us-east-1 → Outbox/CDC en dominios críticos y durabilidad de aceptados → Canary 90/10 → Game Days y failover manual → Fase 2/3 solo si los disparadores se confirman.

## Gaps declarados y cómo cerrarlos

| Tema a validar | Supuesto actual | Cómo se valida | Señal para revisar la decisión |
|---|---|---|---|
| Estado actual de Pagos | Región única, `PutEvents` directo sin Outbox | Relevamiento de arquitectura, motor de datos y publicadores | Si ya existe Outbox/CDC, baja el costo de C/D/E |
| Tamaño de evento | Techo 64 KB sin medición real; rango 1–256 KB | Telemetría p50/p95/máx de 30–90 días | Si el promedio es alto, transferencia/retención pueden dominar |
| Precios y costo | Sin precios oficiales ni techo financiero | Cotización AWS/FinOps y modelo relativo con tamaño real | Si el costo supera el umbral, revisar alcance u opción |
| Capacidades de ARC/Global Endpoints | ARC resuelve failover regional; Port puede requerirse para partición/home/época | PoC en cuentas separadas midiendo ruteo 90/10, partición y latencia | Si ARC no cubre partición/epoch, confirmar que hace falta Port y su costo |
| Replicación de aceptados | Replicador/transporte durable alcanza lag p95 ≤1 min/máx ≤5 min a pico 3x | Prueba de carga a ~24 TPS, fallo inyectado, DLQ y reconciliación por `event_id` | Si el lag o el costo no son aceptables, pasar a Híbrido o aceptar RPO mayor con firma |
| Capacidad del equipo | Equipo de plataforma puede operar control plane, standby y Game Days | Inventario de squads, on-call y capacidad; prototipo de SDK/plantillas | Si el equipo es chico, Fase 0/A reforzado en lugar de C Fase 1 |
| Seguridad/PCI/PII | Ausencia de requisitos no verificada; KMS/mínimo privilegio | Gate de Seguridad: IAM cross-account, KMS, auditoría, retención, alcance PCI | Sin gate aprobado no se replica producción a us-east-2 |
| RPO 0 por nivel | Supuesto de comparación RPO ≤5 min/RTO ≤15 min; lag p95 ≤1 min/máx ≤5 min | Taller con negocio y definición por nivel (bus/efecto/estado), medición end-to-end y reconciliación | Si exige RPO 0 en efecto/estado o RTO de segundos, revisar a Híbrido/Dual Publish |

## Preguntas abiertas para el sponsor / conversación

- ¿Cuál es el RPO/RTO real del negocio y qué significa RPO 0 por nivel (evento en bus, efecto aplicado, estado replicado)?
- ¿El Canary 90/10 es ventana transitoria, estado permanente o split por evento; se exige consumo local en us-east-2?
- ¿Se acepta la reinterpretación del standby como retención sin descarte destructivo?
- ¿Qué mecanismo de durabilidad de aceptados se financiará y con qué SLO de lag?
- ¿Cuál es el estado actual de Pagos, tamaño real de evento, picos y presupuesto?
- ¿Hay requisitos PCI/PII/KMS/residencia y quién firma el gate de Seguridad?
- ¿Qué capacidad de plataforma/on-call hay para operar el control plane y los Game Days?
- ¿Cuándo se activa Fase 2 (Híbrido) y Fase 3 (Cell/Home por clave) según los disparadores?

## Para la conversación de 1h

**Ideas que deberían quedar:** (1) el problema es multi-región con tres estados y un volumen moderado; (2) evaluamos cinco enfoques y la matriz da un empate técnico, no un ganador por 0,05; (3) la propuesta es una Fase 1 mínima de Active Routing con cimientos reutilizables y un roadmap C→E→D; (4) la durabilidad de aceptados, el fencing y la idempotencia son las condiciones técnicas reales; (5) los gaps son de validación con PoCs y gates, no de diseño sin resolver.

**Concesiones que conviene hacer temprano:** la frontera C/E es fina y si C3 se corrige a 2 por A34, E pasa a liderar 3,55 vs 3,45; el Canary no prueba la promoción del consumidor us-east-2; sin precios, tamaño real ni headcount no se puede afirmar que C sea más barata u operable que E; el status quo endurecido no es el estado actual.

**Preguntas para devolver al entrevistador:** ¿qué RPO/RTO y apetito de riesgo tiene Pagos?, ¿qué significa 90/10 y qué debe demostrar el Canary?, ¿cuál es la capacidad real del equipo de plataforma?, ¿qué evidencia de AWS/ARC y de replicación se acepta antes de invertir?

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
