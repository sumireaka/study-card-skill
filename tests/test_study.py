import shutil
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from cards.model import read_pages
from cards.notebook import add, make_item, mark, select


class Review(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.book = self.folder / "local"
        source = ROOT / "examples/study/calculus.json"
        self.records = [make_item(q, source) for q in read_pages(source)]

    def test_pair_dedup_and_portable_progress(self):
        first = self.records[0]
        front, back = first.sides()
        self.assertTrue("first" not in front and "result" not in str(front))
        self.assertNotIn(first.page["title"], str(front))
        self.assertIn(first.page["review"]["reason"], str(back))
        for item in self.records:
            key, added = add(self.book, item)
            self.assertTrue(added)
            for face in ("front", "back"):
                self.assertTrue((self.book / key / face / "solution-01.png").exists())
        mark(select(self.book, ids=[key])[0], 3)
        self.records[-1].page["title"] = "修改讲解标题"
        self.assertEqual(add(self.book, self.records[-1]), (key, False))
        migrated = self.folder / "moved"
        shutil.copytree(self.book, migrated)
        one = select(migrated, ids=[key])[0]
        self.assertEqual((one.meta["reviews"], one.meta["mastery"]), (1, 3))
        selected = select(
            migrated,
            subject="数学",
            chapter="定积分",
            unmastered=True,
            tags=["积分"],
            when=first.meta["date"],
        )
        self.assertEqual([i.folder.name for i in selected], [first.identity()])
        self.assertFalse(select(migrated, kind="混合"))

    def test_photo_prompt(self):
        source = ROOT / "examples/11-photo.json"
        item = make_item(read_pages(source)[0], source)
        key, _ = add(self.book, item)
        read = select(self.book, ids=[key])[0]
        self.assertEqual(read.identity(), key)
        self.assertTrue((read.folder / "source.jpg").exists())
        self.assertNotIn("marks", read.sides()[0]["photo"])

    @unittest.skipUnless(find_spec("pypdfium2"), "requires PDF extras")
    def test_print_modes(self):
        from cards.booklet import export
        from pypdf import PdfReader

        for item in self.records:
            add(self.book, item)
        picked = select(self.book, ids=[item.identity() for item in self.records])
        for order in ("test", "paired"):
            path = self.folder / (order + ".pdf")
            layout = export(picked, path, order, True, "定积分")
            kinds = [t[0] for t in layout]
            self.assertEqual(kinds[:3], ["cover", "contents", "front"])
            self.assertEqual(kinds[3], "back" if order == "paired" else "front")
            reader = PdfReader(path)
            self.assertEqual(len(layout), len(reader.pages))
            for index, (kind, _, _) in enumerate(layout):
                page = reader.pages[index]
                if kind == "front":
                    self.assertNotIn("易错点", page.extract_text())
                    self.assertIn("自测题", page.extract_text())
                    self.assertIn(b" c", page.get_contents().get_data())
                if kind == "back":
                    self.assertIn("解析", page.extract_text())


if __name__ == "__main__":
    unittest.main()
