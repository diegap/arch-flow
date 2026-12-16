# Contexto — Plataforma de Mensajería Multi-Región para Pagos (Active Routing evolutivo)

<!-- Generado por scripts/render_c4.py desde models/pagos-multiregion/c4.json — no editar a mano -->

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
