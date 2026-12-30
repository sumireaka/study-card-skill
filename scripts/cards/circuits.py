"""Node-based schematics. Only known Schemdraw elements can be instantiated."""

import math
from collections import Counter

from PIL import Image, ImageDraw

from .graphics import BLUE, INK, INNER, ORANGE, fit, paste
from .quality import LayoutError, mark, transform, vector_plot

UNITS = {
    "resistor": {"Ω", "kΩ", "MΩ", "ohm"},
    "capacitor": {"F", "mF", "μF", "uF", "nF", "pF"},
    "inductor": {"H", "mH", "μH", "uH"},
    "voltage": {"V", "mV"},
    "current": {"A", "mA", "μA", "uA"},
}


def part_name(part):
    label = part.get("label", part.get("id", ""))
    if "unit" in part or "value" in part:
        kind = part["kind"]
        if part.get("unit") not in UNITS.get(kind, set()) or "value" not in part:
            raise ValueError(f"{kind} 缺少数值或单位不匹配")
        if part["value"] <= 0 and kind not in {"voltage", "current"}:
            raise ValueError("无源元件数值必须为正")
        return (label + " " if label else "") + f"{part['value']:g} {part['unit']}"
    return label


def validate_nets(cfg, nodes):
    nets = {n: n for n in nodes}

    def merge(mapping, a, b):
        old, new = mapping[a], mapping[b]
        for key in mapping:
            if mapping[key] == old:
                mapping[key] = new

    components = nets.copy()
    ground = cfg.get("ground", [])
    for g in ground[1:]:
        merge(nets, g, ground[0])
        merge(components, g, ground[0])
    for device in cfg.get("devices", []):
        a, b, c = device["pins"].values()
        merge(components, a, b)
        merge(components, a, c)
    parts = {}
    for b in cfg["branches"]:
        part_name(b)
        u, v = b["from"], b["to"]
        merge(components, u, v)
        if b["kind"] == "wire":
            merge(nets, u, v)
        if "id" in b:
            if b["id"] in parts:
                raise ValueError("元件编号重复")
            parts[b["id"]] = (u, v)
    if len(set(components.values())) != 1:
        raise ValueError("电路有不连通的子图，请核对节点或分图")
    for b in cfg["branches"]:
        if b["kind"] != "wire" and nets[b["from"]] == nets[b["to"]]:
            raise ValueError("元件被导线短接，请 Agent 复核拓扑")
    for test in cfg.get("expect", []):
        pair = test["between"]
        if (
            not set(pair) <= nodes.keys()
            or test["part"] not in parts
            or {nets[n] for n in pair} != {nets[n] for n in parts[test["part"]]}
        ):
            raise ValueError(f"实接网络和预期拓扑不符 {test['part']}，请 Agent 核线")
    return nets


def device_elements(cfg, elm):
    types = {
        "opamp": (elm.Opamp, {"minus": "in1", "plus": "in2", "out": "out"}),
        "npn": (elm.BjtNpn, {"base": "base", "collector": "collector", "emitter": "emitter"}),
        "pnp": (elm.BjtPnp, {"base": "base", "collector": "collector", "emitter": "emitter"}),
        "nmos": (elm.NMos, {"drain": "drain", "gate": "gate", "source": "source"}),
        "pmos": (elm.PMos, {"drain": "drain", "gate": "gate", "source": "source"}),
    }
    for device in cfg.get("devices", []):
        symbol, anchors = types[device["kind"]]
        if anchors.keys() != device["pins"].keys():
            raise ValueError("引脚应为 " + ", ".join(anchors))
        element = symbol().right().anchor(next(iter(anchors.values()))).at(tuple(device["at"]))
        yield element, {name: anchors[key] for key, name in device["pins"].items()}


