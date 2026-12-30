import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from cards.circuits import topology
from cards.graphics import Type, blank, paste
from cards.plots import plot
from cards.quality import Ink, LayoutError, audit, mark, require_ink
from render import render_pages


class Quality(unittest.TestCase):
    def test_bounds(self):
        with self.assertRaisesRegex(LayoutError, "空白"):
            mark(blank(40, 40), "photo")
        with self.assertRaisesRegex(LayoutError, "缺少公式"):
            require_ink("result", "x", Type().line("结论"))
        with self.assertRaisesRegex(LayoutError, "越界"):
            paste(blank(32, 32), Type().line("算式"), 0, 0)
        im = blank(200, 100)
        for x in [10, 30]:
            paste(im, Type().line("正文"), x, 10)
        with self.assertRaisesRegex(LayoutError, "重叠"):
            audit(im, [Ink("note", (5, 5, 190, 95))])

    def test_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            problem = {"title": "长公式", "rows": [{"math": "S=" + "+".join(map(str, range(65)))}]}
            render_pages([problem], ROOT / "example.json", temp, report=True)
            report = json.loads((Path(temp) / "quality.json").read_text("utf8"))
            self.assertEqual(report["pages"][0]["attempt"], 2)
            self.assertGreater(sum(x[0] == "formula" for x in report["pages"][0]["bounds"]), 1)
            self.assertEqual(report["math"], "requires_agent_verification")
            problem["rows"] = [{"math": "x" * 180}]
            with self.assertRaisesRegex(ValueError, "重试后"):
                render_pages([problem], ROOT / "example.json", temp)

    def test_plot_rejects_wrong_domain_shade_or_anchor(self):
        base = {"xlim": [-2, 2], "ylim": [-3, 3], "functions": [{"expr": "1/x", "breaks": [0]}]}
        for mods, why in [
            ({"shade": [{"domain": [-1, 1], "upper": 0}]}, "阴影"),
            ({"points": [{"at": [1, 2], "curves": [0]}]}, "交点"),
            ({"tangents": [{"at": [1, 1], "slope": 2}]}, "切点"),
            ({"functions": [{"expr": "x", "breaks": [4]}]}, "断点"),
        ]:
            with self.assertRaisesRegex(ValueError, why):
                plot({**base, **mods}, Type())

    def test_wire_equivalence(self):
        circuit = {
            "nodes": {"a": [0, 0], "b": [3, 0], "c": [3, 3], "d": [0, 3]},
            "branches": [
                {"from": "a", "to": "b", "kind": "resistor", "id": "R", "value": 2, "unit": "kΩ"},
                {"from": "b", "to": "c", "kind": "wire"},
                {"from": "c", "to": "d", "kind": "capacitor"},
            ],
            "expect": [{"part": "R", "between": ["a", "c"]}],
        }
        topology(circuit)
        circuit["expect"][0]["between"] = ["a", "d"]
        with self.assertRaisesRegex(ValueError, "拓扑"):
            topology(circuit)
        circuit["branches"][0]["unit"] = "mA"
        with self.assertRaisesRegex(ValueError, "单位"):
            topology(circuit)
        with self.assertRaisesRegex(ValueError, "不连通"):
            topology(
                {
                    "nodes": circuit["nodes"],
                    "branches": [circuit["branches"][2], {"from": "a", "to": "b", "kind": "wire"}],
                }
            )


if __name__ == "__main__":
    unittest.main()
