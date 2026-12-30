"""Portable, one-directory-per-question notebook. The prompt determines identity."""

import hashlib
import json
import os
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .model import photo_path, read_pages


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(f.name, path)


@dataclass
class Item:
    source: Path
    page: dict
    meta: dict

    @property
    def folder(self):
        return self.source.resolve().parent

    def sides(self):
        page = self.page
        review = page.get("review", {})
        heading = self.meta["subject"] + "  /  " + self.meta["chapter"]
        front = {"topic": heading[:24], "title": "自测题", "rows": list(review.get("figures", []))}
        for key in ("given", "question"):
            if key in page:
                front[key] = page[key]
        if "photo" in page and review.get("include_photo", not ("question" in page or "given" in page)):
            front["photo"] = {k: v for k, v in page["photo"].items() if k != "marks"}
        if not front["rows"] and not any(k in front for k in ("given", "question", "photo")):
            raise ValueError("缺少独立题面，请提供 question、given 或 review.figures")
        knowledge = review.get("knowledge", self.meta["type"])
        front["rows"].append({"note": "知识点　" + knowledge})
        back = {
            "topic": "解析  /  " + self.meta["subject"][:18],
            "title": page["title"],
            "rows": list(page["rows"]),
        }
        if "first" in page:
            back["first"] = page["first"]
        if "reason" in review:
            back["rows"].append({"pitfall": "错因　" + review["reason"]})
        back["rows"].append(
            {"note": "复习提示　" + review.get("hint", "遮住解答，口述第一步的依据，再独立验算。")}
        )
        return front, back

    def identity(self):
        prompt, _ = self.sides()
        body = {k: prompt[k] for k in ("question", "given") if k in prompt}
        body["figures"] = prompt["rows"][:-1]
        if "photo" in prompt:
            path = photo_path(prompt["photo"]["path"], self.folder)
            body["photo"] = hashlib.sha256(path.read_bytes()).hexdigest()
            body["crop"] = prompt["photo"].get("crop")
        for k in ("question", "given"):
            if k in body:
                body[k] = re.sub(r"\s+", " ", body[k].strip())
        data = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(unicodedata.normalize("NFC", data).encode("utf8")).hexdigest()[:20]


def make_item(page, source, *, subject=None, chapter=None, kind=None, tags=(), when=None):
    r = page.get("review", {})
    topic = page.get("topic", "综合")
    day = date.fromisoformat(when or r.get("date", date.today().isoformat()))
    meta = {
        "subject": subject or r.get("subject", "综合"),
        "chapter": chapter or r.get("chapter", topic),
        "type": kind or r.get("type", topic.split("/")[-1].strip()),
        "tags": sorted(set([*r.get("tags", []), *tags])),
        "date": day.isoformat(),
        "mastery": 0,
        "reviews": 0,
        "last_review": None,
    }
    return Item(source, page, meta)


def add(book, item, font=None):
    from render import render_pages

    page = item.page
    if (
        "first" not in page
        or not any("result" in row for row in page["rows"])
        or not any("step" in row for row in page["rows"])
    ):
        raise ValueError("录入错题应含 first、step 和 result，请 Agent 先补全解法")
    if "reason" not in page.get("review", {}) and not any("pitfall" in row for row in page["rows"]):
        raise ValueError("请先写 pitfall 或 review.reason，说明易错原因")
    key = item.identity()
    path = book / key
    if path.exists():
        if not (path / "meta.json").is_file():
            raise ValueError(f"{key} 目录不完整，请检查备份")
        return key, False
    book.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=book, prefix=".add-") as work:
        tmp = Path(work).resolve() / key
        tmp.mkdir()
        data = dict(page)
        if "photo" in page:
            src = photo_path(page["photo"]["path"], item.folder)
            pic = tmp / ("source" + src.suffix.lower())
            shutil.copyfile(src, pic)
            data["photo"] = {**page["photo"], "path": pic.name}
        saved = Item(tmp / "page.json", data, item.meta)
        write_json(saved.source, data)
        for name, face in zip(("front", "back"), saved.sides()):
            outputs = render_pages([face], saved.source, tmp / name, font=font)
            saved.meta[name + "_pages"] = len(outputs)
        write_json(tmp / "meta.json", saved.meta)
        tmp.rename(path)
    return key, True


def select(book, *, ids=(), subject=None, chapter=None, kind=None, tags=(), when=None, unmastered=False):
    if not book.is_dir():
        raise ValueError("尚未创建错题本，请先 add")
    items = []
    for folder in book.iterdir():
        if not re.fullmatch("[0-9a-f]{20}", folder.name) or (ids and folder.name not in ids):
            continue
        if folder.is_symlink() or folder.resolve().parent != book.resolve():
            raise ValueError("错题目录不能指向外部路径")
        meta = json.loads((folder / "meta.json").read_text("utf8"))
        filters = {"subject": subject, "chapter": chapter, "type": kind, "date": when}
        if any(v and meta[k] != v for k, v in filters.items()) or (unmastered and meta["mastery"] >= 3):
            continue
        if not set(tags) <= set(meta["tags"]):
            continue
        source = folder / "page.json"
        items.append(Item(source, read_pages(source)[0], meta))
    if ids and set(ids) != {i.folder.name for i in items}:
        raise ValueError("部分指定编号不存在或被筛选条件排除")
    return sorted(
        items, key=lambda i: (i.meta["subject"], i.meta["chapter"], i.meta["date"], i.folder.name)
    )


def mark(item, level):
    if level not in range(4):
        raise ValueError("掌握程度为 0 至 3")
    item.meta.update(mastery=level, reviews=item.meta["reviews"] + 1, last_review=date.today().isoformat())
    write_json(item.folder / "meta.json", item.meta)
