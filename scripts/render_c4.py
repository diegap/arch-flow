#!/usr/bin/env python3
"""Render C4 models (JSON) to deterministic .excalidraw scenes + SVG previews.

Stdlib only (Python 3.9+). No network, no timestamps, no randomness:
the same model always produces byte-identical output.

Model location:  models/<system>/c4.json
Output:          diagrams/<system>/<system>-c4-<level>[-<container>].{excalidraw,svg}

Usage:
    python3 scripts/render_c4.py                 # render every model
    python3 scripts/render_c4.py --system NAME   # render one model
    python3 scripts/render_c4.py --check         # fail if committed diagrams are stale
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

DEFAULT_ROOT = Path(__file__).resolve().parent.parent

BOX_W = 240
HGAP = 150
VGAP = 44
LEFT = 60
TOP = 150
FONT = 13
LINE_H = 17
ARROW_FONT = 12
ARROW_LINE_H = 15

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# kind -> (fill, stroke, dashed)
STYLE = {
    "person": ("#e7f5ff", "#1864ab", False),
    "system": ("#dbe4ff", "#364fc7", False),
    "external_system": ("#f1f3f5", "#495057", True),
    "container": ("#d3f9d8", "#2b8a3e", False),
    "component": ("#fff3bf", "#e67700", False),
}

LEVEL_NAMES = {
    "context": "Contexto",
    "container": "Contenedores",
    "component": "Componentes",
}


# --------------------------------------------------------------------------
# Model validation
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

    # touch unused lists so malformed entries are not silently ignored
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
# Text & box helpers
# --------------------------------------------------------------------------

def wrap(text: str, width: int) -> List[str]:
    words = text.split()
    if not words:
        return [""]
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def node_lines(node: Dict[str, Any], kind: str) -> List[str]:
    lines: List[str] = wrap(node["name"], 27)
    tech = node.get("technology")
    if tech:
        lines.extend(wrap("[%s]" % tech, 32))
    desc = node.get("description")
    if desc:
        dlines = wrap(desc, 34)
        if len(dlines) > 2:
            dlines = dlines[:2]
            dlines[-1] = dlines[-1].rstrip(".,;") + "…"
        lines.extend(dlines)
    return lines


def make_box(node: Dict[str, Any], kind: str) -> Dict[str, Any]:
    lines = node_lines(node, kind)
    h = max(76, len(lines) * LINE_H + 24)
    return {
        "id": node["id"],
        "kind": kind,
        "name": node["name"],
        "lines": lines,
        "x": 0.0,
        "y": 0.0,
        "w": float(BOX_W),
        "h": float(h),
    }


def stack_column(boxes: List[Dict[str, Any]], x: float, center_y: float) -> None:
    total = sum(b["h"] for b in boxes) + VGAP * max(0, len(boxes) - 1)
    y = center_y - total / 2.0
    for box in boxes:
        box["x"] = float(x)
        box["y"] = float(y)
        y += box["h"] + VGAP


# --------------------------------------------------------------------------
# Scene layout
# --------------------------------------------------------------------------

def _rel_label(rel: Dict[str, Any]) -> str:
    label = rel["label"]
    tech = rel.get("technology")
    if tech:
        label = "%s [%s]" % (label, tech)
    return label


def _add_arrows(scene: Dict[str, Any], rels: List[Dict[str, Any]], box_by_id: Dict[str, Dict[str, Any]],
                allowed: set) -> None:
    for idx, rel in enumerate(rels):
        a, b = rel["from"], rel["to"]
        if a not in allowed or b not in allowed:
            continue
        ba, bb = box_by_id[a], box_by_id[b]
        acx, acy = ba["x"] + ba["w"] / 2.0, ba["y"] + ba["h"] / 2.0
        bcx, bcy = bb["x"] + bb["w"] / 2.0, bb["y"] + bb["h"] / 2.0
        dx, dy = bcx - acx, bcy - acy
        if dx == 0 and dy == 0:
            continue
        # boundary intersection from centre towards the other centre
        t_a = _border_t(ba, dx, dy)
        t_b = _border_t(bb, -dx, -dy)
        sx, sy = acx + dx * t_a, acy + dy * t_a
        ex, ey = bcx - dx * t_b, bcy - dy * t_b
        label = _rel_label(rel)
        lines = wrap(label, 30)
        lw = max(len(line) for line in lines) * ARROW_FONT * 0.58
        lh = len(lines) * ARROW_LINE_H
        # perpendicular offset, always towards the top of the canvas
        length = (dx * dx + dy * dy) ** 0.5
        nx, ny = -dy / length, dx / length
        if ny > 0:
            nx, ny = -nx, -ny
        mx, my = (sx + ex) / 2.0 + nx * 14.0, (sy + ey) / 2.0 + ny * 14.0
        scene["arrows"].append({
            "id": "a-%d-%s-%s" % (idx, a, b),
            "from": a,
            "to": b,
            "sx": sx, "sy": sy, "ex": ex, "ey": ey,
            "label": label,
            "lines": lines,
            "lx": mx - lw / 2.0,
            "ly": my - lh / 2.0,
            "lw": lw,
            "lh": lh,
        })


def _border_t(box: Dict[str, Any], dx: float, dy: float) -> float:
    """Fraction of (dx, dy) from the box centre at which it exits the box."""
    tx = (box["w"] / 2.0) / abs(dx) if dx else float("inf")
    ty = (box["h"] / 2.0) / abs(dy) if dy else float("inf")
    return min(tx, ty)


def _footer(scene: Dict[str, Any], system_id: str) -> Dict[str, Any]:
    max_y = max([TOP] + [b["y"] + b["h"] for b in scene["boxes"]] +
                ([scene["boundary"]["y"] + scene["boundary"]["h"]] if scene["boundary"] else []))
    return {
        "x": float(LEFT),
        "y": max_y + 36.0,
        "text": "Generado desde models/%s/c4.json · No editar a mano" % system_id,
    }


def build_context_scene(model: Dict[str, Any]) -> Dict[str, Any]:
    system = model["system"]
    people = model.get("people", [])
    externals = model.get("softwareSystems", [])

    left = [make_box(p, "person") for p in people]
    center = make_box(system, "system")
    right = [make_box(s, "external_system") for s in externals]

    # columns need non-empty content to compute heights
    def col_h(boxes: List[Dict[str, Any]]) -> float:
        return sum(b["h"] for b in boxes) + VGAP * max(0, len(boxes) - 1)

    max_h = max(col_h(left), center["h"], col_h(right), 120.0)
    cy = TOP + max_h / 2.0
    stack_column(left, LEFT, cy)
    center["x"] = float(LEFT + BOX_W + HGAP)
    center["y"] = cy - center["h"] / 2.0
    stack_column(right, LEFT + 2 * (BOX_W + HGAP), cy)

    boxes = left + [center] + right
    box_by_id = {b["id"]: b for b in boxes}
    scene: Dict[str, Any] = {
        "level": "context",
        "title": "Contexto — %s" % system["name"],
        "subtitle": "C4 · Nivel 1 (Contexto) · Sistema: %s" % system["name"],
        "boundary": None,
        "boxes": boxes,
        "arrows": [],
    }
    allowed = set(box_by_id.keys())
    rels = [r for r in model.get("relationships", [])
            if (r["from"] == system["id"] or r["to"] == system["id"])]
    _add_arrows(scene, rels, box_by_id, allowed)
    scene["footer"] = _footer(scene, system["id"])
    return scene


def _focus_layout(focus: List[Dict[str, Any]], boundary_label: str,
                  candidates_left: List[Dict[str, Any]], candidates_right: List[Dict[str, Any]],
                  cols: int) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    cols = max(1, min(cols, len(focus)))
    rows = (len(focus) + cols - 1) // cols
    row_h = max(b["h"] for b in focus)
    boundary_x = float(LEFT + BOX_W + HGAP * 0.9)
    boundary_y = float(TOP)
    boundary_w = cols * BOX_W + (cols - 1) * HGAP + 64.0
    grid_x = boundary_x + 32.0
    grid_y = boundary_y + 56.0
    for i, box in enumerate(focus):
        r, c = divmod(i, cols)
        box["x"] = grid_x + c * (BOX_W + HGAP)
        box["y"] = grid_y + r * (row_h + VGAP)
    boundary_h = 56.0 + rows * row_h + (rows - 1) * VGAP + 32.0
    boundary = {
        "x": boundary_x, "y": boundary_y, "w": boundary_w, "h": boundary_h,
        "label": boundary_label,
    }
    center_y = boundary_y + 56.0 + (rows * row_h + (rows - 1) * VGAP) / 2.0
    stack_column(candidates_left, LEFT, center_y)
    right_x = boundary_x + boundary_w + HGAP
    stack_column(candidates_right, right_x, center_y)
    boxes = focus + candidates_left + candidates_right
    return boundary, boxes


def _classify_external(model: Dict[str, Any], focus_ids: set,
                       all_nodes: Dict[str, Tuple[Dict[str, Any], str]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rels = model.get("relationships", [])
    left: List[Dict[str, Any]] = []
    right: List[Dict[str, Any]] = []
    for node_id, (node, kind) in all_nodes.items():
        if node_id in focus_ids:
            continue
        outgoing_to_focus = any(r["from"] == node_id and r["to"] in focus_ids for r in rels)
        incoming_from_focus = any(r["to"] == node_id and r["from"] in focus_ids for r in rels)
        if not outgoing_to_focus and not incoming_from_focus:
            continue
        box = make_box(node, kind)
        if kind == "person" or outgoing_to_focus:
            left.append(box)
        else:
            right.append(box)
    return left, right


def build_container_scene(model: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    system = model["system"]
    containers = model.get("containers", [])
    if not containers:
        return None
    focus = [make_box(c, "container") for c in containers]
    focus_ids = {b["id"] for b in focus}
    nodes: Dict[str, Tuple[Dict[str, Any], str]] = {}
    for p in model.get("people", []):
        nodes[p["id"]] = (p, "person")
    for s in model.get("softwareSystems", []):
        nodes[s["id"]] = (s, "external_system")
    left_nodes, right_nodes = _classify_external(model, focus_ids, nodes)
    cols = 2 if len(focus) <= 4 else 3
    boundary, boxes = _focus_layout(
        focus,
        "Sistema: %s [límite]" % system["name"],
        left_nodes, right_nodes, cols,
    )
    box_by_id = {b["id"]: b for b in boxes}
    scene: Dict[str, Any] = {
        "level": "container",
        "title": "Contenedores — %s" % system["name"],
        "subtitle": "C4 · Nivel 2 (Contenedores) · Sistema: %s" % system["name"],
        "boundary": boundary,
        "boxes": boxes,
        "arrows": [],
    }
    rels = [r for r in model.get("relationships", [])
            if (r["from"] in focus_ids and r["to"] in box_by_id) or
               (r["to"] in focus_ids and r["from"] in box_by_id)]
    _add_arrows(scene, rels, box_by_id, set(box_by_id.keys()))
    scene["footer"] = _footer(scene, system["id"])
    return scene


def build_component_scene(model: Dict[str, Any], container: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    system = model["system"]
    comps = [c for c in model.get("components", []) if c.get("container") == container["id"]]
    if not comps:
        return None
    focus = [make_box(c, "component") for c in comps]
    focus_ids = {b["id"] for b in focus}
    nodes: Dict[str, Tuple[Dict[str, Any], str]] = {}
    for c in model.get("containers", []):
        if c["id"] != container["id"]:
            nodes[c["id"]] = (c, "container")
    for p in model.get("people", []):
        nodes[p["id"]] = (p, "person")
    for s in model.get("softwareSystems", []):
        nodes[s["id"]] = (s, "external_system")
    left_nodes, right_nodes = _classify_external(model, focus_ids, nodes)
    cols = 2 if len(focus) <= 4 else 3
    boundary, boxes = _focus_layout(
        focus,
        "Contenedor: %s [límite]" % container["name"],
        left_nodes, right_nodes, cols,
    )
    box_by_id = {b["id"]: b for b in boxes}
    scene: Dict[str, Any] = {
        "level": "component",
        "title": "Componentes — %s (%s)" % (container["name"], system["name"]),
        "subtitle": "C4 · Nivel 3 (Componentes) · Contenedor: %s" % container["name"],
        "boundary": boundary,
        "boxes": boxes,
        "arrows": [],
    }
    rels = [r for r in model.get("relationships", [])
            if (r["from"] in focus_ids or r["to"] in focus_ids)]
    _add_arrows(scene, rels, box_by_id, set(box_by_id.keys()))
    scene["footer"] = _footer(scene, system["id"])
    return scene


def build_scenes(model: Dict[str, Any]) -> List[Dict[str, Any]]:
    scenes = [build_context_scene(model)]
    container_scene = build_container_scene(model)
    if container_scene:
        scenes.append(container_scene)
    for container in model.get("containers", []):
        comp_scene = build_component_scene(model, container)
        if comp_scene:
            scenes.append(comp_scene)
    return scenes


# --------------------------------------------------------------------------
# Excalidraw emitter
# --------------------------------------------------------------------------

def _seed(key: str) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % (2 ** 31 - 1)


def _base_element(el_id: str, el_type: str, x: float, y: float, w: float, h: float,
                  stroke: str, bg: str, **extra: Any) -> Dict[str, Any]:
    seed = _seed(el_id)
    el: Dict[str, Any] = {
        "id": el_id,
        "type": el_type,
        "x": round(x, 2),
        "y": round(y, 2),
        "width": round(w, 2),
        "height": round(h, 2),
        "angle": 0,
        "strokeColor": stroke,
        "backgroundColor": bg,
        "fillStyle": "solid",
        "strokeWidth": 2,
        "strokeStyle": "solid",
        "roughness": 1,
        "opacity": 100,
        "groupIds": [],
        "frameId": None,
        "roundness": None,
        "seed": seed,
        "version": 1,
        "versionNonce": seed,
        "isDeleted": False,
        "boundElements": None,
        "updated": 1,
        "link": None,
        "locked": False,
    }
    el.update(extra)
    return el


def _text_element(el_id: str, x: float, y: float, lines: List[str], font_size: float,
                  color: str, container_id: Optional[str] = None,
                  align: str = "center") -> Dict[str, Any]:
    text = "\n".join(lines)
    w = max(1, max(len(line) for line in lines)) * font_size * 0.6
    h = len(lines) * font_size * 1.25
    return _base_element(
        el_id, "text", x, y, w, h, color, "transparent",
        strokeWidth=1, roughness=0,
        text=text, fontSize=font_size, fontFamily=2,
        textAlign=align, verticalAlign="middle",
        containerId=container_id, originalText=text,
        lineHeight=1.25, autoResize=True,
    )


def _bound_text_xy(cx: float, cy: float, lines: List[str], font_size: float) -> Tuple[float, float]:
    w = max(1, max(len(line) for line in lines)) * font_size * 0.6
    h = len(lines) * font_size * 1.25
    return cx - w / 2.0, cy - h / 2.0


def scene_to_excalidraw(scene: Dict[str, Any], system_id: str) -> Dict[str, Any]:
    elements: List[Dict[str, Any]] = []

    def text(id_: str, x: float, y: float, lines: List[str], size: float,
             color: str, container_id: Optional[str] = None,
             align: str = "center") -> Dict[str, Any]:
        return _text_element(id_, x, y, lines, size, color, container_id, align)

    # 1. boundary frame + its label (behind everything else)
    boundary = scene["boundary"]
    if boundary:
        elements.append(_base_element(
            "boundary", "rectangle", boundary["x"], boundary["y"], boundary["w"], boundary["h"],
            "#868e96", "transparent",
            strokeStyle="dashed", roughness=0, roundness={"type": 3},
        ))
        elements.append(text("boundary-label", boundary["x"] + 16.0, boundary["y"] + 12.0,
                             [boundary["label"]], 13, "#495057", None, "left"))

    # 2. boxes first, then their bound text (Excalidraw expects containers first)
    box_bounds: Dict[str, List[Dict[str, Any]]] = {}
    box_elements: List[Dict[str, Any]] = []
    text_elements: List[Dict[str, Any]] = []
    for arrow in scene["arrows"]:
        aid = arrow["id"]
        box_bounds.setdefault(arrow["from"], []).append({"id": aid, "type": "arrow"})
        box_bounds.setdefault(arrow["to"], []).append({"id": aid, "type": "arrow"})
    for box in scene["boxes"]:
        bid = "b-" + box["id"]
        fill, stroke, dashed = STYLE[box["kind"]]
        rect = _base_element(
            bid, "rectangle", box["x"], box["y"], box["w"], box["h"],
            stroke, fill,
            strokeWidth=2.5 if box["kind"] in ("system", "container") else 2,
            strokeStyle="dashed" if dashed else "solid",
            roughness=1, roundness={"type": 3},
        )
        rect["boundElements"] = [{"id": "bt-" + box["id"], "type": "text"}] + box_bounds.get(box["id"], [])
        cx = box["x"] + box["w"] / 2.0
        cy = box["y"] + box["h"] / 2.0
        tx, ty = _bound_text_xy(cx, cy, box["lines"], FONT)
        bound_text = text("bt-" + box["id"], tx, ty, box["lines"], FONT, "#212529", bid)
        box_elements.append(rect)
        text_elements.append(bound_text)

    # 3. arrows bound to the boxes, then free-floating arrow labels above them
    arrow_elements: List[Dict[str, Any]] = []
    arrow_labels: List[Dict[str, Any]] = []
    for arrow in scene["arrows"]:
        aid = arrow["id"]
        dx = arrow["ex"] - arrow["sx"]
        dy = arrow["ey"] - arrow["sy"]
        arrow_elements.append(_base_element(
            aid, "arrow", arrow["sx"], arrow["sy"], abs(dx), abs(dy),
            "#495057", "transparent",
            strokeWidth=1.5, roughness=1, roundness={"type": 2},
            points=[[0, 0], [round(dx, 2), round(dy, 2)]],
            lastCommittedPoint=None,
            startBinding={"elementId": "b-" + arrow["from"], "focus": 0, "gap": 0},
            endBinding={"elementId": "b-" + arrow["to"], "focus": 0, "gap": 0},
            startArrowhead=None, endArrowhead="arrow", elbowed=False,
        ))
        arrow_labels.append(text("al-" + aid, arrow["lx"], arrow["ly"], arrow["lines"],
                                 ARROW_FONT, "#343a40"))

    elements.extend(box_elements)
    elements.extend(text_elements)
    elements.extend(arrow_elements)
    elements.extend(arrow_labels)

    # 4. title, subtitle, footer
    elements.append(text("title", LEFT, 24.0, [scene["title"]], 24, "#212529", None, "left"))
    elements.append(text("subtitle", LEFT, 62.0, [scene["subtitle"]], 14, "#495057", None, "left"))
    footer = scene["footer"]
    elements.append(text("footer", footer["x"], footer["y"], [footer["text"]], 11, "#868e96", None, "left"))

    return {
        "type": "excalidraw",
        "version": 2,
        "source": "arch-flow/scripts/render_c4.py",
        "elements": elements,
        "appState": {"gridSize": 20, "viewBackgroundColor": "#ffffff"},
        "files": {},
    }


# --------------------------------------------------------------------------
# SVG emitter
# --------------------------------------------------------------------------

def _svg_text(x: float, y: float, lines: List[str], size: float, color: str,
              anchor: str = "middle", line_h: Optional[float] = None,
              first_bold: bool = False) -> str:
    lh = line_h or size * 1.25
    total = len(lines) * lh
    start_y = y - total / 2.0 + size * 0.85
    out = ['<text x="%.2f" y="%.2f" font-family="Helvetica, Arial, sans-serif" font-size="%.1f" fill="%s" text-anchor="%s">'
           % (x, start_y, size, color, anchor)]
    for i, line in enumerate(lines):
        weight = "600" if (first_bold and i == 0) else "400"
        fill_attr = "" if (first_bold and i == 0) else ' fill="#343a40"'
        dy = "0" if i == 0 else "%.2f" % lh
        out.append('<tspan x="%.2f" dy="%s" font-weight="%s"%s>%s</tspan>'
                   % (x, dy, weight, fill_attr, escape(line)))
    out.append("</text>")
    return "".join(out)


def scene_to_svg(scene: Dict[str, Any]) -> str:
    xs: List[float] = [LEFT]
    ys: List[float] = [20.0]
    x2s: List[float] = [LEFT + 200.0]
    y2s: List[float] = [90.0]
    for b in scene["boxes"]:
        xs.append(b["x"]); ys.append(b["y"])
        x2s.append(b["x"] + b["w"]); y2s.append(b["y"] + b["h"])
    if scene["boundary"]:
        bd = scene["boundary"]
        xs.append(bd["x"]); ys.append(bd["y"])
        x2s.append(bd["x"] + bd["w"]); y2s.append(bd["y"] + bd["h"])
    for a in scene["arrows"]:
        xs.append(a["lx"]); x2s.append(a["lx"] + a["lw"])
        ys.append(a["ly"]); y2s.append(a["ly"] + a["lh"])
    xs.append(scene["footer"]["x"]); ys.append(scene["footer"]["y"])
    x2s.append(scene["footer"]["x"] + len(scene["footer"]["text"]) * 6.0)
    y2s.append(scene["footer"]["y"] + 18.0)
    pad = 40.0
    min_x, min_y = min(xs) - pad, min(ys) - pad
    max_x, max_y = max(x2s) + pad, max(y2s) + pad
    width, height = max_x - min_x, max_y - min_y

    out: List[str] = []
    out.append('<?xml version="1.0" encoding="UTF-8"?>')
    out.append('<svg xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" viewBox="%.2f %.2f %.2f %.2f">'
               % (width, height, min_x, min_y, width, height))
    out.append('<defs><marker id="arrowhead" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">'
               '<polygon points="0 0, 10 3.5, 0 7" fill="#495057"/></marker></defs>')
    out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#ffffff"/>' % (min_x, min_y, width, height))
    out.append('<desc>Generado por scripts/render_c4.py — no editar a mano</desc>')

    # title / subtitle
    out.append('<text x="%.2f" y="48" font-family="Helvetica, Arial, sans-serif" font-size="24" font-weight="700" fill="#212529">%s</text>'
               % (LEFT, escape(scene["title"])))
    out.append('<text x="%.2f" y="76" font-family="Helvetica, Arial, sans-serif" font-size="14" fill="#495057">%s</text>'
               % (LEFT, escape(scene["subtitle"])))

    # boundary
    bd = scene["boundary"]
    if bd:
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="14" fill="none" stroke="#868e96" stroke-width="1.5" stroke-dasharray="8 6"/>'
                   % (bd["x"], bd["y"], bd["w"], bd["h"]))
        out.append('<text x="%.2f" y="%.2f" font-family="Helvetica, Arial, sans-serif" font-size="13" fill="#495057">%s</text>'
                   % (bd["x"] + 16.0, bd["y"] + 24.0, escape(bd["label"])))

    # arrows
    for a in scene["arrows"]:
        out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#495057" stroke-width="1.5" marker-end="url(#arrowhead)"/>'
                   % (a["sx"], a["sy"], a["ex"], a["ey"]))
    for a in scene["arrows"]:
        cx = a["lx"] + a["lw"] / 2.0
        cy = a["ly"] + a["lh"] / 2.0
        # unwrap lines back together for multi-line tspan rendering
        out.append(_halo_text(cx, cy, a["lines"], ARROW_FONT, "#343a40", ARROW_LINE_H))

    # boxes
    for b in scene["boxes"]:
        fill, stroke, dashed = STYLE[b["kind"]]
        dash_attr = ' stroke-dasharray="7 5"' if dashed else ""
        sw = 2.2 if b["kind"] in ("system", "container") else 1.6
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="10" fill="%s" stroke="%s" stroke-width="%.1f"%s/>'
                   % (b["x"], b["y"], b["w"], b["h"], fill, stroke, sw, dash_attr))
        out.append(_svg_text(b["x"] + b["w"] / 2.0, b["y"] + b["h"] / 2.0, b["lines"],
                             FONT, "#212529", "middle", LINE_H, first_bold=True))

    # footer
    ft = scene["footer"]
    out.append('<text x="%.2f" y="%.2f" font-family="Helvetica, Arial, sans-serif" font-size="11" fill="#868e96">%s</text>'
               % (ft["x"], ft["y"] + 12.0, escape(ft["text"])))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def _halo_text(cx: float, cy: float, lines: List[str], size: float, color: str, line_h: float) -> str:
    total = len(lines) * line_h
    start_y = cy - total / 2.0 + size * 0.85
    out = ['<text x="%.2f" y="%.2f" font-family="Helvetica, Arial, sans-serif" font-size="%.1f" fill="%s" text-anchor="middle" stroke="#ffffff" stroke-width="4" paint-order="stroke">'
           % (cx, start_y, size, color)]
    for i, line in enumerate(lines):
        dy = "0" if i == 0 else "%.2f" % line_h
        out.append('<tspan x="%.2f" dy="%s">%s</tspan>' % (cx, dy, escape(line)))
    out.append("</text>")
    return "".join(out)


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
    scenes = build_scenes(model)
    containers_by_id = {c["id"]: c for c in model.get("containers", [])}
    for scene in scenes:
        if scene["level"] == "context":
            base = "%s-c4-context" % system
        elif scene["level"] == "container":
            base = "%s-c4-container" % system
        else:
            # find the container whose components are shown by matching the boundary label
            container = None
            for c in containers_by_id.values():
                if scene["boundary"] and scene["boundary"]["label"] == "Contenedor: %s [límite]" % c["name"]:
                    container = c
                    break
            assert container is not None
            base = "%s-c4-component-%s" % (system, container["id"])
        ex = json.dumps(scene_to_excalidraw(scene, system), ensure_ascii=False, indent=2) + "\n"
        svg = scene_to_svg(scene)
        outputs[base + ".excalidraw"] = ex
        outputs[base + ".svg"] = svg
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
    parser = argparse.ArgumentParser(description="Render C4 JSON models to .excalidraw + SVG.")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="repository root")
    parser.add_argument("--system", help="render only this system (directory under models/)")
    parser.add_argument("--check", action="store_true", help="fail if committed diagrams are stale or missing")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    systems = [args.system] if args.system else list_model_systems(root)
    if not systems:
        print("No models found under models/*/c4.json")
        return 0 if not args.check else 0

    all_errors: List[str] = []
    for system in systems:
        if args.check:
            errors, lines = check_system(root, system)
        else:
            errors, lines = render_system(root, system, write=True)
        for line in lines:
            print(line)
        for err in errors:
            print("ERROR: %s: %s" % (system, err), file=sys.stderr)
        all_errors.extend(errors)
    if args.check and all_errors:
        print("Diagrams are out of date. Run: python3 scripts/render_c4.py", file=sys.stderr)
        return 1
    return 1 if all_errors else 0


if __name__ == "__main__":
    sys.exit(main())
