#!/usr/bin/env python3
"""Render C4 models (JSON) to deterministic Mermaid diagrams.

Stdlib only (Python 3.9+). No network, no timestamps, no randomness:
the same model always produces byte-identical output.

Model location:  models/<system>/c4.json
Output:          diagrams/<system>/<system>-c4-<level>[-<container>].{md,mmd}
                 (.md embeds a Mermaid fenced block for GitHub/IDE preview;
                  .mmd is the raw Mermaid source)

Usage:
    python3 scripts/render_c4.py                 # render every model
    python3 scripts/render_c4.py --system NAME   # render one model
    python3 scripts/render_c4.py --check         # fail if committed diagrams are stale
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

LEVEL_NAMES = {
    "context": "Contexto",
    "container": "Contenedores",
    "component": "Componentes",
}

CLASS_DEFS = {
    "person": ("#e7f5ff", "#1864ab"),
    "system": ("#dbe4ff", "#364fc7"),
    "external_system": ("#f1f3f5", "#495057"),
    "container": ("#d3f9d8", "#2b8a3e"),
    "component": ("#fff3bf", "#e67700"),
}


# --------------------------------------------------------------------------
# Model validation (kept compatible with arch.py / dossier schema)
# --------------------------------------------------------------------------

def validate_model(data: Any) -> List[str]:
    errors: List[str] = []
    if not isinstance(data, dict):
        return ["model: root must be a JSON object"]

    system = data.get("system")
    if not isinstance(system, dict):
        errors.append("model: 'system' object is required")
    else:
        if not isinstance(system.get("id"), str) or not ID_RE.match(system.get("id", "")):
            errors.append("model: system.id must match ^[a-z0-9][a-z0-9-]*$")
        if not isinstance(system.get("name"), str) or not system.get("name", "").strip():
            errors.append("model: system.name is required")

    seen: Dict[str, str] = {}

    def check_items(key: str, required: Tuple[str, ...]) -> List[Dict[str, Any]]:
        items = data.get(key, [])
        if not isinstance(items, list):
            errors.append("model: '%s' must be a list" % key)
            return []
        out: List[Dict[str, Any]] = []
        for i, item in enumerate(items):
            where = "%s[%d]" % (key, i)
            if not isinstance(item, dict):
                errors.append("%s: must be an object" % where)
                continue
            ok = True
            for field in required:
                if not isinstance(item.get(field), str) or not item.get(field, "").strip():
                    errors.append("%s: field '%s' is required" % (where, field))
                    ok = False
            oid = item.get("id")
            if isinstance(oid, str):
                if not ID_RE.match(oid):
                    errors.append("%s: id '%s' does not match kebab-case" % (where, oid))
                if oid in seen:
                    errors.append("%s: duplicate id '%s' (also in %s)" % (where, oid, seen[oid]))
                else:
                    seen[oid] = where
            if ok:
                out.append(item)
        return out

    people = check_items("people", ("id", "name"))
    systems = check_items("softwareSystems", ("id", "name"))
    containers = check_items("containers", ("id", "name", "technology"))
    components = check_items("components", ("id", "name", "container"))

    container_ids = {c["id"] for c in containers if isinstance(c.get("id"), str)}
    for comp in components:
        if comp.get("container") not in container_ids:
            errors.append("components: '%s' references unknown container '%s'" % (comp.get("id"), comp.get("container")))

    all_ids = set(seen.keys())
    if isinstance(system, dict) and isinstance(system.get("id"), str):
        all_ids.add(system["id"])

    rels = data.get("relationships", [])
    if not isinstance(rels, list):
        errors.append("model: 'relationships' must be a list")
        rels = []
    for i, rel in enumerate(rels):
        where = "relationships[%d]" % i
        if not isinstance(rel, dict):
            errors.append("%s: must be an object" % where)
            continue
        for field in ("from", "to", "label"):
            if not isinstance(rel.get(field), str) or not rel.get(field, "").strip():
                errors.append("%s: field '%s' is required" % (where, field))
        if rel.get("from") and rel.get("from") == rel.get("to"):
            errors.append("%s: self-referencing relationship" % where)
        for end in ("from", "to"):
            if rel.get(end) and rel.get(end) not in all_ids:
                errors.append("%s: unknown element '%s'" % (where, rel.get(end)))
        tech = rel.get("technology")
        if tech is not None and not isinstance(tech, str):
            errors.append("%s: 'technology' must be a string" % where)

    _ = (people, systems)
    return errors


def load_model(path: Path) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    if not path.exists():
        return None, ["model not found: %s" % path]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return None, ["model is not valid JSON: %s" % exc]
    errors = validate_model(data)
    if errors:
        return None, errors
    return data, []


# --------------------------------------------------------------------------
# Mermaid rendering
# --------------------------------------------------------------------------

def _mid(node_id: str) -> str:
    """Deterministic Mermaid-safe node id."""
    return "n_" + re.sub(r"[^a-zA-Z0-9_]", "_", node_id)


def _esc(text: str) -> str:
    """Escape text for use inside a Mermaid quoted label."""
    text = str(text).replace("\r", " ").replace("\n", " ")
    text = text.replace('"', "'").replace("|", "/")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _node_label(node: Dict[str, Any], kind: str) -> str:
    parts = [_esc(node["name"])]
    tech = node.get("technology")
    if tech:
        parts.append("[%s]" % _esc(tech))
    desc = node.get("description")
    if desc:
        parts.append(_esc(desc))
    if kind == "person":
        return "<br/>".join(parts)
    return "<br/>".join(parts)


def _node_decl(node: Dict[str, Any], kind: str) -> str:
    nid = _mid(node["id"])
    label = _node_label(node, kind)
    if kind == "person":
        return '%s(["%s"])' % (nid, label)
    if kind == "external_system":
        return '%s["%s"]' % (nid, label)
    if kind == "container":
        return '%s["%s"]' % (nid, label)
    if kind == "component":
        return '%s["%s"]' % (nid, label)
    return '%s["%s"]' % (nid, label)


def _class_stmt(node: Dict[str, Any], kind: str) -> str:
    return "class %s %s;" % (_mid(node["id"]), kind)


def _rel_line(rel: Dict[str, Any]) -> str:
    label = _esc(rel["label"])
    tech = rel.get("technology")
    if tech:
        label = "%s [%s]" % (label, _esc(tech))
    return '%s -->|"%s"| %s' % (_mid(rel["from"]), label, _mid(rel["to"]))


def _class_defs() -> List[str]:
    lines = []
    for kind, (fill, stroke) in CLASS_DEFS.items():
        lines.append("classDef %s fill:%s,stroke:%s,color:#212529;" % (kind, fill, stroke))
    return lines


def build_mermaid(model: Dict[str, Any], level: str, container_id: Optional[str] = None) -> Optional[str]:
    """Build a deterministic Mermaid flowchart for a C4 view."""
    system = model["system"]
    people = model.get("people", [])
    externals = model.get("softwareSystems", [])
    containers = model.get("containers", [])
    components = model.get("components", [])
    rels = model.get("relationships", [])

    if level == "context":
        nodes: List[Tuple[Dict[str, Any], str]] = []
        nodes += [(p, "person") for p in people]
        nodes += [({"id": system["id"], "name": system["name"], "description": system.get("description", "")}, "system")]
        nodes += [(s, "external_system") for s in externals]
        allowed = {n["id"] for n, _ in nodes}
        visible_rels = [r for r in rels if r.get("from") in allowed and r.get("to") in allowed]
        lines = ["flowchart LR"]
        lines.append('  subgraph ctx["Contexto — %s"]' % _esc(system["name"]))
        for node, kind in nodes:
            lines.append("    " + _node_decl(node, kind))
        lines.append("  end")
        lines += ["  " + _class_stmt(n, k) for n, k in nodes]
        lines += ["  " + _rel_line(r) for r in visible_rels]
        lines += ["  " + d for d in _class_defs()]
        return "\n".join(lines) + "\n"

    if level == "container":
        focus = [(c, "container") for c in containers]
        focus_ids = {n["id"] for n, _ in focus}
        ext_nodes: List[Tuple[Dict[str, Any], str]] = []
        for node, kind in [(p, "person") for p in people] + [(s, "external_system") for s in externals]:
            nid = node["id"]
            linked = any((r.get("from") == nid and r.get("to") in focus_ids) or
                         (r.get("to") == nid and r.get("from") in focus_ids) for r in rels)
            if linked:
                ext_nodes.append((node, kind))
        allowed = focus_ids | {n["id"] for n, _ in ext_nodes}
        visible_rels = [r for r in rels if r.get("from") in allowed and r.get("to") in allowed and
                        (r.get("from") in focus_ids or r.get("to") in focus_ids)]
        lines = ["flowchart LR"]
        lines.append('  subgraph sys["Sistema: %s"]' % _esc(system["name"]))
        for node, kind in focus:
            lines.append("    " + _node_decl(node, kind))
        lines.append("  end")
        for node, kind in ext_nodes:
            lines.append("  " + _node_decl(node, kind))
        lines += ["  " + _class_stmt(n, k) for n, k in focus + ext_nodes]
        lines += ["  " + _rel_line(r) for r in visible_rels]
        lines += ["  " + d for d in _class_defs()]
        return "\n".join(lines) + "\n"

    if level == "component":
        if not container_id:
            return None
        container = next((c for c in containers if c.get("id") == container_id), None)
        if container is None:
            return None
        comps = [c for c in components if c.get("container") == container_id]
        if not comps:
            return None
        focus = [(c, "component") for c in comps]
        focus_ids = {n["id"] for n, _ in focus}
        other_nodes: List[Tuple[Dict[str, Any], str]] = []
        for c in containers:
            if c["id"] != container_id:
                other_nodes.append((c, "container"))
        other_nodes += [(p, "person") for p in people]
        other_nodes += [(s, "external_system") for s in externals]
        included_other: List[Tuple[Dict[str, Any], str]] = []
        for node, kind in other_nodes:
            nid = node["id"]
            linked = any((r.get("from") == nid and r.get("to") in focus_ids) or
                         (r.get("to") == nid and r.get("from") in focus_ids) for r in rels)
            if linked:
                included_other.append((node, kind))
        allowed = focus_ids | {n["id"] for n, _ in included_other}
        visible_rels = [r for r in rels if r.get("from") in allowed and r.get("to") in allowed and
                        (r.get("from") in focus_ids or r.get("to") in focus_ids)]
        lines = ["flowchart LR"]
        lines.append('  subgraph cont["Contenedor: %s"]' % _esc(container["name"]))
        for node, kind in focus:
            lines.append("    " + _node_decl(node, kind))
        lines.append("  end")
        for node, kind in included_other:
            lines.append("  " + _node_decl(node, kind))
        lines += ["  " + _class_stmt(n, k) for n, k in focus + included_other]
        lines += ["  " + _rel_line(r) for r in visible_rels]
        lines += ["  " + d for d in _class_defs()]
        return "\n".join(lines) + "\n"

    return None


def _markdown_wrapper(system: Dict[str, Any], level: str, mermaid: str, container: Optional[Dict[str, Any]] = None) -> str:
    title = LEVEL_NAMES.get(level, level.title())
    heading = "%s — %s" % (title, system["name"])
    if level == "component" and container is not None:
        heading = "%s — %s (%s)" % (title, container["name"], system["name"])
    comment = "<!-- Generado por scripts/render_c4.py desde models/%s/c4.json — no editar a mano -->" % system["id"]
    return "# %s\n\n%s\n\n```mermaid\n%s```\n" % (heading, comment, mermaid)


# --------------------------------------------------------------------------
# Pipeline helpers
# --------------------------------------------------------------------------

def expected_outputs_for_model(root: Path, system: str) -> Tuple[List[str], Dict[str, str]]:
    """Return (errors, {filename_within_system_diagram_dir: content})."""
    model_path = Path(root) / "models" / system / "c4.json"
    model, errors = load_model(model_path)
    if model is None:
        return errors, {}
    if model["system"]["id"] != system:
        errors.append("model: system.id '%s' does not match its directory '%s'"
                      % (model["system"]["id"], system))
        return errors, {}

    outputs: Dict[str, str] = {}
    containers = model.get("containers", [])
    scenes: List[Tuple[str, Optional[str]]] = [("context", None), ("container", None)]
    for c in containers:
        if any(comp.get("container") == c["id"] for comp in model.get("components", [])):
            scenes.append(("component", c["id"]))
    container_by_id = {c["id"]: c for c in containers}
    for level, container_id in scenes:
        mermaid = build_mermaid(model, level, container_id)
        if mermaid is None:
            continue
        if level == "context":
            base = "%s-c4-context" % system
        elif level == "container":
            base = "%s-c4-container" % system
        else:
            base = "%s-c4-component-%s" % (system, container_id)
        outputs[base + ".mmd"] = mermaid
        outputs[base + ".md"] = _markdown_wrapper(
            model["system"], level, mermaid,
            container_by_id.get(container_id) if container_id else None,
        )
    return [], outputs


def list_model_systems(root: Path) -> List[str]:
    models_dir = Path(root) / "models"
    if not models_dir.is_dir():
        return []
    return sorted(p.name for p in models_dir.iterdir() if p.is_dir())


def render_system(root: Path, system: str, write: bool = True) -> Tuple[List[str], List[str]]:
    """Render one system. Returns (errors, status_lines)."""
    errors, outputs = expected_outputs_for_model(root, system)
    if errors:
        return errors, []
    out_dir = Path(root) / "diagrams" / system
    lines: List[str] = []
    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
    for name in sorted(outputs):
        path = out_dir / name
        expected = outputs[name]
        if path.exists() and path.read_text(encoding="utf-8") == expected:
            lines.append("unchanged  diagrams/%s/%s" % (system, name))
            continue
        if not write:
            state = "stale     " if path.exists() else "missing   "
            lines.append("%s diagrams/%s/%s" % (state, system, name))
            errors.append("%s diagrams/%s/%s" % (state.strip(), system, name))
            continue
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(expected)
        lines.append("wrote      diagrams/%s/%s" % (system, name))
    return errors, lines


def check_system(root: Path, system: str) -> Tuple[List[str], List[str]]:
    return render_system(root, system, write=False)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Render C4 JSON models to Mermaid (.md + .mmd).")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="repository root")
    parser.add_argument("--system", default=None, help="render only this system (directory under models/)")
    parser.add_argument("--check", action="store_true", help="fail if committed diagrams are stale or missing")
    args = parser.parse_args(argv)

    root = Path(args.root)
    systems = [args.system] if args.system else list_model_systems(root)
    if not systems:
        print("No models found under models/*/c4.json")
        return 1

    all_errors: List[str] = []
    for system in systems:
        errors, lines = render_system(root, system, write=not args.check)
        all_errors.extend(errors)
        for line in lines:
            print(line)
        for error in errors:
            print("ERROR %s" % error, file=sys.stderr)

    if all_errors:
        if args.check:
            print("Diagrams are out of date. Run: python3 scripts/render_c4.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
