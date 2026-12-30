"""A4 typesetting using measured card layers and offline page verification."""

import os
import tempfile
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

try:
    import pypdfium2 as pdfium
    from pypdf import PdfReader, PdfWriter, Transformation
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
except ImportError as exc:
    raise ValueError(
        "PDF 需额外依赖，请运行 install.ps1 -Pdf 或 python -m pip install -r requirements-pdf.txt"
    ) from exc

from .graphics import BLUE, INK, LINE, MUTED, TINT, Type
from .quality import PRINT

W, H = A4


@lru_cache(maxsize=8)
def font_name(path):
    import hashlib

    name = "CJK" + hashlib.sha1(path.encode()).hexdigest()[:10]
    try:
        pdfmetrics.registerFont(TTFont(name, path))
    except Exception as exc:
        raise ValueError(f"无法嵌入中文字体 {path}，请通过 --font 指定可嵌入的 TrueType 字体") from exc
    return name


def write(c, text, x, y, size, font, color=INK, span=485):
    width = pdfmetrics.stringWidth(text, font, size)
    if width > span:
        size *= span / width
    if size < 8:
        raise ValueError(f"印刷标题过长，请精简 {text[:24]}")
    c.setFont(font, size)
    c.setFillColor(HexColor(color))
    c.drawString(x, y, text)


def equation(c, detail, x, y, w, h):
    from matplotlib.font_manager import FontProperties
    from matplotlib.path import Path as MPath
    from matplotlib.textpath import TextPath

    raw, size, color = detail
    path = TextPath(
        (0, 0), "$" + raw + "$", size=size, prop=FontProperties(math_fontfamily="stix"), usetex=False
    )
    bounds = path.get_extents()
    if not bounds.width or not bounds.height:
        raise ValueError(f"空白矢量公式 {raw}")
    c.saveState()
    c.translate(x, y)
    c.scale(w / bounds.width, h / bounds.height)
    c.translate(-bounds.xmin, -bounds.ymin)
    pen = c.beginPath()
    last = None
    for pts, code in path.iter_segments(curves=True, simplify=False):
        if code == MPath.MOVETO:
            pen.moveTo(*pts)
        elif code == MPath.LINETO:
            pen.lineTo(*pts)
        elif code == MPath.CURVE3:
            q, end = pts[:2], pts[2:]
            pen.curveTo(*((last + 2 * q) / 3), *((end + 2 * q) / 3), *end)
        elif code == MPath.CURVE4:
            pen.curveTo(*pts)
        elif code == MPath.CLOSEPOLY:
            pen.close()
        last = pts[-2:]
    c.setFillColor(HexColor(color))
    c.drawPath(pen, stroke=0, fill=1, fillMode=1)
    c.restoreState()


def vector_text(c, detail, x, y, w, h):
    text, path, size, color = detail
    font = font_name(path)
    profile = ImageFont.truetype(path, size)
    bb = profile.getbbox(text, anchor="ls")
    ink = profile.getmask(text, mode="L").getbbox()
    unit = ink[2] - ink[0]
    c.saveState()
    c.translate(x, y)
    c.scale(w / max(1, unit), h / max(1, ink[3] - ink[1]))
    c.setFont(font, size)
    c.setFillColor(HexColor(color))
    c.drawString(-bb[0] - ink[0], bb[1] + ink[3], text)
    c.restoreState()


