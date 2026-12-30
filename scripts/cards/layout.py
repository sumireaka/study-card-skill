"""Compose measured blocks once, then paginate by height and teaching unit."""

import re
from dataclasses import dataclass

from PIL import Image, ImageDraw

from .equations import formula, matrix
from .graphics import (
    BLUE,
    INK,
    INNER,
    LINE,
    MUTED,
    ORANGE,
    TINT,
    WIDTH,
    Type,
    blank,
    paste,
    stack,
)
from .insets import photo_card, table
from .quality import COMPACT, Ink, LayoutError, audit, require_ink, transform

MAX_HEIGHT = 2480
GAP = 30


@dataclass
class Block:
    kind: str
    image: Image.Image

    @property
    def height(self):
        return self.image.height + GAP


def paginate(blocks, capacity):
    n = len(blocks)
    costs = [(0, 0, 0)] * (n + 1)
    breaks = [n] * n
    for i in range(n - 1, -1, -1):
        height = 0
        choices = []
        for j in range(i + 1, n + 1):
            height += blocks[j - 1].height
            if height > capacity:
                break
            pages, penalty, ragged = costs[j]
            boundary = 0
            if j < n:
                if blocks[j - 1].kind in {"step", "question", "first"}:
                    boundary += 60
                if blocks[j].kind in {
                    "math",
                    "matrix",
                    "plot",
                    "reaction",
                    "circuit",
                    "table",
                    "molecule",
                    "logic",
                    "response",
                }:
                    boundary += 8
                if blocks[j].kind == "result" or j == n - 1:
                    boundary += 50
            choices.append(((pages + 1, penalty + boundary, ragged + (capacity - height) ** 2), j))
        if not choices:
            raise LayoutError(f"{blocks[i].kind} 单块过高，请拆成更短的行")
        costs[i], breaks[i] = min(choices)
    chunks = []
    start = 0
    while start < n:
        chunks.append(blocks[start : breaks[start]])
        start = breaks[start]
    if [id(b) for items in chunks for b in items] != [id(b) for b in blocks] or not all(chunks):
        raise LayoutError("分页丢失或重复内容")
    return chunks


