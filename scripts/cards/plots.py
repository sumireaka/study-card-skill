"""A bounded arithmetic grammar over floating-point arrays."""

import ast
import re

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from PIL import Image, ImageDraw

from .graphics import BLUE, INK, INNER, LINE, MUTED, ORANGE, WHITE, blank, paste, stack
from .quality import LayoutError, mark, vector_plot

FUNCTIONS = {
    "sin": np.sin,
    "cos": np.cos,
    "tan": np.tan,
    "arcsin": np.arcsin,
    "arccos": np.arccos,
    "arctan": np.arctan,
    "sqrt": np.sqrt,
    "exp": np.exp,
    "log": np.log,
    "ln": np.log,
    "log10": np.log10,
    "abs": np.abs,
    "sinh": np.sinh,
    "cosh": np.cosh,
    "tanh": np.tanh,
}
OPS = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide, ast.Pow: np.power}
COLORS = (BLUE, "#07817C", "#8553B7", ORANGE, "#466037", "#8C3956")


def interval(pair, name):
    a, b = pair
    if b <= a or b - a < max(1e-12, abs(a) * 1e-13):
        raise ValueError(f"{name} 需要递增且可区分的两个端点")
    return a, b


def sample(expr, x, breaks=()):
    if len(expr) > 280 or not re.fullmatch(r"[a-zA-Z0-9.+*/^() \-]+", expr):
        raise ValueError("表达式仅允许 x、数字、白名单函数、括号和算术符号")
    try:
        tree = ast.parse(expr.strip().replace("^", "**"), mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("函数表达式语法错误，乘法请写 *") from exc
    if sum(1 for _ in ast.walk(tree)) > 100:
        raise ValueError("函数表达式超过 100 个语法节点")
    x = np.asarray(x, dtype=np.float64)
    gaps = ~np.isfinite(x)

    def gap_at_zero(v):
        gaps[:] |= v == 0
        gaps[1:] |= np.signbit(v[1:]) != np.signbit(v[:-1])

    def walk(node):
        if isinstance(node, ast.Constant) and type(node.value) in (float, int) and abs(node.value) <= 1e12:
            val = np.full_like(x, float(node.value))
        elif isinstance(node, ast.Name) and node.id in ("x", "pi", "e"):
            val = x if node.id == "x" else np.full_like(x, np.pi if node.id == "pi" else np.e)
        elif isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
            val = walk(node.operand)
            if isinstance(node.op, ast.USub):
                val = -val
        elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Div):
                gap_at_zero(right)
            if isinstance(node.op, ast.Pow) and np.all(right < 0):
                gap_at_zero(left)
            val = OPS[type(node.op)](left, right)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in FUNCTIONS
            and len(node.args) == 1
            and not node.keywords
        ):
            arg = walk(node.args[0])
            if node.func.id == "tan":
                gap_at_zero(np.cos(arg))
            val = FUNCTIONS[node.func.id](arg)
        else:
            raise ValueError("函数表达式不在白名单，允许 x、pi、e 及 " + ", ".join(FUNCTIONS))
        gaps[:] |= ~np.isfinite(val)
        return val

    with np.errstate(all="ignore"):
        y = walk(tree).copy()
    for point in breaks:
        if x[0] <= point <= x[-1]:
            gaps[np.searchsorted(x, point)] = True
    y[gaps] = np.nan
    return y


