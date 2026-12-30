"""Tables and original-pixel photo annotations."""

from PIL import Image, ImageDraw, ImageOps

from .equations import glyph, normalize
from .graphics import BLUE, INK, INNER, LINE, ORANGE, TINT, WHITE, blank, paste, stack
from .model import photo_path
from .quality import PRINT, Ink
from .quality import mark as record


def photo_card(cfg, typography, base, roots):
    path = photo_path(cfg["path"], base, roots)
    with Image.open(path, formats=("PNG", "JPEG", "BMP", "WEBP", "TIFF")) as src:
        if src.width * src.height > 40_000_000:
            raise ValueError("照片超过 4000 万像素，请先缩小")
        x0, y0, x1, y1 = cfg.get("crop", [0, 0, *src.size])
        if not 0 <= x0 < x1 <= src.width or not 0 <= y0 < y1 <= src.height:
            raise ValueError(f"photo.crop 超出原图 {src.size}")
        img = src.crop((x0, y0, x1, y1)).convert("RGB")
    gutter = 40 if any("label" in m for m in cfg.get("marks", [])) else 0
    ratio = min((INNER - gutter) / img.width, 620 / img.height)
    original = img
    img = img.resize(
        (max(1, round(img.width * ratio)), max(1, round(img.height * ratio))), Image.Resampling.LANCZOS
    )
    img = ImageOps.expand(img, border=(gutter, 0, 0, 0), fill=WHITE)
    if PRINT.get():
        img.info["vectors"] = [
            Ink("photo", (gutter, 0, *img.size), (original, img.crop((gutter, 0, *img.size))))
        ]
    record(img, "photo")
    draw = ImageDraw.Draw(img)
    colors = {"blue": BLUE, "red": "#C52235", "green": "#00735A", "orange": ORANGE}
    captions = []
    marks = []
    for i, mark in enumerate(cfg.get("marks", [])):
        a, b, c, d = mark["box"]
        if not x0 <= a < c <= x1 or not y0 <= b < d <= y1:
            raise ValueError(f"photo.marks[{i}].box 必须在裁切区域内，坐标按原图像素填写")
        col = colors[mark.get("color", "blue")]
        a, b = gutter + round((a - x0) * ratio), round((b - y0) * ratio)
        c, d = (
            min(img.width - 1, gutter + round((c - x0) * ratio)),
            min(img.height - 1, round((d - y0) * ratio)),
        )
        if min(c - a, d - b) < 9:
            raise ValueError(f"photo.marks[{i}] 太小，请缩小裁切范围")
        marks.append(((a, b, c, d), mark, col))
    occupied = [bounds for bounds, _, _ in marks]
    for (a, b, c, d), mark, col in marks:
        draw.rectangle((a, b, c, d), outline=col, width=4)
        if "label" not in mark:
            continue
        tag = str(len(captions) + 1)
        number = typography.line(tag, 21, WHITE, True)
        badge = max(32, number.width + 8)
        options = []
        for xx, yy in (
            (a - badge, b),
            (a, b - badge),
            (c + 1, b),
            (a, d + 1),
            (c - badge, b - badge),
            (c - badge, d + 1),
            (a - badge, d - badge),
            (c + 1, d - badge),
        ):
            if (
                0 <= xx <= img.width - badge
                and 0 <= yy <= img.height - badge
                and all(
                    xx + badge <= l or yy + badge <= t or xx > r or yy > bot for l, t, r, bot in occupied
                )
            ):
                lo, hi = img.crop((xx, yy, xx + badge, yy + badge)).convert("L").getextrema()
                options.append((hi - lo, xx, yy))
        if not options:
            raise ValueError("照片编号放不下，请放宽裁切范围或减少重叠标注")
        _, xx, yy = min(options, key=lambda p: p[0])
        occupied.append((xx, yy, xx + badge - 1, yy + badge - 1))
        draw.rounded_rectangle((xx, yy, xx + badge - 1, yy + badge - 1), 6, fill=col)
        paste(img, number, xx + (badge - number.width) // 2, yy + (badge - number.height) // 2)
        captions.append(typography.paragraph(f"{tag}   {mark['label']}", 29, INNER, col, True))
    return stack([img, *captions], 14, fill=WHITE)


def table(cfg, typography):
    n = len(cfg["headers"])
    if any(len(row) != n for row in cfg["rows"]):
        raise ValueError("table.rows 各行列数必须与 headers 一致")
    values = [cfg["headers"], *cfg["rows"]]
    grid = []
    minimum = [76] * n
    ideal = [76] * n
    for i, row in enumerate(values):
        cells = []
        for j, value in enumerate(row):
            if isinstance(value, dict):
                raw = normalize(value["math"])
                cell = glyph((r"\approx " if value.get("approx") else "") + raw, 45)
                minimum[j] = max(minimum[j], cell.width + 32)
                ideal[j] = max(ideal[j], minimum[j])
            else:
                cell = str(value)
                size = typography.font(32, i == 0).getlength(cell)
                ideal[j] = max(ideal[j], round(size) + 34)
                if isinstance(value, (float, int)):
                    minimum[j] = max(minimum[j], round(size) + 34)
            cells.append(cell)
        grid.append(cells)
    if sum(minimum) > INNER:
        raise ValueError("表格列太宽，请分表或简化公式")
    extras = [x - y for x, y in zip(ideal, minimum)]
    room = INNER - sum(minimum)
    weights = [v + max(0, room - sum(extras)) / n for v in extras]
    widths = [m + int(room * t / max(1, sum(weights))) for m, t in zip(minimum, weights)]
    widths[-1] += INNER - sum(widths)
    bands = []
    for i, row in enumerate(grid):
        cells = [
            typography.paragraph(c, 32, w - 26, BLUE if not i else INK, i == 0, "center")
            if isinstance(c, str)
            else c
            for c, w in zip(row, widths)
        ]
        h = max(c.height for c in cells) + 32
        if h > 780:
            raise ValueError("表格单行太高，请精简单元格或分表")
        band = blank(INNER, h, TINT if not i else WHITE if i % 2 else "#F7F9FC")
        x = 0
        draw = ImageDraw.Draw(band)
        for cell, span in zip(cells, widths):
            paste(band, cell, x + (span - cell.width) // 2, (h - cell.height) // 2)
            x += span
            if x < INNER:
                draw.line((x, 5, x, h - 6), fill=LINE, width=2)
        draw.line((0, h - 1, INNER - 1, h - 1), fill=LINE, width=2)
        bands.append(band)
    group = [bands[0]]
    remaining = 1080 - bands[0].height
    for band in bands[1:]:
        if band.height > remaining and len(group) > 1:
            yield stack(group, fill=WHITE)
            group = [bands[0]]
            remaining = 1080 - bands[0].height
        group.append(band)
        remaining -= band.height
    yield stack(group, fill=WHITE)
