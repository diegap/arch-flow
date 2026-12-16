---
name: c4-mermaid
description: Modelar un sistema en C4 con models/<system>/c4.json y generar diagramas Mermaid (.md + .mmd) reproducibles y visualizables en GitHub/IDE sin servicios externos
---

# C4 + Mermaid

Usá esta skill cuando se pidan diagramas C4 o al llegar a la fase `express` del dossier.

## Fuente de verdad y salida generada

- Modelo: `models/<system>/c4.json` (un sistema por archivo; `<system>` = `system.id`, kebab-case).
- Salida: `diagrams/<system>/<system>-c4-context.{md,mmd}`, `<system>-c4-container.{md,mmd}`, `<system>-c4-component-<containerId>.{md,mmd}`.
  - `.mmd`: fuente Mermaid pura, determinística.
  - `.md`: documento Markdown con encabezado y bloque ```` ```mermaid ```` embebido; GitHub, VS Code y la mayoría de los visores lo renderizan sin abrir servicios externos.
- **Nunca edites a mano** `.md` ni `.mmd`: `python3 scripts/render_c4.py` los regenera de forma determinística. `--check` falla si están desactualizados.

```bash
python3 scripts/render_c4.py --system <system>
python3 scripts/render_c4.py --check
```

## Esquema de `c4.json`

```json
{
  "system": { "id": "notificaciones", "name": "Plataforma de Notificaciones", "description": "..." },
  "people": [{ "id": "usuario", "name": "Usuario interno", "description": "..." }],
  "softwareSystems": [{ "id": "crm", "name": "CRM", "description": "..." }],
  "containers": [
    { "id": "api", "name": "API de Notificaciones", "technology": "Python / FastAPI", "description": "..." }
  ],
  "components": [
    { "id": "api-prefs", "name": "Gestor de Preferencias", "container": "api", "technology": "Python", "description": "..." }
  ],
  "relationships": [
    { "from": "usuario", "to": "portal", "label": "Configura preferencias", "technology": "HTTPS" }
  ]
}
```

Reglas:

- IDs en kebab-case inglés (`api-prefs`, `proveedor-email`); todo lo visible (name, technology, description, label) en español.
- `softwareSystems` son sistemas **externos**; el sistema propio es `system`. Los contenedores pertenecen implícitamente a `system`; los componentes referencian `container` por id.
- `relationships`: `from`/`to` deben existir; `label` es la intención en español; `technology` es el protocolo/tecnología (se muestra entre corchetes). Sin auto-relaciones.
- Las vistas se derivan automáticamente; las relaciones se filtran por nivel:
  - **Contexto:** personas, sistema propio y sistemas externos; sólo relaciones en las que participa el sistema (persona→sistema, externo→sistema, sistema→externo).
  - **Contenedores:** contenedores del sistema (dentro del límite) + personas/sistemas externos relacionados; relaciones con al menos un contenedor como extremo.
  - **Componentes:** por cada contenedor con componentes: sus componentes (dentro del límite) + otros contenedores/personas/externos relacionados; sólo relaciones que tocan un componente.
- Escribí relaciones explícitas para cada nivel que quieras mostrar. Una sola relación por par origen→destino en la misma vista.
- Nada de relaciones inventadas: deben surgir del ADR/RFC/evidencia; si son supuestos, registralos en el dossier.

## Niveles C4: qué va en cada uno

- **Contexto (nivel 1):** personas y sistemas; el sistema propio como una caja; sin contenedores ni componentes.
- **Contenedores (nivel 2):** unidades desplazables del sistema (web, API, worker, base de datos, cola), con tecnología; personas y sistemas externos. No mostrar componentes.
- **Componentes (nivel 3):** sólo dentro de un contenedor; qué hace cada componente y con quién habla (otros contenedores, externos). No hace falta para contenedores triviales.

## Visualización

- **GitHub / GitLab / VS Code / IDEs compatibles**: abrir el `.md` generado; el bloque `mermaid` se renderiza inline, sin links externos ni servicios de terceros.
- **Fuente/edición**: `.mmd` es texto plano diff-friendly; para cambiar el diagrama se edita `c4.json` y se regenera.
- **Opcional**: pegar el contenido `.mmd` en cualquier renderer Mermaid local/online (p. ej. mermaid.live) para inspección; no es necesario para el repo.
- Limitación: Mermaid calcula el layout automáticamente; no hay posicionamiento manual ni edición visual como en un canvas. Si un diagrama queda ilegible, reducí elementos o separá vistas por nivel/contenedor.

## Al terminar

```bash
python3 scripts/render_c4.py --system <system>
python3 scripts/render_c4.py --check
python3 scripts/arch.py validate <id>
```

Registrá el evento en el trail del dossier (`arch.py log`) y recordá a la persona que el gate `artifacts_done` lo registra ella.
