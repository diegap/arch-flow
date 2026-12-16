#!/usr/bin/env python3
"""Tests for arch.py / render_c4.py (stdlib unittest, Python 3.9+).

Run: python3 -m unittest discover -s scripts -p 'test_*.py' -v
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

import arch  # noqa: E402
import render_c4  # noqa: E402


def run_cli(*args: str):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = arch.main(list(args))
    return code, out.getvalue(), err.getvalue()


def copy_repo(tmp: str) -> Path:
    dest = Path(tmp) / "repo"
    shutil.copytree(str(ROOT), str(dest), ignore=shutil.ignore_patterns(
        ".git", "intake", "__pycache__", "*.pyc", ".DS_Store"))
    return dest


BRIEF = """---
id: "0001"
title: "Prueba de flujo"
date: 2026-12-14
---

# Brief — Prueba de flujo

## Enunciado y contexto
Un problema de prueba.

## Requisitos
| ID | Texto literal | Tipo | Notas |
|---|---|---|---|
| R1 | El sistema debe resistir 100 rps | no funcional | |

## Criterios de evaluación y éxito
Costo y simplicidad.

## Restricciones y no-objetivos
Sin reescritura completa.

## Atributos de calidad (escenarios)
Latencia p95 < 300 ms.

## Lectura del diagrama
No aplica.

## Análisis de intake — hechos, ambigüedades y omisiones