def layer(c, im, left, top, scale):
    base = im.convert("RGBA")
    underlays = []
    for part in im.info.get("vectors", []):
        l, t, r, b = part.box
        data, original = part.detail
        if part.kind == "figure":
            underlays.append((data, left + l * scale, top - b * scale, (r - l) * scale, (b - t) * scale))
        else:
            c.drawImage(
                ImageReader(data), left + l * scale, top - b * scale, (r - l) * scale, (b - t) * scale
            )
        box = (max(l, 0), max(t, 0), min(r, im.width), min(b, im.height))
        ref = original.resize((r - l, b - t), Image.Resampling.LANCZOS).crop(
            (box[0] - l, box[1] - t, box[2] - l, box[3] - t)
        )
        overlay = im.crop(box)
        if ref.size != overlay.size:
            raise ValueError("图像变换与打印范围不符")
        if original.mode == "L":
            mask = ref
        else:
            mask = ImageChops.difference(overlay, ref).convert("L").point(lambda p: 255 if p > 16 else 0)
        overlay.putalpha(mask)
        base.paste(overlay, box)
    painter = ImageDraw.Draw(base)
    elements = [e for e in im.info["ink"] if e.kind in ("formula", "text")]
    for e in elements:
        a, b, d, f = e.box
        on_plot = any(
            v.kind == "figure" and v.box[0] <= a and v.box[1] <= b and v.box[2] >= d and v.box[3] >= f
            for v in im.info.get("vectors", [])
        )
        if on_plot:
            painter.rectangle((a - 2, b - 2, d + 1, f + 1), fill="white")
        else:
            bg = base.getpixel((max(0, a - 1), (b + f) // 2))
            painter.rectangle((a, b, d - 1, f - 1), fill=bg)
    c.drawImage(
        ImageReader(base), left, top - scale * im.height, scale * im.width, scale * im.height, mask="auto"
    )
    for e in elements:
        a, b, d, f = e.box
        draw = equation if e.kind == "formula" else vector_text
        draw(c, e.detail, left + a * scale, top - f * scale, (d - a) * scale, (f - b) * scale)
    return underlays


def pages(items, order, duplex, font):
    from render import make_renderer

    contents = (len(items) + 15) // 16
    layout = [("cover", 0, 0)] + [("contents", i, 0) for i in range(contents)]
    positions = {}
    pair = [(i, j) for i in range(len(items)) for j in (0, 1)]
    if order == "test":
        pair.sort(key=lambda v: v[1])
    for i, side in pair:
        if (
            duplex
            and len(layout) % 2
            and ((order == "paired" and side == 0) or (order == "test" and i == 0))
        ):
            layout.append(("notes", 0, 0))
        positions[i, side] = len(layout) + 1
        item = items[i]
        pages = make_renderer(item.source, font).render(item.sides()[side])
        layout.extend(("front" if side == 0 else "back", i, n) for n in range(len(pages)))
    return layout, positions


def verify(path, layout):
    reader = PdfReader(path)
    if len(reader.pages) != len(layout):
        raise ValueError("PDF 导出漏页")
    doc = pdfium.PdfDocument(str(path))
    try:
        for n, ((kind, index, part), page) in enumerate(zip(layout, reader.pages)):
            if abs(float(page.mediabox.width) - W) > 1 or abs(float(page.mediabox.height) - H) > 1:
                raise ValueError("PDF 页面尺寸异常")
            text = page.extract_text()
            if f"{n + 1:02d} / {len(layout):02d}" not in text:
                raise ValueError(f"PDF 页码缺失 {n + 1}")
            if kind in ("front", "back") and f"{index + 1:02d}" not in text:
                raise ValueError(f"PDF 题号缺失 {n + 1}")
            pg = doc[n]
            bitmap = pg.render(scale=1.1)
            gray = bitmap.to_pil().convert("L")
            box = gray.point(lambda v: 255 if v < 200 else 0).getbbox()
            if not box or min(box[0], box[1], gray.width - box[2], gray.height - box[3]) < 12:
                raise ValueError(f"PDF 第 {n + 1} 页为空白或触边")
            if kind in ("front", "back"):
                center = gray.crop((40, 100, gray.width - 40, gray.height - 92))
                if sum(center.histogram()[:165]) < 180:
                    raise ValueError(f"PDF 第 {n + 1} 页缺少正文")
            bitmap.close()
            pg.close()
    finally:
        doc.close()


def export(items, dest, order="paired", duplex=False, title="错题复习册", font=None):
    if not items or len(items) > 300:
        raise ValueError("每份复习册需要 1 至 300 题")
    dest = Path(dest).expanduser()
    dest = dest.parent.resolve() / dest.name
    if dest.suffix.lower() != ".pdf" or dest.is_symlink():
        raise ValueError("请指定本地 .pdf 输出文件")
    dest.parent.mkdir(parents=True, exist_ok=True)
    typography = Type(font)
    normal, bold = map(font_name, typography.fonts)
    typography.check(title, True)
    layout, positions = pages(items, order, duplex, font)
    total = len(layout)
    mem = BytesIO()
    c = canvas.Canvas(mem, pagesize=A4, pageCompression=1)
    c.setTitle(title)
    c.setAuthor("math-solution-image")
    overlays = {}
    sheets = []
    for n, (kind, i, part) in enumerate(layout, 1):
        left = 56 if duplex and n % 2 else 42 if duplex else 49
        right = left + W - 98
        write(c, f"{n:02d} / {total:02d}", right - 57, 30, 11, normal, MUTED)
        write(c, title, left, 30, 10, normal, MUTED, 360)
        c.setStrokeColor(HexColor(LINE))
        c.line(left, 51, right, 51)
        if kind == "cover":
            c.setFillColor(HexColor(TINT))
            c.roundRect(left, H - 399, right - left, 298, 15, stroke=0, fill=1)
            write(c, "自测版" if order == "test" else "题解对照版", left + 28, H - 156, 16, bold, BLUE)
            write(c, title, left + 28, H - 246, 40, bold, INK, right - left - 56)
            count = len(set((x.meta["subject"], x.meta["chapter"]) for x in items))
            write(c, f"{count} 章    /    {len(items)} 题", left + 28, H - 307, 17, normal, MUTED)
            write(c, "先独立作答，再翻到解析页核对第一步和易错点。", left, H - 466, 15, normal)
            for index, key in enumerate(["姓名", "练习日期", "下次复习"]):
                y = H - 566 - index * 63
                write(c, key, left, y, 13, bold, BLUE)
                c.line(left + 88, y - 4, right, y - 4)
        elif kind == "contents":
            write(c, "目录", left, H - 95, 30, bold)
            for dx, word in [(0, "编号"), (57, "章节与题型"), (380, "题目页"), (444, "解析页")]:
                write(c, word, left + dx, H - 150, 12, bold, BLUE)
            for j in range(i * 16, min((i + 1) * 16, len(items))):
                y = H - 192 - (j % 16) * 36
                meta = items[j].meta
                phrase = "  /  ".join(dict.fromkeys([meta["subject"], meta["chapter"], meta["type"]]))
                typography.check(phrase, False)
                write(c, f"{j + 1:02d}", left, y, 13, normal, MUTED)
                write(c, phrase, left + 57, y, 12, normal, INK, 305)
                for side, x in enumerate((390, 456)):
                    write(c, str(positions[j, side]), left + x, y, 12, bold, BLUE)
                c.line(left, y - 12, right, y - 12)
        elif kind == "notes":
            write(c, "演算与复盘", left, H - 93, 24, bold)
            for y in range(110, 720, 28):
                c.line(left, y, right, y)
        else:
            item = items[i]
            if part == 0:
                token = PRINT.set(True)
                try:
                    sheets = make_for_print(item, kind, font)
                finally:
                    PRINT.reset(token)
            im = sheets[part]
            info = item.meta
            caption = f"{i + 1:02d}    " + ("题目" if kind == "front" else "解析")
            if len(sheets) > 1:
                caption += f"   {part + 1}/{len(sheets)}"
            write(c, caption, left, H - 56, 14, bold, BLUE)
            write(c, info["chapter"], left + 162, H - 56, 14, bold, INK, 330)
            c.line(left, H - 74, right, H - 74)
            scale = min((right - left) / im.width, (H - 158) / im.height)
            wide = scale * im.width
            note_space = right - left - wide
            x = left if note_space > 108 else left + note_space / 2
            overlays[n - 1] = layer(c, im, x, H - 85, scale)
            if note_space > 108:
                write(
                    c, "复盘笔记" if kind == "back" else "演算区", x + wide + 18, H - 122, 12, bold, MUTED
                )
                for y in range(98, 690, 26):
                    c.line(x + wide + 18, y, right, y)
            bottom = H - 85 - im.height * scale
            if bottom > 188:
                write(
                    c, "作答区" if kind == "front" else "需要再练的步骤", left, bottom - 22, 12, bold, MUTED
                )
                for y in range(91, round(bottom) - 38, 27):
                    c.line(left, y, right, y)
        c.showPage()
    c.save()
    reader = PdfReader(mem)
    writer = PdfWriter()
    writer.add_metadata({"/Title": title})
    for n, original in enumerate(reader.pages):
        page = writer.add_page(original)
        for data, x, y, w, h in overlays.get(n, []):
            fig = PdfReader(BytesIO(data)).pages[0]
            tr = (
                Transformation()
                .scale(w / float(fig.mediabox.width), h / float(fig.mediabox.height))
                .translate(x, y)
            )
            page.merge_transformed_page(fig, tr, over=False)
    writer.add_outline_item(title="目录", page_number=1)
    for i, it in enumerate(items):
        parent = writer.add_outline_item(
            title=f"{i + 1:02d}  {it.meta['chapter']}", page_number=positions[i, 0] - 1
        )
        writer.add_outline_item(title="解析", page_number=positions[i, 1] - 1, parent=parent)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        path = Path(temp) / "verified.pdf"
        writer.write(str(path))
        verify(path, layout)
        os.replace(path, dest)
    print(f"{dest} | {total} A4 pages, {len(items)} problems | verified")
    return layout


def make_for_print(item, kind, font):
    from render import make_renderer

    return make_renderer(item.source, font).render(item.sides()[int(kind == "back")])