def topology(cfg, terminals=None):
    nodes = {key: tuple(pt) for key, pt in cfg["nodes"].items()}
    for name, xy in (terminals or {}).items():
        if name in nodes:
            raise ValueError(f"器件端子 {name} 已定义")
        nodes[name] = tuple(xy)
    if len(set(nodes.values())) != len(nodes):
        raise ValueError("节点坐标重复，同一接点请使用同一个节点名")
    degree = Counter()
    seen = set()
    for i, b in enumerate(cfg["branches"]):
        u, v, kind = b["from"], b["to"], b["kind"]
        if u not in nodes or v not in nodes or u == v:
            raise ValueError(f"branches[{i}] 需引用两个不同的已定义节点")
        edge = frozenset((u, v))
        if edge in seen:
            raise ValueError("重叠支路，请为并联支路增加节点与导线")
        seen.add(edge)
        if kind == "voltage" and "positive" not in b:
            raise ValueError("电压源必须指定 positive 为 from 或 to")
        if (kind == "switch") != ("closed" in b):
            raise ValueError("仅开关需要明确给出 closed")
        if kind != "wire" and math.dist(nodes[u], nodes[v]) < 1.15:
            raise ValueError(f"branches[{i}] 太短，元件两端距离请至少留 1.15 个单位")
        a, c = nodes[u], nodes[v]
        for k, p in nodes.items():
            if k not in edge and math.isclose(
                math.dist(a, p) + math.dist(p, c), math.dist(a, c), rel_tol=1e-10
            ):
                raise ValueError(f"支路 {u} 到 {v} 经过节点 {k}，请在节点处分段")
        degree.update(edge)
    for key in [*cfg.get("ground", []), *(s["node"] for s in cfg.get("labels", []))]:
        if key not in nodes:
            raise ValueError(f"未定义电路节点 {key}")
    if degree.keys() != nodes.keys():
        raise ValueError("电路中有未使用的节点，请检查连线")
    degree.update((terminals or {}).keys())
    validate_nets(cfg, nodes)
    return nodes, degree


