# Componentes — Control de Región Activa (Global Endpoints + ARC + Port) (Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo))

<!-- Generado por scripts/render_c4.py desde models/pagos-multiregion/c4.json — no editar a mano -->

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
