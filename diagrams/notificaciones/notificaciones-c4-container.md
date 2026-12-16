# Contenedores — Plataforma de Notificaciones

<!-- Generado por scripts/render_c4.py desde models/notificaciones/c4.json — no editar a mano -->

```mermaid
flowchart LR
  subgraph sys["Sistema: Plataforma de Notificaciones"]
    n_portal["Portal de Preferencias<br/>[React]<br/>Interfaz web para configurar preferencias."]
    n_api["API de Notificaciones<br/>[Python / FastAPI]<br/>Expone preferencias y orquesta envíos."]
    n_worker["Worker de Envío<br/>[Python / Celery]<br/>Consume la cola y envía notificaciones."]
    n_db["Base de Preferencias<br/>[PostgreSQL]<br/>Almacena preferencias y plantillas."]
    n_cola["Cola de Envíos<br/>[RabbitMQ]<br/>Desacopla la API del envío efectivo."]
  end
  n_usuario(["Usuario interno<br/>Configura preferencias y recibe notificaciones."])
  n_crm["CRM<br/>Sistema externo que sincroniza contactos."]
  n_proveedor_email["Proveedor de Email<br/>Servicio externo de envío de correos."]
  n_proveedor_sms["Pasarela SMS<br/>Servicio externo de envío de SMS."]
  class n_portal container;
  class n_api container;
  class n_worker container;
  class n_db container;
  class n_cola container;
  class n_usuario person;
  class n_crm external_system;
  class n_proveedor_email external_system;
  class n_proveedor_sms external_system;
  n_usuario -->|"Configura preferencias [HTTPS]"| n_portal
  n_portal -->|"Consulta y actualiza [HTTPS/JSON]"| n_api
  n_crm -->|"Sincroniza contactos [HTTPS/JSON]"| n_api
  n_api -->|"Lee y escribe [SQL]"| n_db
  n_api -->|"Publica envíos [AMQP]"| n_cola
  n_worker -->|"Consume envíos [AMQP]"| n_cola
  n_worker -->|"Envía correos [HTTPS API]"| n_proveedor_email
  n_worker -->|"Envía SMS [HTTPS API]"| n_proveedor_sms
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```