class Renderer:
    def __init__(self, source, font=None, width=1080, photo_roots=()):
        self.base = source.parent
        self.roots = photo_roots
        self.type = Type(font)
        self.width = width

    def header(self, page, page_num, count):
        topic = self.type.line(page.get("topic", "解题卡"), 29, BLUE, True)
        if topic.width > INNER - 210:
            raise ValueError("topic 过长，请简写题型")
        head = self.type.paragraph(page["title"], 53, INNER, INK, True)
        im = blank(INNER, topic.height + head.height + 54)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 2, 8, topic.height - 1), 4, BLUE)
        paste(im, topic, 24, 0)
        if count > 1:
            page_id = self.type.line(f"{page_num:02d}  /  {count:02d}", 25, MUTED, True)
            paste(im, page_id, INNER - page_id.width, 0)
        paste(im, head, 0, topic.height + 22)
        d.line((0, im.height - 2, INNER - 1, im.height - 2), fill=LINE, width=2)
        return im

    def side(self, tag, value, color, bold=False):
        title = self.type.line(tag, 30, color, True)
        x = title.width + 27
        body = self.type.paragraph(value, 35 if bold else 34, INNER - x, INK if bold else MUTED, bold)
        im = blank(INNER, max(body.height, title.height + 6))
        paste(im, title, 0, 3)
        paste(im, body, x, 0)
        return im

    def focus(self, tag, parts):
        title = self.type.line(tag, 30, BLUE, True)
        body = stack(parts, 18, width=INNER - 64, align="left" if tag != "结论" else "center")
        h = title.height + body.height + 72
        im = blank(INNER, h)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle(
            (0, 0, INNER - 1, h - 1),
            22,
            fill=TINT if tag != "结论" else "#F4F8FF",
            outline=BLUE if tag == "结论" else TINT,
            width=3,
        )
        paste(im, title, 32, 24)
        paste(im, body, 32, title.height + 43)
        return im

    def row(self, kind, value, step):
        t = self.type
        if kind == "step":
            if re.match(r"^(?:[①-⑳]|\d+[.、)）]|第.{1,3}步)", value):
                yield t.paragraph(value, 35, INNER, INK, True)
            else:
                yield self.side(f"{step:02d}", value, BLUE, True)
        elif kind == "note":
            lines = t.lines(value, 33, INNER)
            for start in range(0, len(lines), 12):
                yield stack(
                    [t.line(line, 33, MUTED) for line in lines[start : start + 12]], 15, align="left"
                )
        elif kind == "check":
            yield self.side("验算", value, BLUE)
        elif kind == "pitfall":
            yield self.side("易错点", value, ORANGE)
        elif kind == "math":
            yield formula(value)
        elif kind == "result":
            info = value if isinstance(value, dict) else {"math": value}
            parts = []
            if "math" in info:
                parts.append(formula(info["math"], True, INNER - 64))
            if "text" in info:
                parts.append(t.paragraph(info["text"], 34, INNER - 64, INK, True, "center"))
            yield self.focus("结论", parts)
        elif kind == "matrix":
            yield matrix(value)
        elif kind == "logic":
            from .logic import render_logic

            yield from render_logic(value, t)
        elif kind == "response":
            from .response import response

            yield from response(value, t)
        elif kind == "table":
            yield from table(value, t)
        elif kind == "plot":
            from .plots import plot

            yield plot(value, t)
        elif kind == "circuit":
            from .circuits import circuit

            yield circuit(value, t)
        elif kind == "reaction":
            from .chemistry import reaction

            yield reaction(value, t)
        elif kind == "molecule":
            from .chemistry import molecules

            yield molecules(value, t)
        else:
            raise ValueError(f"未知行类型 {kind}")

    def blocks(self, page):
        if "photo" in page:
            yield Block("photo", photo_card(page["photo"], self.type, self.base, self.roots))
        if "question" in page:
            yield Block("question", self.side("题目", page["question"], BLUE))
        if "given" in page:
            im = formula(page["given"])
            require_ink("given", page["given"], im)
            yield Block("given", im)
        if "first" in page:
            body = self.type.paragraph(page["first"], 35, INNER - 64)
            yield Block("first", self.focus("第一步怎么想", [body]))
        step = 0
        for i, row in enumerate(page["rows"]):
            kind, val = next(iter(row.items()))
            step += kind == "step"
            try:
                count = 0
                for image in self.row(kind, val, step):
                    require_ink(kind, val, image)
                    count += 1
                    yield Block(kind, image)
                if not count:
                    raise LayoutError("未生成该行")
            except LayoutError as exc:
                raise LayoutError(f"rows[{i}].{kind} · {exc}") from exc
            except (ValueError, OSError, RuntimeError) as exc:
                raise ValueError(f"rows[{i}].{kind} · {exc}") from exc

    def render(self, page):
        try:
            return list(self._compose(page))
        except LayoutError as first:
            token = COMPACT.set(True)
            try:
                return list(self._compose(page))
            except LayoutError as second:
                raise LayoutError(f"排版重试后仍失败，请拆行或分图 · {second}（首次 {first}）") from second
            finally:
                COMPACT.reset(token)

    def _compose(self, page):
        header = self.header(page, 1, 1)
        budget = MAX_HEIGHT - header.height - 116
        groups = paginate(list(self.blocks(page)), budget)
        for i, group in enumerate(groups, 1):
            head = self.header(page, i, len(groups)) if len(groups) > 1 else header
            h = head.height + 116 + sum(item.height for item in group)
            image = blank(WIDTH, h)
            paste(image, head, 54, 43)
            boxes = [Ink("header", (54, 43, 54 + head.width, 43 + head.height))]
            y = 43 + head.height + 31
            for item in group:
                block = item.image
                if block.width > INNER:
                    raise LayoutError(f"{item.kind} 超出页边距，请拆行")
                x = 54 if item.kind in ("step", "note") else (WIDTH - block.width) // 2
                paste(image, block, x, y)
                boxes.append(Ink(item.kind, (x, y, x + block.width, y + block.height)))
                y += item.height
            if self.width != WIDTH:
                resized = image.resize(
                    (self.width, round(self.width * h / WIDTH)), Image.Resampling.LANCZOS
                )
                image = transform(resized, image)
                boxes = [Ink(b.kind, tuple(round(v * self.width / WIDTH) for v in b.box)) for b in boxes]
            image.info["audit"] = {**audit(image, boxes), "page": i, "total": len(groups)}
            yield image