def circuit(cfg, typography):
    try:
        import schemdraw
        import schemdraw.elements as elm
    except ImportError as exc:
        raise ValueError(
            '电路图需 Schemdraw，请在虚拟环境运行 python -m pip install "schemdraw>=0.23"'
        ) from exc
    import numpy as np
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    elements = {
        "resistor": elm.ResistorIEC,
        "capacitor": elm.Capacitor,
        "inductor": elm.Inductor,
        "voltage": elm.SourceV,
        "current": elm.SourceI,
        "switch": elm.Switch,
        "diode": elm.Diode,
        "wire": elm.Line,
    }
    fig = Figure(dpi=100)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    schematic = schemdraw.Drawing(canvas=ax, show=False, color=INK, lw=2.7)
    terminals = {}
    for element, pins in device_elements(cfg, elm):
        symbol = schematic.add(element)
        if len(pins) != 3 or terminals.keys() & pins.keys():
            raise ValueError("每个引脚应单独命名，通过支路连线")
        terminals.update({name: symbol.absanchors[anchor] for name, anchor in pins.items()})
    nodes, degree = topology(cfg, terminals)
    xx, yy = zip(*nodes.values())
    dx, dy = max(xx) - min(xx), max(yy) - min(yy)
    scale = min(140, 700 / max(1, dx), 520 / max(1, dy))
    if scale < 55:
        raise ValueError("电路图跨度过大，请收紧节点间距或拆图")
    annotation_width = max(
        (typography.font(30, True).getlength(part_name(b)) for b in cfg["branches"]), default=0
    )
    margin = 120 + round(min(annotation_width, 400))
    width, height = round(dx * scale) + margin * 2, round(dy * scale) + 350
    fig.set_size_inches(width / 100, height / 100)
    for branch in cfg["branches"]:
        a, b = nodes[branch["from"]], nodes[branch["to"]]
        kind = branch["kind"]
        if kind == "voltage" and branch["positive"] == "from":
            a, b = b, a
        props = {"nc": branch["closed"]} if kind == "switch" else {}
        elem = schematic.add(elements[kind](**props).at(a).to(b))
        if math.dist(elem.start, a) > 1e-5 or math.dist(elem.end, b) > 1e-5:
            raise ValueError(f"{kind} 实际绘制端点与节点不一致")
    for key, count in degree.items():
        if count > 2 or key in cfg.get("ground", []):
            schematic.add(elm.Dot(radius=0.072).at(nodes[key]))
    for key in cfg.get("ground", []):
        schematic.add(elm.Ground().at(nodes[key]))
    schematic.draw(show=False)
    pad = (width / scale - dx) / 2
    ax.set_xlim(min(xx) - pad, max(xx) + pad)
    ax.set_ylim(min(yy) - 175 / scale, min(yy) + (height - 175) / scale)
    canvas.draw()
    im = Image.fromarray(np.asarray(canvas.buffer_rgba())).convert("RGB")
    coords = {
        k: np.array([x, im.height - y])
        for k, (x, y) in ((key, ax.transData.transform(pt)) for key, pt in nodes.items())
    }
    vector_plot(im, fig)
    fig.clear()

    def clear(bounds):
        x0, y0, x1, y1 = bounds
        return (
            0 <= x0 < x1 < im.width
            and 0 <= y0 < y1 < im.height
            and im.crop(bounds).convert("L").getextrema()[0] > 245
        )

    def label(value, centers, color=INK, size=30):
        tag = typography.line(value, size, color, True)
        for x, y in centers:
            x, y = round(x - tag.width / 2), round(y - tag.height / 2)
            if clear((x - 4, y - 4, x + tag.width + 4, y + tag.height + 4)):
                paste(im, tag, x, y)
                return
        raise LayoutError(f"电路标注 {value!r} 与其他内容重叠，请调整节点、side 或标签长度")

    for branch in cfg["branches"]:
        a, b = coords[branch["from"]], coords[branch["to"]]
        mid = (a + b) / 2
        length = np.linalg.norm(b - a)
        direction = (b - a) / length
        normal = np.array([direction[1], -direction[0]])
        if branch.get("side") == "right":
            normal *= -1
        kind = branch["kind"]
        separation = {"wire": 0, "current": 0.5, "voltage": 0.5, "switch": 0.5}.get(kind, 0.26) * scale
        name = part_name(branch)
        if name:
            span = typography.font(30, True).getlength(name)
            offset = 16 + abs(normal[0]) * span / 2 + abs(normal[1]) * 16
            label(name, [mid + normal * (separation + offset + s) for s in (0, 12, 24, 36)])
        if kind != "voltage" and "positive" in branch:
            for port, p in [("from", a), ("to", b)]:
                sign = "+" if branch["positive"] == port else "−"
                label(sign, [mid + (p - mid) * 0.73 + normal * d for d in (27, -27, 45, -45)], ORANGE, 32)
        if "current" in branch:
            spec = branch["current"]
            vec = direction if spec["direction"] == "forward" else -direction
            center = mid - normal * (separation + 25)
            half = min(54, length * 0.28)
            begin, tip = center - vec * half, center + vec * half
            x0, y0 = np.floor(np.minimum(begin, tip) - 10).astype(int)
            x1, y1 = np.ceil(np.maximum(begin, tip) + 10).astype(int)
            if not clear((x0, y0, x1, y1)):
                raise ValueError("电流箭头与元件重叠，请调换 side 或增大节点间距")
            draw = ImageDraw.Draw(im)
            draw.line([tuple(begin), tuple(tip - vec * 8)], fill=BLUE, width=4)
            draw.polygon(
                [tuple(tip), tuple(tip - vec * 18 + normal * 9), tuple(tip - vec * 18 - normal * 9)], BLUE
            )
            if "label" in spec:
                label(spec["label"], [center - normal * d for d in (31, 48, 65, 80)], BLUE, 28)
    for item in cfg.get("labels", []):
        xy = coords[item["node"]]
        positions = [item["position"]] if "position" in item else ("nw", "ne", "se", "sw")
        label(
            item["label"],
            [
                xy + np.array([1 if "e" in pos else -1, 1 if "s" in pos else -1]) * d
                for d in (29, 44, 64)
                for pos in positions
            ],
            BLUE,
            26,
        )
    bounds = im.convert("L").point(lambda p: 255 - p).getbbox()
    if not bounds or min(bounds[0], bounds[1], im.width - bounds[2], im.height - bounds[3]) < 1:
        raise ValueError("电路超出画布，请调整布局")
    x0, y0, x1, y1 = bounds
    box = (max(0, x0 - 6), max(0, y0 - 16), min(im.width, x1 + 6), min(im.height, y1 + 16))
    crop = mark(transform(im.crop(box), im, box), "circuit")
    return fit(crop, INNER, 0.84)
