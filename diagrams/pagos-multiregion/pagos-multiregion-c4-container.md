# Contenedores — Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo)

<!-- Generado por scripts/render_c4.py desde models/pagos-multiregion/c4.json — no editar a mano -->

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
