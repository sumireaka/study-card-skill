"""Ink bounds follow the same composition and scaling transforms as the pixels."""

from contextvars import ContextVar
from typing import NamedTuple

from PIL import ImageChops

COMPACT = ContextVar("compact", default=False)
PRINT = ContextVar("print", default=False)
DARK = [255 if i < 228 else 0 for i in range(256)]


class LayoutError(ValueError):
    pass


class Ink(NamedTuple):
    kind: str
    box: tuple
    detail: tuple = ()


def mark(im, kind, *detail):
    bounds = im.getbbox() if im.mode == "RGBA" else im.convert("L").point(DARK).getbbox()
    if not bounds:
        raise LayoutError(f"{kind} 空白图或缺少内容")
    im.info.setdefault("ink", []).append(Ink(kind, bounds, detail))
    return im


def transfer(dst, src, x=0, y=0, sx=1.0, sy=1.0):
    def moved(box):
        a, b, c, d = box
        return (round(x + a * sx), round(y + b * sy), round(x + c * sx), round(y + d * sy))

    for name in ("ink", "vectors"):
        if name in src.info:
            entries = dst.info.setdefault(name, [])
            entries.extend(Ink(item.kind, moved(item.box), item.detail) for item in src.info[name])


def transform(dst, src, offset=None):
    for key in ("ink", "vectors"):
        dst.info.pop(key, None)
    if offset:
        transfer(dst, src, -offset[0], -offset[1])
        if PRINT.get():
            for i, v in enumerate(dst.info.get("vectors", [])):
                if v.kind == "figure":
                    data, original = v.detail
                    mask = (
                        ImageChops.difference(src, original)
                        .convert("L")
                        .point(lambda p: 255 if p > 8 else 0)
                    )
                    dst.info["vectors"][i] = Ink(v.kind, v.box, (data, mask))
    else:
        transfer(dst, src, 0, 0, dst.width / src.width, dst.height / src.height)
    return dst


def vector_plot(im, fig):
    if PRINT.get():
        from io import BytesIO

        import matplotlib as mpl

        stream = BytesIO()
        with mpl.rc_context({"pdf.fonttype": 42}):
            fig.savefig(stream, format="pdf", dpi=300)
        im.info["vectors"] = [Ink("figure", (0, 0, *im.size), (stream.getvalue(), im.copy()))]
    return im


def collision(items, width, height):
    active = []
    for item in sorted(items, key=lambda v: v.box[1]):
        a, b, c, d = item.box
        if not (0 <= a < c <= width and 0 <= b < d <= height):
            raise LayoutError(f"{item.kind} 越界或截断 {item.box}")
        active = [p for p in active if p.box[3] > b]
        for other in active:
            if other.box[0] < c and other.box[2] > a:
                raise LayoutError(f"{item.kind} 与 {other.kind} 重叠 {item.box} / {other.box}")
        active.append(item)


def audit(im, blocks):
    items = im.info.get("ink", [])
    if not blocks or not items:
        raise LayoutError("空白页或缺失内容")
    collision(blocks, *im.size)
    collision([item for item in items if item.kind in {"text", "formula"}], *im.size)
    for item in items:
        a, b, c, d = item.box
        if not (0 < a < c < im.width and 0 < b < d < im.height):
            raise LayoutError(f"{item.kind} 内容触边或截断")
        if item.kind in {"formula", "text"}:
            lo, hi = im.crop(item.box).convert("L").getextrema()
            if hi - lo < 10 and lo > 210:
                raise LayoutError(f"{item.kind} 绘制后丢失")
    return {
        "size": im.size,
        "blocks": [(x.kind, x.box) for x in blocks],
        "bounds": [(x.kind, x.box) for x in items],
        "attempt": 1 + int(COMPACT.get()),
    }


def require_ink(kind, value, img):
    items = img.info.get("ink", [])
    needs_formula = kind in {"math", "given", "matrix", "reaction"} or (
        kind == "result" and (isinstance(value, str) or "math" in value)
    )
    if needs_formula and not any(p.kind == "formula" for p in items):
        raise LayoutError(f"{kind} 缺少公式")
    if not items:
        raise LayoutError(f"{kind} 未记录内容或绘制为空")
