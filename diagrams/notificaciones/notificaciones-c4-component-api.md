# Componentes — API de Notificaciones (Plataforma de Notificaciones)

<!-- Generado por scripts/render_c4.py desde models/notificaciones/c4.json — no editar a mano -->

```mermaid
flowchart LR
  subgraph cont["Contenedor: API de Notificaciones"]
    n_api_prefs["Gestor de Preferencias<br/>[Python]<br/>Valida y persiste preferencias."]
    n_api_dispatch["Orquestador de Envíos<br/>[Python]<br/>Encola solicitudes de notificación."]
  end
  n_db["Base de Preferencias<br/>[PostgreSQL]<br/>Almacena preferencias y plantillas."]
  n_cola["Cola de Envíos<br/>[RabbitMQ]<br/>Desacopla la API del envío efectivo."]
  n_crm["CRM<br/>Sistema externo que sincroniza contactos."]
  class n_api_prefs component;
  class n_api_dispatch component;
  class n_db container;
  class n_cola container;
  class n_crm external_system;
  n_api_prefs -->|"Lee y escribe [SQL]"| n_db
  n_api_prefs -->|"Consulta contactos [HTTPS]"| n_crm
  n_api_dispatch -->|"Publica envíos [AMQP]"| n_cola
  n_api_prefs -->|"Solicita confirmación [interno]"| n_api_dispatch
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```