def draw_key(entries, typography):
    rows = []
    x = 0
    for color, label, dashed in entries:
        word = typography.line(label, 27, INK)
        w = word.width + 74
        if w > INNER:
            raise ValueError("图例太长，请精简函数 label")
        if x + w > INNER:
            x = 0
        if not x:
            rows.append(blank(INNER, 45))
        draw = ImageDraw.Draw(rows[-1])
        if dashed:
            for shift in (0, 20, 40):
                draw.line((x + shift, 22, x + shift + 12, 22), fill=color, width=4)
        else:
            draw.line((x, 22, x + 50, 22), fill=color, width=5)
        paste(rows[-1], word, x + 66, (45 - word.height) // 2)
        x += w + 38
    return stack(rows, 3, fill=WHITE)


def place_label(im, label, x, y, boxes, position=None, padding=13):
    w, h = label.width + 12, label.height + 10
    for key in [position] if position else ["ne", "nw", "se", "sw"]:
        left = x + padding if "e" in key else x - padding - w
        top = y + padding if "s" in key else y - padding - h
        right, bottom = left + w, top + h
        if (
            0 <= left < right <= im.width
            and 0 <= top < bottom <= im.height
            and all(right < a or left > c or bottom < b or top > d for a, b, c, d in boxes)
        ):
            boxes.append((left, top, right, bottom))
            ImageDraw.Draw(im).rounded_rectangle((left, top, right - 1, bottom - 1), 6, fill=WHITE)
            paste(im, label, left + 6, top + 5)
            return
    raise LayoutError("标注放不下，请调整范围、position 或缩短文字")


def check_features(cfg, ranges):
    xmin, xmax = cfg["xlim"]
    ymin, ymax = cfg["ylim"]
    for f, (lo, hi) in zip(cfg["functions"], ranges):
        cuts = f.get("breaks", [])
        if len(set(cuts)) != len(cuts) or not all(lo <= t <= hi for t in cuts):
            raise ValueError("断点重复或不在定义域内，请复核")
    for point in [*cfg.get("points", []), *cfg.get("tangents", [])]:
        a, b = point["at"]
        if not (xmin <= a <= xmax and ymin <= b <= ymax):
            raise ValueError("标注点在坐标范围之外")
        matches = []
        for i, (f, (lo, hi)) in enumerate(zip(cfg["functions"], ranges)):
            if not lo <= a <= hi or (a in f.get("breaks", []) and not point.get("open")):
                continue
            y = sample(f["expr"], [a])[0]
            if point.get("open") and not np.isfinite(y):
                eps = (hi - lo) * 1e-7
                near = sample(f["expr"], [max(lo, a - eps), min(hi, a + eps)])
                if not np.any(np.isclose(near, b, rtol=1e-4, atol=1e-5)):
                    continue
            elif not np.isclose(y, b, rtol=1e-4, atol=1e-6):
                continue
            if "slope" in point:
                delta = min((hi - lo) * 1e-5, (a - lo) / 2, (hi - a) / 2)
                if not delta:
                    continue
                left, right = sample(f["expr"], [a - delta, a + delta])
                slopes = np.array([(y - left) / delta, (right - y) / delta])
                if not np.allclose(slopes, point["slope"], rtol=1e-3, atol=1e-3):
                    continue
            matches.append(i)
        if "curves" in point and not set(point["curves"]) <= set(matches):
            raise ValueError(f"交点 {a, b} 不满足指定函数，请 Agent 重新验算")
        if not matches:
            if "slope" in point:
                raise ValueError(f"切点或斜率与函数不符 {a, b}，请 Agent 重新验算")
            import warnings

            warnings.warn(
                f"标注点 {a, b} 不在已绘曲线上，若为辅助点可保留，否则请 Agent 复核", stacklevel=2
            )


def plot(cfg, typography):
    xmin, xmax = interval(cfg["xlim"], "xlim")
    ymin, ymax = interval(cfg["ylim"], "ylim")
    ranges = [interval(f.get("domain", cfg["xlim"]), "domain") for f in cfg["functions"]]
    check_features(cfg, ranges)
    fills = [interval(f["domain"], "shade.domain") for f in cfg.get("shade", [])]
    bounds = [p for ab in ranges + fills for p in ab if xmin <= p <= xmax]
    x = np.unique(np.r_[np.linspace(xmin, xmax, 2801), bounds])
    curves, entries = [], []
    fig = Figure(figsize=(INNER / 120, 540 / 120), dpi=120, facecolor=WHITE)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_axes((0.105, 0.115, 0.848, 0.807))
    ax.set(xlim=(xmin, xmax), ylim=(ymin, ymax))
    ax.xaxis.set_major_locator(MaxNLocator(nbins=7))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.tick_params(colors=MUTED, labelsize=14, length=0, pad=7)
    ax.grid(color="#E1EAF4", linewidth=0.9)
    for spine in ax.spines.values():
        spine.set_color(LINE)
    ax.set_axisbelow(True)
    if cfg.get("axes", True):
        ax.axhline(0, color=MUTED, lw=1.25)
        ax.axvline(0, color=MUTED, lw=1.25)
        ax.text(
            1.018,
            min(0.98, max(0.02, -ymin / (ymax - ymin))),
            "x",
            transform=ax.transAxes,
            color=INK,
            fontsize=18,
            va="center",
            fontstyle="italic",
        )
        ax.text(
            min(0.98, max(0.02, -xmin / (xmax - xmin))),
            1.035,
            "y",
            transform=ax.transAxes,
            color=INK,
            fontsize=18,
            ha="center",
            fontstyle="italic",
        )
    for line in cfg.get("asymptotes", []):
        fn = ax.axvline if "x" in line else ax.axhline
        fn(next(iter(line.values())), color="#6D7992", ls=(0, (3, 4)), lw=1.9, zorder=2.2)
    for i, (f, (lo, hi)) in enumerate(zip(cfg["functions"], ranges)):
        y = sample(f["expr"], x, f.get("breaks", []))
        y[(x < lo) | (x > hi)] = np.nan
        if not np.isfinite(y).any():
            raise ValueError(f"functions[{i}] 在窗口和指定定义域中没有实数值")
        curves.append(y)
        ax.plot(x, y, color=COLORS[i], lw=2.8, zorder=4)
        entries.append((COLORS[i], f.get("label", f["expr"]), False))
    for shade, (lo, hi) in zip(cfg.get("shade", []), fills):
        if any(shade[k] >= len(curves) for k in ("lower", "upper") if k in shade):
            raise ValueError("shade 引用了不存在的函数，序号从 0 开始")
        top = curves[shade["upper"]]
        bot = curves[shade["lower"]] if "lower" in shade else np.zeros_like(x)
        use = (x >= lo) & (x <= hi) & np.isfinite(top) & np.isfinite(bot)
        if lo < xmin or hi > xmax or use.sum() < 2 or not np.all(use[(x >= lo) & (x <= hi)]):
            raise ValueError("阴影区间超出范围、跨断点或函数未定义，请 Agent 验算后分段")
        if "lower" in shade and np.any(top[use] < bot[use] - 1e-8):
            raise ValueError("阴影上界低于下界，请 Agent 复核交点并分段")
        ax.fill_between(x, top, bot, where=use, color="#B9DAFF", alpha=0.8, zorder=1.6)
    if cfg.get("asymptotes"):
        entries.append(("#6D7992", "渐近线", True))
    for t in cfg.get("tangents", []):
        a, b = t["at"]
        ax.plot(x, b + t["slope"] * (x - a), color=ORANGE, linestyle="--", lw=2.0)
        if "label" in t:
            entries.append((ORANGE, t["label"], True))
    points = cfg.get("points", [])
    for p in points:
        a, b = p["at"]
        ax.scatter(
            [a],
            [b],
            s=62,
            c=WHITE if p.get("open") else INK,
            edgecolors=INK,
            linewidths=1.8,
            zorder=6,
            clip_on=False,
        )
    canvas.draw()
    labels = [ax.xaxis.offsetText, ax.yaxis.offsetText]
    for axis, lo, hi in [(ax.xaxis, xmin, xmax), (ax.yaxis, ymin, ymax)]:
        labels.extend(tick.label1 for tick in axis.get_major_ticks() if lo <= tick.get_loc() <= hi)
    for label in labels:
        if label.get_text() and label.get_visible():
            box = label.get_window_extent(canvas.get_renderer())
            if (
                box.x1 >= 0
                and box.x0 <= INNER
                and box.y1 >= 0
                and box.y0 <= 540
                and (box.x0 < 0 or box.x1 > INNER or box.y0 < 0 or box.y1 > 540)
            ):
                raise ValueError("坐标刻度过长，请变换单位或缩小数值范围")
    im = Image.fromarray(np.asarray(canvas.buffer_rgba())).convert("RGB")
    vector_plot(im, fig)
    mark(im, "plot")
    xy = [(round(a), im.height - round(b)) for a, b in (ax.transData.transform(p["at"]) for p in points)]
    occupied = [(a - 8, b - 8, a + 8, b + 8) for a, b in xy]
    for point, (a, b) in zip(points, xy):
        if "label" in point:
            place_label(
                im, typography.line(point["label"], 25, INK, True), a, b, occupied, point.get("position")
            )
    fig.clear()
    return stack([draw_key(entries, typography), im], 6, fill=WHITE)
