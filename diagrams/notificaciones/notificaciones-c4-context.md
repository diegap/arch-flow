# Contexto — Plataforma de Notificaciones

<!-- Generado por scripts/render_c4.py desde models/notificaciones/c4.json — no editar a mano -->

```mermaid
flowchart LR
  subgraph ctx["Contexto — Plataforma de Notificaciones"]
    n_usuario(["Usuario interno<br/>Configura preferencias y recibe notificaciones."])
    n_notificaciones["Plataforma de Notificaciones<br/>Envía correos y SMS a usuarios internos."]
    n_crm["CRM<br/>Sistema externo que sincroniza contactos."]
    n_proveedor_email["Proveedor de Email<br/>Servicio externo de envío de correos."]
    n_proveedor_sms["Pasarela SMS<br/>Servicio externo de envío de SMS."]
  end
  class n_usuario person;
  class n_notificaciones system;
  class n_crm external_system;
  class n_proveedor_email external_system;
  class n_proveedor_sms external_system;
  n_usuario -->|"Usa [HTTPS]"| n_notificaciones
  n_crm -->|"Sincroniza contactos [HTTPS/JSON]"| n_notificaciones
  n_notificaciones -->|"Envía correos [HTTPS API]"| n_proveedor_email
  n_notificaciones -->|"Envía SMS [HTTPS API]"| n_proveedor_sms
  classDef person fill:#e7f5ff,stroke:#1864ab,color:#212529;
  classDef system fill:#dbe4ff,stroke:#364fc7,color:#212529;
  classDef external_system fill:#f1f3f5,stroke:#495057,color:#212529;
  classDef container fill:#d3f9d8,stroke:#2b8a3e,color:#212529;
  classDef component fill:#fff3bf,stroke:#e67700,color:#212529;
```
