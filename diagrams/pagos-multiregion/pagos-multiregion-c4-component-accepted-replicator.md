# Componentes — Replicación de Eventos Aceptados (Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo))

<!-- Generado por scripts/render_c4.py desde models/pagos-multiregion/c4.json — no editar a mano -->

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
