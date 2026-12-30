"""MathText alpha masks, explicit matrix layout and lossless line breaks."""

import logging
import re
from functools import lru_cache

from matplotlib.font_manager import FontProperties
from matplotlib.mathtext import MathTextParser
from PIL import Image, ImageDraw

from .graphics import BLUE, INK, INNER, blank, fit, paste, stack
from .quality import COMPACT, mark, transform

VECTOR = MathTextParser("path")
PARSER = MathTextParser("agg")
ALIASES = {
    "dfrac": "frac",
    "tfrac": "frac",
    "le": "leq",
    "ge": "geq",
    "ne": "neq",
    "to": "rightarrow",
    "lvert": "vert",
    "rvert": "vert",
    "lVert": "Vert",
    "rVert": "Vert",
    "implies": "Rightarrow",
    "iff": "Leftrightarrow",
    "arctg": "arctan",
}
OPERATORS = {"csc", "sech", "arccot", "arccsc", "arcsec", "arsinh", "sgn", "rank", "diag"}
ENV = re.compile(r"\\begin\{(bmatrix|pmatrix|vmatrix|matrix|cases)\}(.*?)\\end\{\1\}", re.DOTALL)


def normalize(value):
    raw = value.strip()
    for left, right in (("$$", "$$"), ("$", "$"), (r"\(", r"\)"), (r"\[", r"\]")):
        if raw.startswith(left) and raw.endswith(right):
            raw = raw[len(left) : -len(right)].strip()
            break
    if not raw or "$" in raw or "\n" in value or re.search(r"[\u3400-\u9fff]", raw):
        raise ValueError("一行只放一条完整公式，中文说明放 step 或 note")
    if raw.count("{") > 128:
        raise ValueError("单条公式过于复杂，请拆行")

    def substitute(match):
        name = match.group(1)
        if name in (
            "displaystyle",
            "textstyle",
            "limits",
            "nolimits",
            "big",
            "Big",
            "bigg",
            "Bigg",
            "bigl",
            "bigr",
            "Bigl",
            "Bigr",
            "biggl",
            "biggr",
            "Biggl",
            "Biggr",
        ):
            return " "
        if name in OPERATORS:
            return r"\operatorname{" + name + "}"
        return "\\" + ALIASES.get(name, name)

    raw = re.sub(r"\\([a-zA-Z]+)", substitute, raw)
    raw = re.sub(r"(\\(?:frac|sqrt))\s+(?=[{\[])", r"\1", raw)
    atom = r"(\\[a-zA-Z]+|[a-zA-Z0-9])"
    raw = re.sub(r"\\frac(?![a-zA-Z])\s*" + atom + r"\s*" + atom, r"\\frac{\1}{\2}", raw)
    raw = re.sub(r"\\frac(?![a-zA-Z])\s*" + atom + r"\s*(?=\{)", r"\\frac{\1}", raw)
    raw = re.sub(r"(\\frac\{[^{}]*\})\s*" + atom, r"\1{\2}", raw)
    raw = re.sub(r"\\sqrt(?![a-zA-Z])\s*" + atom, r"\\sqrt{\1}", raw)
    return raw.strip()


class _GlyphErrors(logging.Handler):
    def emit(self, record):
        if "glyph" in record.getMessage().lower() or "dummy" in record.getMessage().lower():
            raise ValueError(record.getMessage())


def _parse(parser, raw, size, dpi):
    logger = logging.getLogger("matplotlib")
    guard = _GlyphErrors(logging.WARNING)
    logger.addHandler(guard)
    try:
        prop = FontProperties(size=size, math_fontfamily="stix")
        return parser.parse("$" + raw + "$", dpi=dpi, prop=prop)
    except (ValueError, RuntimeError, OverflowError, RecursionError) as exc:
        raise ValueError(
            f"MathText 无法排版 {raw[:80]!r}，请检查命令、括号和转义 · {str(exc)[:270]}"
        ) from exc
    finally:
        logger.removeHandler(guard)


@lru_cache(maxsize=128)
def _measure(raw, size):
    return _parse(VECTOR, raw, size, 72)


