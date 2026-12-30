"""Shared dimensions use a 1080 px logical page."""

import os
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .quality import COMPACT, LayoutError, mark, transfer, transform

WHITE = "#FFFFFF"
INK = "#132B43"
MUTED = "#425974"
BLUE = "#115DC0"
ORANGE = "#B44911"
LINE = "#D6E2F0"
TINT = "#EFF6FF"
WIDTH = 1080
INNER = 972


def blank(w, h, fill=WHITE):
    if not 0 < w <= 6000 or not 0 < h <= 20000 or w * h > 16_000_000:
        raise ValueError(f"内容过大 {w}×{h}，请拆成多行")
    return Image.new("RGB" if fill else "RGBA", (w, h), fill or (0, 0, 0, 0))


def paste(dst, src, x, y):
    if x < 0 or y < 0 or x + src.width > dst.width or y + src.height > dst.height:
        raise LayoutError(f"内容越界 {src.size}，可用空间 {dst.size}，请拆行或精简标注")
    if dst.mode == "RGBA" and src.mode == "RGBA":
        dst.alpha_composite(src, (x, y))
    else:
        dst.paste(src, (x, y), src if src.mode == "RGBA" else None)
    transfer(dst, src, x, y)


def stack(images, gap=0, width=None, align="center", fill=None):
    width = width or max(im.width for im in images)
    out = blank(width, sum(i.height for i in images) + (len(images) - 1) * gap, fill)
    y = 0
    for im in images:
        x = 0 if align == "left" else (width - im.width) // 2
        paste(out, im, x, y)
        y += im.height + gap
    return out


def fit(img, limit, min_factor=0.72):
    if img.width <= limit:
        return img
    factor = limit / img.width
    if factor < min_factor:
        raise LayoutError("内容过宽，请在等号处拆行、拆表或缩短标注")
    return transform(img.resize((limit, max(1, round(img.height * factor))), Image.Resampling.LANCZOS), img)


def choose_font(requested=None):
    config = Path(__file__).resolve().parents[2] / "font-path.txt"
    if not requested and config.is_file():
        requested = Path(config.read_text("utf-8").strip())
    options = (
        [requested]
        if requested
        else [
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc",
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/simhei.ttf",
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/NotoSansSC-VF.ttf",
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
            Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
            Path("/System/Library/Fonts/PingFang.ttc"),
            Path("/Library/Fonts/Arial Unicode.ttf"),
        ]
    )
    path = next((p for p in options if p and p.is_file()), None)
    if not path:
        raise ValueError("找不到中文字体，请用 --font 指定本地中文 TTF/TTC/OTF")
    bold = path.with_name(path.name.replace("Regular", "Bold").replace("msyh.ttc", "msyhbd.ttc"))
    return str(path), str(bold if bold.is_file() else path)


@lru_cache(maxsize=32)
def _font(path, size):
    return ImageFont.truetype(path, size)


@lru_cache(maxsize=6)
def _charmap(path):
    from matplotlib.ft2font import FT2Font

    return frozenset(FT2Font(path).get_charmap())


class Type:
    def __init__(self, path=None):
        self.fonts = choose_font(path)
        self.check("题目解答", False)

    def check(self, value, bold):
        chars = _charmap(self.fonts[bold])
        missing = "".join(sorted({c for c in value if not c.isspace() and ord(c) not in chars}))
        if missing:
            raise ValueError(f"当前字体缺少字符 {missing[:20]!r}，请用 --font 指定完整中文字体")

    def font(self, size, bold=False):
        return _font(self.fonts[bold], round(size * 0.92) if COMPACT.get() else size)

    def lines(self, value, size, width, bold=False):
        self.check(value, bold)
        font = self.font(size, bold)
        lines = []
        for para in value.splitlines():
            rest = para.strip()
            while rest:
                lo, hi = 1, min(len(rest), 256)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if font.getlength(rest[:mid]) <= width - 5:
                        lo = mid
                    else:
                        hi = mid - 1
                n = lo
                if n < len(rest):
                    if len(rest) - n < 4 and n > 10:
                        n = len(rest) - 4
                    tokens = re.finditer(
                        r"(?:ln|log|sin|cos|tan) *[A-Za-z0-9.]+|[A-Za-z0-9_.]+(?:/[A-Za-z0-9_.]+)*", rest
                    )
                    blocked = {i for m in tokens for i in range(m.start() + 1, min(m.end(), n + 1))}
                    valid = (
                        i
                        for i in range(n, max(0, n // 2), -1)
                        if i not in blocked
                        and rest[i] not in "，。！；：、？）】》,.!?:;)]"
                        and rest[i - 1] not in "（【《(["
                    )
                    n = next(valid, n)
                lines.append(rest[:n].rstrip())
                rest = rest[n:].lstrip()
        if not lines:
            raise ValueError("文字不能为空")
        return lines

    def line(self, value, size=34, color=INK, bold=False):
        self.check(value, bold)
        if "\n" in value:
            raise ValueError("此处标注需放在一行")
        font = self.font(size, bold)
        x0, y0, x1, y1 = font.getbbox(value)
        img = blank(x1 - x0 + 2, y1 - y0 + 2, None)
        ImageDraw.Draw(img).text((1 - x0, 1 - y0), value, font=font, fill=color)
        return mark(img, "text", value, self.fonts[bold], font.size, color)

    def paragraph(self, value, size=34, width=INNER, color=INK, bold=False, align="left"):
        parts = [self.line(s, size, color, bold) for s in self.lines(value, size, width, bold)]
        return stack(parts, round(size * 0.44), align=align)
