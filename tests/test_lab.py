import math
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from cards.logic import traces, validate
from cards.model import read_pages
from cards.notebook import make_item
from cards.response import constants
from render import render_file

LAB = ROOT / "examples/lab"


def component(name, key):
    return next(row[key] for row in read_pages(LAB / (name + ".json"))[0]["rows"] if key in row)


class Electronics(unittest.TestCase):
    def test_half_adder(self):
        cfg = component("half-adder", "logic")
        for (a, b), (s, c) in validate(cfg).items():
            self.assertEqual(a + b, 2 * c + s)
        cfg["gates"][0]["op"] = "or"
        with self.assertRaisesRegex(ValueError, "预期"):
            validate(cfg)

    def test_decoder_mux_and_feedback(self):
        for card in read_pages(LAB / "selector.json"):
            data = card["rows"][1]["logic"]
            for row, (y,) in validate(data).items():
                self.assertEqual(y, row[1 + row[0]] if len(row) == 3 else int(row == (1, 0)))
        data["gates"][0]["in"] = ["Y2"]
        with self.assertRaisesRegex(ValueError, "反馈"):
            validate(data)

    def test_edges(self):
        for name, expected in [("dff", [2, 6]), ("counter", [2, 4, 6, 8])]:
            cfg = component(name, "logic")
            validate(cfg)
            outputs, edges = traces(cfg)
            self.assertEqual(edges, expected)
            if name == "counter":
                self.assertEqual([2 * outputs["Q1"][i] + outputs["Q0"][i] for i in edges], [1, 2, 3, 0])
        for kind, data in [("tff", ["D"]), ("jkff", ["J", "K"])]:
            cfg = component("dff", "logic")
            cfg["inputs"] = ["CLK", *data]
            cfg["state"].update(kind=kind, data=data)
            cfg["timing"]["signals"] = {"CLK": "0011001100", **{k: "1" * 10 for k in data}}
            validate(cfg)
            self.assertEqual(traces(cfg)[0]["Q"], (0, 0, 1, 1, 1, 1, 0, 0, 0, 0))

    def test_bad_timing(self):
        for update, reason in [
            ({"end": 8}, "递增"),
            ({"signals": {"D": "01"}}, "每个输入"),
            ({"signals": {"CLK": "0011001100", "D": "0011001100"}}, "不确定"),
            ({"expected": {"Q": "0011"}}, "预期"),
        ]:
            c = component("dff", "logic")
            c["timing"].update(update)
            with self.assertRaisesRegex(ValueError, reason):
                traces(c)

    def test_lowpass(self):
        for cfg in [component("rc", "response"), dict(model="RL", L=0.1, R=100)]:
            tau, fc = constants(cfg)
            self.assertAlmostEqual(tau, 0.001)
            self.assertAlmostEqual(fc, 159.154943, 5)
            self.assertAlmostEqual(1 - math.exp(-0.001 / tau), 0.63212056)
        with self.assertRaises(ValueError):
            constants(dict(model="RC", R=10, L=1))

    def test_front(self):
        p = LAB / "dff.json"
        front, _ = make_item(read_pages(p)[0], p).sides()
        self.assertEqual(front["rows"][0]["logic"]["views"], ["inputs"])

    @unittest.skipUnless(find_spec("schemdraw"), "needs Schemdraw")
    def test_active_pins(self):
        from cards.circuits import circuit
        from cards.graphics import Type

        c = component("opamp", "circuit")
        p = c["devices"][0]["pins"]
        p["minus"], p["plus"] = p["plus"], p["minus"]
        c["expect"][0]["between"] = ["P", "O"]
        with self.assertRaises(ValueError):
            circuit(c, Type())

    def test_gallery(self):
        with tempfile.TemporaryDirectory() as folder:
            for source in LAB.glob("*.json"):
                if any(
                    "circuit" in row for card in read_pages(source) for row in card["rows"]
                ) and not find_spec("schemdraw"):
                    continue
                self.assertTrue(render_file(source, folder, report=True))


if __name__ == "__main__":
    unittest.main()
