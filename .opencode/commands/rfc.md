---
description: Redacta el RFC opcional del dossier (06-rfc.md) cuando la decisión ya fue aceptada
---

Cargá las skills `architecture-decision` y `adr-and-rfc`. Dossier objetivo: `$ARGUMENTS` (si está vacío, resolvelo con `python3 scripts/arch.py next`).

1. Ejecutá `python3 scripts/arch.py next <id>`. Continuá sólo si la fase es `express` (gate `decision_accepted` registrado). Si no, informá qué falta y detenete.
2. Un RFC es para cambios que afectan a otros equipos o requieren coordinación; si la persona lo pide, redactalo. Copiá `templates/rfc.md` a `decisions/<id>-<slug>/06-rfc.md` y reemplazá todos los tokens (`{{ID}}`, `{{DATE}}`) y `TODO` en español.
3. Reglas del frontmatter: `id` = número del dossier (o el que indique la persona), `title`, `status: draft`, `date` = hoy, `adr` = "<id>" (debe coincidir con el dossier; `validate` lo verifica), `authors` con nombres reales.
4. Contenido: resumen, motivación enlazando requisitos/evidencia, guía de alto nivel, diseño detallado, diagramas C4 enlazados (`.md` con bloque Mermaid y `.mmd` por nivel; si todavía no existen, indicá que se generan con `/c4`), alternativas y drawbacks, estrategia de adopción/migración, preguntas abiertas y referencias. No inventes datos: lo que falte va como pregunta abierta o supuesto.
5. Registrá el evento: `python3 scripts/arch.py log <id> --phase express --actor ai --summary "RFC redactado" --artifacts 06-rfc.md`. Corré `python3 scripts/arch.py validate <id>` y `python3 scripts/arch.py next <id>`.
6. El gate `artifacts_done` es humano: informá qué falta publicar y recordá el comando `python3 scripts/arch.py gate <id> artifacts_done --by "<nombre>" --note "<qué se publicó u omitió>"`. No lo registres salvo pedido explícito.