@lru_cache(maxsize=128)
def _mask(raw, size):
    import numpy as np

    vector = _measure(raw, size)
    if vector.width > 10000 or vector.height > 1500:
        raise ValueError("公式过大，请分步写出")
    rendered = _parse(PARSER, raw, size, 144)
    im = Image.fromarray(np.asarray(rendered.image, dtype=np.uint8))
    if not im.getbbox():
        raise ValueError("公式无可见内容")
    im = im.crop(im.getbbox())
    return im.resize(((im.width + 1) // 2, (im.height + 1) // 2), Image.Resampling.LANCZOS)


def glyph(raw, size, color=INK):
    mask = _mask(raw, size)
    im = Image.new("RGBA", mask.size, color)
    im.putalpha(mask)
    return mark(im, "formula", raw, size, color)


def join(parts, gap=14):
    im = blank(sum(p.width for p in parts) + (len(parts) - 1) * gap, max(p.height for p in parts), None)
    x = 0
    for p in parts:
        paste(im, p, x, (im.height - p.height) // 2)
        x += p.width + gap
    return im


def matrix(cfg, size=48, color=INK, width=INNER):
    rows = cfg["rows"]
    n = len(rows[0])
    style = cfg.get("style", "bmatrix")
    if any(len(row) != n for row in rows) or (style == "cases" and n > 2):
        raise ValueError("矩阵每行的列数须相同，cases 支持一列方程或两列表达式与条件")
    cells = [[glyph(normalize(str(cell)), size, color) for cell in row] for row in rows]
    widths = [max(im.width for im in col) for col in zip(*cells)]
    heights = [max(im.height for im in row) for row in cells]
    w, h = sum(widths) + 36 * (n - 1) + 42, sum(heights) + 22 * (len(rows) - 1) + 30
    grid = blank(w, h, None)
    y = 15
    for row, height in zip(cells, heights):
        x = 21
        for im, span in zip(row, widths):
            pad = 0 if style == "cases" else (span - im.width) // 2
            paste(grid, im, x + pad, y + (height - im.height) // 2)
            x += span + 36
        y += height + 22
    draw = ImageDraw.Draw(grid)
    parts = []
    if "left" in cfg:
        parts.append(glyph(normalize(cfg["left"]), size, color))
    if style == "cases":
        brace = glyph(r"\{", 100, color)
        brace = transform(brace.resize((23, h), Image.Resampling.LANCZOS), brace)
        parts.append(brace)
    elif style != "matrix":
        for x, sign in [(3, 1), (w - 4, -1)]:
            far = x + sign * 12
            if style == "bmatrix":
                draw.line([(far, 2), (x, 2), (x, h - 3), (far, h - 3)], fill=color, width=3)
            elif style == "vmatrix":
                draw.line([(x, 2), (x, h - 3)], fill=color, width=3)
            else:
                start = 90 if sign > 0 else -90
                draw.arc(
                    (x if sign > 0 else x - 28, 1, x + 28 if sign > 0 else x, h - 2),
                    start,
                    start + 180,
                    fill=color,
                    width=3,
                )
    parts.append(grid)
    if "right" in cfg:
        parts.append(glyph(normalize(cfg["right"]), size, color))
    return fit(join(parts), width)


def cuts(raw):
    depth = 0
    for match in re.finditer(r"\\[A-Za-z]+|\\.|.", raw):
        symbol = match.group()
        if symbol in ("{", "(", "[", r"\{"):
            depth += 1
        elif symbol in ("}", ")", "]", r"\}"):
            depth -= 1
        elif (
            depth == 0
            and match.start() > 0
            and symbol
            in (
                ("=", r"\Rightarrow", r"\Leftrightarrow", r"\approx", r"\equiv", r"\leq", r"\geq")
                + (("+", "-") if COMPACT.get() and raw[match.start() - 1] not in "_^=+-" else ())
            )
        ):
            yield match.start()


def formula(value, is_answer=False, width=INNER):
    raw = normalize(value)
    color = BLUE if is_answer else INK
    size = 56 if is_answer else 51
    if COMPACT.get():
        size -= 4
    env = ENV.search(raw)
    if env:
        before, after = raw[: env.start()].strip(), raw[env.end() :].strip()
        body = re.sub(r"\\\\\s*$", "", env[2].strip())
        cfg = {"style": env[1], "rows": [r.split("&") for r in body.split(r"\\")]}
        if before:
            cfg["left"] = before
        if after:
            cfg["right"] = after
        return matrix(cfg, size - 3, color, width)
    positions = [0, *cuts(raw), len(raw)]
    lines = []
    start = 0
    while start < len(positions) - 1:
        end = len(positions) - 1
        if _measure(raw[positions[start] :], size).width > width * 1.32:
            end = start + 1
            while end + 1 < len(positions):
                portion = raw[positions[start] : positions[end + 1]]
                if _measure(portion, size).width > width * 1.15:
                    break
                end += 1
        lines.append(fit(glyph(raw[positions[start] : positions[end]], size, color), width))
        start = end
    return stack(lines, 24)