| ID | Tema | Tipo | Fuente | Valor propuesto / rango | Justificación costo-beneficio | Impacto | Opciones afectadas | Disparador | Destino (A# / pregunta) |
|---|---|---|---|---|---|---|---|---|---|
| hecho-100rps | Carga | hecho | enunciado p.1 | 100 rps | requisito explícito | alto | todas | cambio de requisito | E1 |
| omision-presupuesto | Presupuesto | omisión | enunciado | [0, sin tope, fijo] | evitar sobredimensionar sin dato | medio | B/C | si se fija tope | pregunta 1 |

## Cifras derivadas

| Variable | Cálculo | Valor | Supuesto / Fuente |
|---|---|---|---|
| peticiones/mes | 100 rps × 2,6M s | 260M | E1 |

## Top 5 preguntas que más cambian la decisión

1. ¿Cuál es el presupuesto disponible?

## Resumen de lo no resuelto

Presupuesto y pico de tráfico sin confirmar.

## Preguntas abiertas / ambigüedades
1. ¿Presupuesto?
"""

EVIDENCE = """# Evidencia y supuestos

## Evidencia

| ID | Afirmación | Fuente | Fecha |
|---|---|---|---|
| E1 | El enunciado exige 100 rps | enunciado p.1 | 2026-12-14 |

## Supuestos

| ID | Supuesto | Dueño | Estado | Validación |
|---|---|---|---|---|
| A1 | El tráfico inicial será bajo | Ana | abierto | Medición en 3 meses |
"""

OPTION_TMPL = """---
option: {opt}
title: "{title}"
is_status_quo: {sq}
---

# Opción {opt} — {title}

Contenido de prueba.
"""

TRADEOFF = {
    "scale": "1-5 (5 = mejor)",
    "criteria": [
        {"id": "C1", "name": "Costo", "description": "Costo total", "weight": 0.6},
        {"id": "C2", "name": "Riesgo", "description": "Riesgo de entrega", "weight": 0.4},
    ],
    "options": [
        {"id": "A", "name": "Status quo", "file": "02-options/a-status-quo.md", "is_status_quo": True},
        {"id": "B", "name": "Comprar", "file": "02-options/b-comprar.md", "is_status_quo": False},
        {"id": "C", "name": "Construir", "file": "02-options/c-construir.md", "is_status_quo": False},
    ],
    "scores": {
        "A": {"C1": {"score": 4, "rationale": "Sin inversión", "evidence": ["E1"]},
              "C2": {"score": 4, "rationale": "Conocido", "evidence": ["E1"]}},
        "B": {"C1": {"score": 3, "rationale": "Licencia", "evidence": ["E1"]},
              "C2": {"score": 3, "rationale": "Integración", "evidence": ["A1"]}},
        "C": {"C1": {"score": 2, "rationale": "Equipo nuevo", "evidence": ["A1"]},
              "C2": {"score": 2, "rationale": "Plazo", "evidence": ["A1"]}},
    },
    "sensitivity": [
        {"change": "Costo +20%", "result": "A sigue liderando"},
    ],
}

ROUND1 = ("# Ronda de challenge 1\n\n"
          "## Supuestos atacados\n"
          "El supuesto A1 es crítico: si el tráfico inicial es alto, la opción A no escala y el costo de C se vuelve competitivo. "
          "Señal temprana: latencia p95 sostenida por encima de 300 ms durante dos semanas.\n\n"
          "## Premortem\n"
          "Escenario: el equipo subestima la operación y el costo recurrente crece. "
          "Este texto es suficientemente largo para superar el mínimo de doscientos caracteres exigido por el validador.\n")


def make_adr(dossier: Path) -> None:
    text = (ROOT / "templates" / "adr.md").read_text(encoding="utf-8")
    text = text.replace("{{ID}}", "0001").replace("{{TITLE}}", "Prueba de flujo").replace("{{DATE}}", "2026-12-14")
    text = text.replace("deciders: []", "deciders: [Ana]")
    text = text.replace("TODO", "Contenido de prueba.")
    (dossier / "05-adr.md").write_text(text, encoding="utf-8")


class RenderTests(unittest.TestCase):
    def test_committed_example_is_up_to_date(self):
        errors, lines = render_c4.check_system(ROOT, "notificaciones")
        self.assertEqual(errors, [], lines)

    def test_expected_outputs_are_deterministic(self):
        e1, out1 = render_c4.expected_outputs_for_model(ROOT, "notificaciones")
        e2, out2 = render_c4.expected_outputs_for_model(ROOT, "notificaciones")
        self.assertEqual(e1, [])
        self.assertEqual(e2, [])
        self.assertEqual(out1, out2)
        self.assertIn("notificaciones-c4-context.mmd", out1)
        self.assertIn("notificaciones-c4-context.md", out1)
        self.assertIn("notificaciones-c4-container.mmd", out1)
        self.assertIn("notificaciones-c4-component-api.mmd", out1)
        self.assertFalse(any(name.endswith((".excalidraw", ".svg")) for name in out1))

    def test_mermaid_outputs(self):
        _errors, outputs = render_c4.expected_outputs_for_model(ROOT, "notificaciones")
        for name, content in outputs.items():
            if name.endswith(".mmd"):
                self.assertTrue(content.startswith("flowchart "), name)
                self.assertIn("classDef ", content)
                self.assertIn("-->|", content)
            elif name.endswith(".md"):
                self.assertIn("```mermaid\n", content)
                self.assertIn("```\n", content)
                self.assertIn("no editar a mano", content)
            else:
                self.fail("unexpected diagram output: %s" % name)

    def test_model_validation_rejects_unknown_relationship(self):
        data = json.loads((ROOT / "models" / "notificaciones" / "c4.json").read_text(encoding="utf-8"))
        data["relationships"].append({"from": "usuario", "to": "fantasma", "label": "x"})
        errors = render_c4.validate_model(data)
        self.assertTrue(any("fantasma" in e for e in errors))


class FlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = copy_repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def read_state(self, ref="0001"):
        code, out, err = run_cli("--root", str(self.root), "next", ref, "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_scaffold_validates_green(self):
        errors, warnings = arch.validate_repo(ROOT)
        self.assertEqual(errors, [], warnings)

    def test_new_dossier_is_created_in_intake_with_todos(self):
        code, out, err = run_cli("--root", str(self.root), "new", "prueba-flujo", "--title", "Prueba de flujo")
        self.assertEqual(code, 0, err)
        d = self.root / "decisions" / "0001-prueba-flujo"
        self.assertTrue((d / "00-brief.md").exists())
        self.assertTrue((d / "trail.jsonl").exists())
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("intake", "in_progress"))
        self.assertTrue(any("TODO" in i for i in st["issues"]))

    def test_brief_without_intake_analysis_blocks_gate(self):
        root = self.root
        run_cli("--root", str(root), "new", "prueba-flujo", "--title", "Prueba de flujo")
        d = root / "decisions" / "0001-prueba-flujo"
        brief_no_triage = BRIEF
        start = brief_no_triage.index("## Análisis de intake")
        end = brief_no_triage.index("## Preguntas abiertas")
        brief_no_triage = brief_no_triage[:start] + brief_no_triage[end:]
        (d / "00-brief.md").write_text(brief_no_triage, encoding="utf-8")
        (d / "01-evidence.md").write_text(EVIDENCE, encoding="utf-8")
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("intake", "in_progress"))
        self.assertTrue(any("missing required intake section" in i for i in st["issues"]), st["issues"])
        code, _out, _err = run_cli("--root", str(root), "gate", "0001", "brief_confirmed", "--by", "Ana")
        self.assertEqual(code, 1)

    def test_gate_refused_before_prerequisites(self):
        run_cli("--root", str(self.root), "new", "prueba-flujo", "--title", "Prueba de flujo")
        code, out, _ = run_cli("--root", str(self.root), "gate", "0001", "frame_confirmed", "--by", "Ana")
        self.assertEqual(code, 1)
        self.assertIn("REFUSED", out)
        # brief_confirmed also refused while TODO placeholders remain
        code, out, _ = run_cli("--root", str(self.root), "gate", "0001", "brief_confirmed", "--by", "Ana")
        self.assertEqual(code, 1)

    def test_full_flow(self):
        root = self.root
        code, _out, err = run_cli("--root", str(root), "new", "prueba-flujo", "--title", "Prueba de flujo")
        self.assertEqual(code, 0, err)
        d = root / "decisions" / "0001-prueba-flujo"

        # ---- intake
        (d / "00-brief.md").write_text(BRIEF, encoding="utf-8")
        (d / "01-evidence.md").write_text(EVIDENCE, encoding="utf-8")
        run_cli("--root", str(root), "log", "0001", "--phase", "intake", "--actor", "ai",
                "--summary", "Brief completado", "--artifacts", "00-brief.md,01-evidence.md")
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"], st["gate"]), ("intake", "waiting_human", "brief_confirmed"))
        code, _out, _err = run_cli("--root", str(root), "gate", "0001", "brief_confirmed", "--by", "Ana")
        self.assertEqual(code, 0)

        # ---- frame
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("frame", "in_progress"))
        frame_stage = {"scale": TRADEOFF["scale"], "criteria": TRADEOFF["criteria"],
                       "options": [], "scores": {}, "sensitivity": []}
        (d / "03-tradeoff.json").write_text(json.dumps(frame_stage, ensure_ascii=False, indent=2), encoding="utf-8")
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"], st["gate"]), ("frame", "waiting_human", "frame_confirmed"))
        code, _out, _err = run_cli("--root", str(root), "gate", "0001", "frame_confirmed", "--by", "Ana")
        self.assertEqual(code, 0)

        # ---- diverge
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("diverge", "in_progress"))
        for name, letter, title, sq in [
            ("a-status-quo.md", "A", "Status quo", "true"),
            ("b-comprar.md", "B", "Comprar", "false"),
            ("c-construir.md", "C", "Construir", "false"),
        ]:
            (d / "02-options" / name).write_text(OPTION_TMPL.format(opt=letter, title=title, sq=sq), encoding="utf-8")
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("challenge", "in_progress"))
        # matrix not filled yet -> still incomplete
        self.assertTrue(any("03-tradeoff.json" in i for i in st["issues"]))

        # ---- challenge: matrix is complete but round-1 is missing
        (d / "03-tradeoff.json").write_text(json.dumps(TRADEOFF, ensure_ascii=False, indent=2), encoding="utf-8")
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("challenge", "in_progress"))
        self.assertTrue(any("round-1.md" in i for i in st["issues"]))
        (d / "04-challenge" / "round-1.md").write_text(ROUND1, encoding="utf-8")
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"], st["gate"]), ("challenge", "waiting_human", "challenge_reviewed"))
        code, _out, _err = run_cli("--root", str(root), "gate", "0001", "challenge_reviewed", "--by", "Ana")
        self.assertEqual(code, 0)

        # ---- decide
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("decide", "in_progress"))
        make_adr(d)
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"], st["gate"]), ("decide", "waiting_human", "decision_accepted"))
        # ADR cannot be accepted by hand
        adr_path = d / "05-adr.md"
        original = adr_path.read_text(encoding="utf-8")
        adr_path.write_text(original.replace("status: proposed", "status: accepted"), encoding="utf-8")
        errors, _warnings = arch.validate_repo(root, "0001")
        self.assertTrue(any("decision_accepted" in e for e in errors))
        adr_path.write_text(original, encoding="utf-8")
        code, _out, _err = run_cli("--root", str(root), "gate", "0001", "decision_accepted", "--by", "Ana",
                                   "--note", "Aceptado por el comité")
        self.assertEqual(code, 0)
        fm, _body, _text = arch.read_frontmatter_file(adr_path)
        self.assertEqual(fm["status"], "accepted")

        # ---- express
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"], st["gate"]), ("express", "waiting_human", "artifacts_done"))
        code, _out, _err = run_cli("--root", str(root), "gate", "0001", "artifacts_done", "--by", "Ana",
                                   "--note", "Sin RFC ni diagramas: no aplica")
        self.assertEqual(code, 0)

        # ---- done
        st = self.read_state()
        self.assertEqual((st["phase"], st["status"]), ("done", "done"))
        errors, warnings = arch.validate_repo(root)
        self.assertEqual(errors, [])
        # all gates recorded as human gates
        trail = [json.loads(line) for line in (d / "trail.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        gates = [e["gate"] for e in trail if e.get("type") == "gate"]
        self.assertEqual(gates, ["brief_confirmed", "frame_confirmed", "challenge_reviewed",
                                 "decision_accepted", "artifacts_done"])
        # trace works and writes TRACE.md
        code, out, err = run_cli("--root", str(root), "trace", "0001", "--write")
        self.assertEqual(code, 0, err)
        trace_md = (d / "TRACE.md").read_text(encoding="utf-8")
        self.assertIn("Línea de tiempo", trace_md)
        self.assertIn("Puntajes ponderados", trace_md)
        self.assertIn("Aceptado por el comité", trace_md)
        # double gate refused
        code, _out, _err = run_cli("--root", str(root), "gate", "0001", "artifacts_done", "--by", "Ana")
        self.assertEqual(code, 1)

    def test_validation_catches_unknown_evidence_and_bad_weights(self):
        root = self.root
        run_cli("--root", str(root), "new", "prueba-flujo", "--title", "Prueba de flujo")
        d = root / "decisions" / "0001-prueba-flujo"
        (d / "00-brief.md").write_text(BRIEF, encoding="utf-8")
        (d / "01-evidence.md").write_text(EVIDENCE, encoding="utf-8")
        bad = json.loads(json.dumps(TRADEOFF))
        bad["criteria"][0]["weight"] = 0.7
        bad["scores"]["A"]["C1"]["evidence"] = ["E99"]
        (d / "03-tradeoff.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        errors, _warnings = arch.validate_repo(root, "0001")
        self.assertTrue(any("sum to 1.0" in e for e in errors), errors)
        self.assertTrue(any("E99" in e for e in errors), errors)

    def test_stale_diagram_is_detected(self):
        model_path = self.root / "models" / "notificaciones" / "c4.json"
        data = json.loads(model_path.read_text(encoding="utf-8"))
        data["system"]["name"] = "Plataforma de Notificaciones v2"
        model_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        errors, _warnings = arch.validate_repo(self.root)
        self.assertTrue(any("stale" in e or "missing" in e for e in errors), errors)
        with contextlib.redirect_stdout(io.StringIO()):
            code = render_c4.main(["--root", str(self.root), "--system", "notificaciones"])
        self.assertEqual(code, 0)
        errors, _warnings = arch.validate_repo(self.root)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
