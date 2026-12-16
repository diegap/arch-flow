# Componentes — Outbox + CDC (dominios críticos) (Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo))

<!-- Generado por scripts/render_c4.py desde models/pagos-multiregion/c4.json — no editar a mano -->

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
