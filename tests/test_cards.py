"""Exercise the public renderer, the legacy inputs and safety boundaries."""

import builtins
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
sys.path.insert(0, str(ROOT / "scripts"))
from cards.model import photo_path, read_pages, schema
from render import render_file


def have(library):
    return importlib.util.find_spec(library) is not None


def example(prefix):
    return next(EXAMPLES.glob(f"{prefix}-*.json"))


def page(*rows, **options):
    return {"title": "测试题", "rows": list(rows), **options}


class Cards(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name).resolve()
        self.out = self.temp / "result"
        self.source = self.temp / "input.json"

    def write(self, data):
        self.source.write_text(json.dumps(data, ensure_ascii=False), "utf-8-sig")
        return self.source

    def render(self, data, **kwargs):
        return render_file(self.write(data), self.out, **kwargs)

    def assert_card(self, target, dimensions):
        with Image.open(target) as im:
            self.assertEqual(im.format, "PNG")
            self.assertEqual(im.size, dimensions)
            self.assertEqual(im.width, 1080)
            self.assertLessEqual(im.height, 2480)
            bounds = ImageChops.difference(im.convert("RGB"), Image.new("RGB", im.size, "white")).getbbox()
            self.assertIsNotNone(bounds)
            l, t, r, b = bounds
            self.assertGreaterEqual(min(l, t, im.width - r, im.height - b), 32)
            self.assertLess(im.height - b, 95)

    @unittest.skipUnless(have("jsonschema"), "optional dev dependency jsonschema")
    def test_examples_match_published_schema(self):
        from jsonschema import Draft202012Validator

        Draft202012Validator.check_schema(schema())
        validator = Draft202012Validator(schema())
        for path in [*EXAMPLES.rglob("*.json"), ROOT / "assets" / "example.json"]:
            with self.subTest(example=path.name):
                validator.validate(json.loads(path.read_text("utf-8")))
                read_pages(path)

    def test_complete_examples_render(self):
        for item in sorted(EXAMPLES.glob("*.json")):
            with self.subTest(example=item.name):
                if item.name.startswith(("06-", "12-")) and not have("schemdraw"):
                    continue
                if item.name.startswith("07-") and not have("rdkit"):
                    continue
                outputs = render_file(item, self.out)
                self.assertEqual(len(outputs), 2 if item.name.startswith("10-") else 1)
                for path, dimensions in outputs:
                    self.assert_card(path, dimensions)

    def test_original_files_and_all_root_forms(self):
        original = ROOT / "assets" / "example.json"
        pages = read_pages(original)
        expected = render_file(original, self.out)
        self.assertEqual([x.name for x, _ in expected], ["solution-01.png", "solution-02.png"])
        self.assertEqual(expected, self.render(pages))
        self.assertEqual(expected[:1], self.render(pages[0]))
        for path, size in expected:
            self.assert_card(path, size)

    def test_math_cli_without_extensions(self):
        program = """
import sys
sys.modules.update({'schemdraw':None, 'rdkit':None})
from render import render_file
render_file(sys.argv[1],sys.argv[2])
assert not any(p in sys.modules for p in ('cards.plots','cards.chemistry','cards.circuits','matplotlib.pyplot'))
"""
        run = subprocess.run(
            [sys.executable, "-c", program, str(example("01")), str(self.out)],
            check=False,
            cwd=ROOT / "scripts",
            capture_output=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue((self.out / "solution-01.png").is_file())

    def test_missing_optional_dependencies_actionable(self):
        baseline = builtins.__import__

        def without_library(name, *args, **kwargs):
            if name.split(".")[0] in {"rdkit", "schemdraw"}:
                raise ModuleNotFoundError(name)
            return baseline(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=without_library):
            for num, lib in [("06", "schemdraw"), ("07", "rdkit")]:
                with self.assertRaisesRegex(ValueError, f'pip install "{lib}'):
                    render_file(example(num), self.out)
            render_file(example("08"), self.out)

    def test_cli_invalid_json_and_duplicate_keys(self):
        for content, message in [
            ("{bad", "第 1 行"),
            ('{"a":1,"a":2}', "重复字段"),
            ('{"a":NaN}', "不允许"),
            ('{"a":Infinity}', "不允许"),
        ]:
            self.source.write_text(content, "utf-8")
            run = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    str(ROOT / "scripts" / "render.py"),
                    str(self.source),
                    "--out-dir",
                    str(self.out),
                ],
                check=False,
                encoding="utf-8",
                capture_output=True,
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(message, run.stderr)
            self.assertNotIn("Traceback", run.stderr)
        self.assertFalse(self.out.exists())

    def test_bad_types_show_location(self):
        for row, message in [
            ({"step": True}, "rows\\[0\\].step"),
            ({"math": " "}, "内容为空"),
            ({"note": "a", "step": "b"}, "字段数"),
            ({"cmd": "echo"}, "未知字段"),
            ({"math": "\frac{1}{2}"}, "控制字符"),
            ({"plot": {"xlim": [1, 2], "ylim": [1, 2], "functions": [{"expr": 1}]}}, "expr"),
            ({"matrix": {"rows": [[False]]}}, "rows\\[0\\]\\[0\\]"),
        ]:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, message):
                read_pages(self.write(page(row)))

    def test_failed_batch_does_not_publish_partial_output(self):
        self.out.mkdir()
        old = self.out / "solution-01.png"
        old.write_bytes(b"previous")
        with self.assertRaisesRegex(ValueError, r"pages\[1\].rows\[0\].math.*MathText"):
            self.render([page({"math": "1+1"}), page({"math": r"\notARealCommand{y}"})])
        self.assertEqual([old], list(self.out.iterdir()))
        self.assertEqual(old.read_bytes(), b"previous")

    def test_width_and_font(self):
        for w in [720, 1800]:
            [(_target, size)] = self.render(page({"step": "中文字体与几何图形"}), width=w)
            self.assertEqual(size[0], w)
        with self.assertRaisesRegex(ValueError, "width"):
            self.render(page({"math": "x"}), width=400)
        with self.assertRaisesRegex(ValueError, "字体"):
            self.render(page({"math": "x"}), font=self.temp / "missing.ttf")

    def test_no_dummy_glyph(self):
        from matplotlib import get_data_path

        latin = Path(get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
        with self.assertRaisesRegex(ValueError, "字体缺少"):
            self.render(page({"note": "汉字"}), font=latin)
        with self.assertRaisesRegex(ValueError, "MathText"):
            self.render(page({"math": r"z+\unknown{q}"}))

    def test_missing_math_glyph_never_substituted(self):
        from cards.equations import formula

        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "Unknown symbol|glyph|dummy"):
                formula("x+\U0001fa81")

    def test_wrap_keeps_short_fractions_and_functions(self):
        from cards.graphics import Type

        t = Type()
        for token in ("1/3", "ln 0", "sin x"):
            s = "代入后可得结果为 " + token + "，请再核对。"
            width = round(t.font(34).getlength("代入后可得结果为 " + token)) + 6
            self.assertTrue(any(token in line for line in t.lines(s, 34, width)))

    def test_supported_notation_and_cache(self):
        from cards.equations import _mask, formula, normalize

        for source in [
            r"\dfrac{1}{\sqrt{1-x^2}}",
            r"\sqrt[3]{x^2}",
            r"\int_a^b f(t)\,dt",
            r"\lim\limits_{x\to0}\tfrac{\sin x}{x}",
            r"\left\lvert x\right\rvert",
            r"A=\begin{pmatrix}1&-2\\0&\frac13\end{pmatrix}",
            r"f(x)=\begin{cases}x^2&x\ge0\\-x&x<0\end{cases}",
            r"$\sum_{i=1}^n i$",
        ]:
            with self.subTest(formula=source):
                self.assertGreater(formula(source).height, 20)
        self.assertEqual(normalize(r"\frac12"), r"\frac{1}{2}")
        self.assertEqual(normalize(r"\leqslant"), r"\leqslant")
        hits = _mask.cache_info().hits
        formula(r"$\sum_{i=1}^n i$")
        self.assertGreater(_mask.cache_info().hits, hits)

    def test_wrap_or_refuse_long_equation(self):
        from cards.equations import formula

        long = "=".join([r"\frac{1}{2}+\sqrt{3}+\sin(x)"] * 8)
        result = formula(long)
        self.assertLessEqual(result.width, 972)
        self.assertGreater(result.height, 180)
        with self.assertRaisesRegex(ValueError, "过宽|过大"):
            formula("x+" * 100 + "1")

    def test_long_notes_and_table_paginate(self):
        grid = {
            "headers": ["序号", "观测值", "判定"],
            "rows": [[n, {"math": str(n), "approx": True}, "合格"] for n in range(55)],
        }
        results = self.render(
            page({"note": "请逐项核对这组数据。" * 96}, {"table": grid}, {"result": "x=1"})
        )
        self.assertGreaterEqual(len(results), 3)
        for target, size in results:
            self.assert_card(target, size)

    def test_bad_table_and_matrix_dimensions(self):
        for row in [{"matrix": {"rows": [[1, 2], [1]]}}, {"table": {"headers": ["1", "2"], "rows": [[1]]}}]:
            with self.assertRaisesRegex(ValueError, "列数"):
                self.render(page(row))

    def test_restricted_photo_paths(self):
        root = self.temp / "inputs"
        root.mkdir()
        picture = self.temp / "photo.jpg"
        shutil.copyfile(EXAMPLES / "exercise.jpg", picture)
        for path in [
            "../photo.jpg",
            str(picture),
            "https://host/image.png",
            "file:///tmp/a.jpg",
            r"\\server\share\a.jpg",
            "//server/share/photo.jpg",
            r"\\?\C:\a.jpg",
            r"\\.\NUL.jpg",
            "a:b.png",
            "source.png:stream.jpg",
            "NUL.jpg",
            "attack.svg",
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                photo_path(path, root)
        self.assertEqual(photo_path(str(picture), root, [self.temp]), picture)
        shutil.copyfile(picture, root / "photo.jpg")
        self.assertEqual(photo_path(str(root / "photo.jpg"), root), root / "photo.jpg")

    def test_photo_bounds(self):
        shutil.copyfile(EXAMPLES / "exercise.jpg", self.temp / "exercise.jpg")
        for options in [
            {"crop": [0, 0, 9999, 20]},
            {"crop": [30, 30, 230, 230], "marks": [{"box": [0, 0, 10, 10]}]},
        ]:
            with self.assertRaisesRegex(ValueError, "photo"):
                self.render(page({"note": "标注"}, photo={"path": "exercise.jpg", **options}))

    def test_border_mark_and_authorized_absolute_photo(self):
        photo = {
            "path": str(EXAMPLES / "exercise.jpg"),
            "crop": [120, 30, 620, 300],
            "marks": [{"box": [120, 30, 620, 300], "label": "等式"}],
        }
        result = self.render(page({"note": "原题"}, photo=photo), photo_roots=[EXAMPLES])
        self.assert_card(*result[0])

    def test_symlink_escape(self):
        link = self.temp / "link.jpg"
        try:
            link.symlink_to(EXAMPLES / "exercise.jpg")
        except OSError as exc:
            self.skipTest(f"无法创建符号链接 {exc}")
        with self.assertRaisesRegex(ValueError, "链接"):
            photo_path(link.name, self.temp)

    @unittest.skipUnless(os.name == "nt", "Windows junction")
    def test_windows_junction_escape(self):
        junction = self.temp / "linked"
        target = self.temp / "outside"
        target.mkdir()
        shutil.copyfile(EXAMPLES / "exercise.jpg", target / "photo.jpg")
        subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(target)],
            capture_output=True,
            check=True,
        )
        with self.assertRaisesRegex(ValueError, "联接"):
            photo_path("linked/photo.jpg", self.temp)

    def test_hostile_expression_never_runs(self):
        from cards.plots import sample

        for expr in [
            "__import__('os').system('echo hacked')",
            "open('report','w')",
            "x.__class__",
            "x[0]",
            "(lambda:1)()",
            "[x for x in x]",
            "np.sin(x)",
            "exec(x)",
            "sin(x,x)",
            "1e999",
            "2//3",
            "True",
            "sin",
            "x+" * 60 + "1",
            "x; curl bad",
            "x if x else 1",
        ]:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                sample(expr, [-1, 0, 1])
        self.assertEqual(sample("sin(pi/2)+2^3^2", [1])[0], 513)
        self.assertAlmostEqual(sample("exp(ln(x))", [4])[0], 4)

    def test_discontinuities_are_segmented(self):
        import numpy as np
        from cards.plots import sample

        grid = np.linspace(-3, 3, 900)
        for src, cut in [
            ("1/(x-0.127)", 0.127),
            ("tan(x)", math.pi / 2),
            ("(x-1)/(x-1)", 1),
            ("x^(-1)", 0),
        ]:
            self.assertTrue(math.isnan(sample(src, grid)[np.searchsorted(grid, cut)]), src)
        self.assertTrue(math.isnan(sample("x", grid, [0.123])[np.searchsorted(grid, 0.123)]))
        self.assertTrue(np.isnan(sample("sqrt(x)", grid)[grid < 0]).all())
        self.assertTrue(np.isfinite(sample("x^3", grid)).all())

    def test_bad_plot_semantics(self):
        plot = {"xlim": [-1, 1], "ylim": [-1, 1], "functions": [{"expr": "x"}]}
        for changes, issue in [
            ({"xlim": [0, 0]}, "xlim"),
            ({"shade": [{"domain": [0, 1], "upper": 2}]}, "shade"),
            ({"points": [{"at": [5, 0]}]}, "坐标范围"),
        ]:
            with self.assertRaisesRegex(ValueError, issue):
                self.render(page({"plot": {**plot, **changes}}))

    def test_topology_must_be_explicit(self):
        from cards.circuits import topology

        for b in [
            {"kind": "switch"},
            {"kind": "voltage"},
            {"kind": "wire", "to": "?"},
            {"kind": "wire", "closed": False},
        ]:
            cfg = {"nodes": {"a": [0, 0], "b": [3, 0]}, "branches": [{"from": "a", "to": "b", **b}]}
            with self.assertRaises(ValueError):
                topology(cfg)

    @unittest.skipUnless(have("rdkit"), "optional RDKit")
    def test_molecules_are_validated(self):
        from rdkit.Chem import MolFromSmiles, rdMolDescriptors

        data = read_pages(example("07"))[0]["rows"][0]["molecule"]
        actual = [rdMolDescriptors.CalcMolFormula(MolFromSmiles(item["smiles"])) for item in data]
        self.assertEqual(actual, ["C2H6O", "C6H6"])
        for smiles in ["C1CC", "unknown", "*", "CC arbitrary"]:
            with self.assertRaisesRegex(ValueError, "SMILES"):
                self.render(page({"molecule": {"smiles": smiles}}))

    def test_chemical_subscripts_charges_and_coefficients(self):
        from cards.chemistry import species

        self.assertEqual(
            species({"formula": "SO4", "charge": -2, "coefficient": 3}), r"3\,\mathrm{SO_{4}}^{2-}"
        )
        self.assertEqual(species({"formula": "Ca(OH)2"}), r"\mathrm{Ca(OH)_{2}}")
        with self.assertRaises(ValueError):
            species({"formula": "Ca(OH2"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
