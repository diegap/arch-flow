---
name: c4-excalidraw
description: Modelar un sistema en C4 con models/<system>/c4.json y generar diagramas .excalidraw + SVG reproducibles para revisar en excalidraw.com y GitHub
---

# C4 + Excalidraw

Usá esta skill cuando se pidan diagramas C4 o al llegar a la fase `express` del dossier.

## Fuente de verdad y salida generada

- Modelo: `models/<system>/c4.json` (un sistema por archivo; `<system>` = `system.id`, kebab-case).
- Salida: `diagrams/<system>/<system>-c4-context.excalidraw|svg`, `<system>-c4-container`, `<system>-c4-component-<containerId>`.
- **Nunca edites a mano** `.excalidraw` ni `.svg`: `python3 scripts/render_c4.py` los regenera de forma determinística. `--check` falla si están desactualizados.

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
- Escribí relaciones explícitas para cada nivel que quieras mostrar. Una sola relación por par origen→destino en la misma vista: si hay dos, las flechas y etiquetas se superponen.
- Nada de relaciones inventadas: deben surgir del ADR/RFC/evidencia; si son supuestos, registralos en el dossier.
- El layout es fijo por nivel (Contexto: personas a la izquierda, sistema al centro, externos a la derecha; Contenedores/Componentes: grilla central con límite punteado y nodos externos a los costados). No hay enrutamiento ortogonal ni evitación automática de cruces de etiquetas; si un diagrama queda ilegible, reducí elementos (un nivel por diagrama) o ajustá los textos.

## Uso con excalidraw.com

- Ver/presentar: abrir <https://excalidraw.com> → menú → **Open** → elegir el `.excalidraw` (o arrastrarlo al canvas). Se abre local en el navegador; podés editar en vivo durante la defensa sin afectar al repo.
- Vista previa en GitHub/ADR/RFC: el `.svg` generado se muestra inline y es enlazable desde markdown.
- Exportar a presentación: desde excalidraw.com, Export image → PNG/SVG.
- Compartir por URL: «Share → Shareable link» sube una copia cifrada a los servidores de Excalidraw y devuelve una URL no listada (la clave va en el fragmento). Usalo sólo a conciencia; el archivo del repo sigue siendo la fuente de verdad y un enlace regenerado no actualiza el anterior.
- Las ediciones hechas a mano en excalidraw.com no vuelven al repo: si un cambio sirve, se traslada a `c4.json` y se regenera.

## Niveles C4: qué va en cada uno

- **Contexto (nivel 1):** personas y sistemas; el sistema propio como una caja; sin contenedores ni componentes.
- **Contenedores (nivel 2):** unidades desplazables del sistema (web, API, worker, base de datos, cola), con tecnología; personas y sistemas externos. No mostrar componentes.
- **Componentes (nivel 3):** sólo dentro de un contenedor; qué hace cada componente y con quién habla (otros contenedores, externos). No hace falta para contenedores triviales.
- Despliegue y diagramas dinámicos no los genera el renderer actualmente; si se necesitan, se modelan aparte y se documenta la limitación.

## Al terminar

```bash
python3 scripts/render_c4.py --system <system>
python3 scripts/render_c4.py --check
python3 scripts/arch.py validate <id>
```

Registrá el evento en el trail del dossier (`arch.py log`) y recordá a la persona que el gate `artifacts_done` lo registra ella.
