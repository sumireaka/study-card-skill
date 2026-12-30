"""One ordered netlist drives the diagram, truth table and timing traces."""

from itertools import product

from .charts import figure, raster
from .equations import formula
from .graphics import BLUE, INK, INNER, MUTED, ORANGE, TINT
from .insets import table


def bits(values):
    return int("".join(map(str, values)), 2)


def gate(g, x):
    op = g["op"]
    if op == "mux":
        n = {3: 1, 6: 2}[len(x)]
        return x[n + bits(x[:n])]
    if op == "decode":
        return int(bits(x) == g["code"])
    if op in ("buf", "not"):
        return x[0] ^ int(op == "not")
    if op in ("xor", "xnor"):
        return (sum(x) % 2) ^ int(op == "xnor")
    y = all(x) if op in ("and", "nand") else any(x)
    return int(y) ^ int(op in ("nand", "nor"))


def evaluate(cfg, values):
    nets = dict(zip(cfg["inputs"], values))
    for g in cfg["gates"]:
        nets[g["out"]] = gate(g, [nets[k] for k in g["in"]])
    return tuple(nets[k] for k in cfg["outputs"])


def verify(expected, actual):
    for signal, want in expected.items():
        if signal not in actual or want != "".join(map(str, actual[signal])):
            raise ValueError(f"{signal} 与预期不符，请 Agent 复核逻辑、位序与采样时刻")


def validate(c):
    inputs, outputs = c["inputs"], c["outputs"]
    if len(set(inputs + outputs)) != len(inputs + outputs) or len(set(c["views"])) != len(c["views"]):
        raise ValueError("端口或视图重复")
    if ("gates" in c) == ("state" in c):
        raise ValueError("请选择 gates 或 state")
    if {"inputs", "wave"} & set(c["views"]) and "timing" not in c:
        raise ValueError("波形需要 timing")
    if "state" in c:
        s = c["state"]
        kind = s["kind"]
        data = s.get("data", [])
        size = {"dff": 1, "tff": 1, "jkff": 2, "counter": 0}[kind]
        if len(data) != size or len(inputs) != size + 1 or set([*data, s["clock"]]) != set(inputs):
            raise ValueError("核对触发器的数据、时钟端口")
        if (
            (kind == "counter") != ("modulus" in s)
            or s["initial"] >= s.get("modulus", 2)
            or len(outputs) != (s.get("modulus", 2) - 1).bit_length()
        ):
            raise ValueError("模数、初值或输出位数不正确")
        if "expect" in c or set(c["views"]) - {"wave", "inputs", "diagram"}:
            raise ValueError("时序器件使用 diagram、wave 和 timing.expected")
        return {}
    nets = set(inputs)
    for g in c["gates"]:
        op = g["op"]
        n = len(g["in"])
        if not set(g["in"]) <= nets or g["out"] in nets:
            raise ValueError("门需按信号依赖排序，检查悬空、反馈或重复驱动")
        if n not in {"mux": (3, 6), "decode": range(1, 5), "not": [1], "buf": [1]}.get(op, range(2, 11)):
            raise ValueError(f"{op} 输入数量错误")
        if (op == "decode") != ("code" in g) or g.get("code", 0) >= 2**n:
            raise ValueError("译码器需要范围内的 code")
        nets.add(g["out"])
    if not set(outputs) <= nets:
        raise ValueError("输出未驱动")
    truth = {x: evaluate(c, x) for x in product((0, 1), repeat=len(inputs))}
    verify(c.get("expect", {}), dict(zip(outputs, zip(*truth.values()))))
    return truth


def traces(c):
    t = c["timing"]
    times = t["times"]
    names = c["inputs"]
    sig = t["signals"]
    if times[0] != 0 or any(a >= b for a, b in zip(times, times[1:] + [t["end"]])):
        raise ValueError("时间轴需从零严格递增，end 在最后一次采样之后")
    if set(sig) != set(names) or any(len(x) != len(times) for x in sig.values()):
        raise ValueError("每个输入每个时刻均需指定 0 或 1")
    s = c.get("state")
    q = s["initial"] if s else 0
    rows = []
    edges = []
    for i, now in enumerate(times):
        if not s:
            rows.append(evaluate(c, [int(sig[k][i]) for k in names]))
            continue
        clock = sig[s["clock"]]
        if i and clock[i] != clock[i - 1] and (clock[i] == "1") == (s["edge"] == "rising"):
            edges.append(now)
            data = s.get("data", [])
            if any(sig[k][i] != sig[k][i - 1] for k in data):
                raise ValueError("有效沿与数据同时变化，采样值不确定")
            x = [int(sig[k][i]) for k in data]
            if s["kind"] == "dff":
                q = x[0]
            elif s["kind"] == "tff":
                q ^= x[0]
            elif s["kind"] == "jkff":
                q = 1 - x[1] if q else x[0]
            else:
                q = (q + 1) % s["modulus"]
        rows.append(tuple(map(int, format(q, f"0{len(c['outputs'])}b"))))
    outputs = dict(zip(c["outputs"], zip(*rows)))
    verify(t.get("expected", {}), outputs)
    return outputs, edges


def wave(c, result):
    t = c["timing"]
    times = t["times"]
    delay = t.get("delay", 0)
    end = t["end"]
    outputs, edges = result
    series = [(k, times, list(map(int, t["signals"][k])), MUTED) for k in c["inputs"]]
    for name, y in outputs.items():
        series.append((name, times, y, BLUE))
        if delay:
            shifted = [0] + [a + delay for a in times[1:]]
            if any(a >= end and y[i] != y[i - 1] for i, a in enumerate(shifted) if i):
                raise ValueError("延迟跳变超出时间轴，请延长 end")
            series.append((name + "+d", [a for a in shifted if a < end], y, ORANGE))
    if len(series) > 12:
        raise ValueError("波形请拆成不超过 12 路")
    fig = figure(0.85 + len(series) * 0.86)
    ax = fig.add_axes([0.19, 0.63 / fig.get_figheight(), 0.77, 1 - 0.8 / fig.get_figheight()])
    for t0 in edges:
        ax.axvline(t0, color=BLUE, ls="--", alpha=0.5)
    for j, (label, ts, y, col) in enumerate(reversed(series)):
        base = 1.7 * j
        ax.text(
            -0.065,
            base + 0.5,
            label,
            color=col,
            ha="right",
            va="center",
            transform=ax.get_yaxis_transform(),
            fontsize=14,
        )
        vals = [base + v for v in y[: len(ts)]]
        ax.step([*ts, end], vals + [vals[-1]], where="post", color=col, lw=2.6)
    ticks = [j * 1.7 + k for j in range(len(series)) for k in [0, 1]]
    ax.set_yticks(ticks, ["0", "1"] * len(series))
    ax.set(xlim=(0, end), ylim=(-0.25, ticks[-1] + 0.25), xlabel="t (" + t["unit"] + ")")
    if len(times) <= 10:
        ax.set_xticks(times + [end])
    ax.grid(axis="x", alpha=0.16)
    return raster(fig, "wave")


def diagram(inputs, outputs, title):
    from matplotlib.patches import FancyBboxPatch

    n = max(len(inputs), len(outputs))
    fig = figure(0.52 * max(2, n) + 0.48)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 10), ylim=(0, 1))
    ax.axis("off")
    ax.add_patch(
        FancyBboxPatch(
            (3.25, 0.08),
            3.5,
            0.84,
            boxstyle="round,pad=0.01,rounding_size=0.04",
            facecolor=TINT,
            edgecolor=BLUE,
            lw=2,
        )
    )
    ax.text(5, 0.5, title, color=INK, fontsize=16, weight="bold", ha="center", va="center")
    for ports, x, dx, ha in [(inputs, 3.25, -1, "right"), (outputs, 6.75, 1, "left")]:
        for i, p in enumerate(ports):
            y = 0.89 - 0.78 * (i + 0.5) / len(ports)
            ax.plot([x, x + dx], [y, y], lw=2, color=INK, marker="o", markevery=[1], ms=5)
            ax.text(x + dx * 1.14, y, p, ha=ha, va="center", color=BLUE, fontsize=15)
    return raster(fig, "logic")


def expression(g):
    op = g["op"]
    x = [r"\mathrm{" + k + "}" for k in g["in"]]
    if op == "decode":
        val = r"\cdot ".join(
            a if bit == "1" else r"\overline{" + a + "}"
            for a, bit in zip(x, format(g["code"], f"0{len(x)}b"))
        )
    elif op == "mux":
        val = r"\mathrm{MUX}(" + ",".join(x) + ")"
    else:
        sep = {"xor": r"\oplus ", "xnor": r"\oplus ", "or": "+", "nor": "+"}.get(op, r"\cdot ")
        val = sep.join(x)
        if op in {"not", "nand", "nor", "xnor"}:
            val = r"\overline{" + val + "}"
    return r"\mathrm{" + g["out"] + "}=" + val


def render_logic(c, t):
    truth = validate(c)
    result = traces(c) if "timing" in c else None
    inputs, outputs = c["inputs"], c["outputs"]
    s = c.get("state")

    def note(text):
        return t.paragraph(text, 30, INNER, MUTED)

    for view in c["views"]:
        if view == "diagram":
            if s:
                ports = [*s.get("data", []), s["clock"] + (" ↑" if s["edge"] == "rising" else " ↓")]
                yield diagram(
                    ports,
                    outputs,
                    s["kind"].upper() + (" / " + str(s["modulus"]) if "modulus" in s else ""),
                )
            else:
                if len(c["gates"]) > 1:
                    yield note("同名端口相连，信号从左向右传递。")
                for g in c["gates"]:
                    title = g["op"].upper()
                    if "code" in g:
                        title += " " + format(g["code"], f"0{len(g['in'])}b")
                    yield diagram(g["in"], [g["out"]], title)
        elif view == "expression":
            for g in c["gates"]:
                yield formula(expression(g))
        elif view == "table":
            yield from table(dict(headers=inputs + outputs, rows=[[*x, *y] for x, y in truth.items()]), t)
        elif view == "kmap":
            if not 2 <= len(inputs) <= 4:
                raise ValueError("卡诺图支持 2 至 4 个变量")
            n = len(inputs) // 2

            def gray(size):
                return ["0", "1"] if size == 1 else ["00", "01", "11", "10"]

            cols = gray(len(inputs) - n)
            for i, y in enumerate(outputs):
                yield note(f"{y} 的卡诺图　行、列按格雷码排列")
                yield from table(
                    dict(
                        headers=["".join(inputs[:n]) + " / " + "".join(inputs[n:]), *cols],
                        rows=[[r, *[truth[tuple(map(int, r + a))][i] for a in cols]] for r in gray(n)],
                    ),
                    t,
                )
        elif view == "inputs":
            yield wave(c, ({}, []))
        elif view == "wave":
            info = (
                ("上升沿" if s["edge"] == "rising" else "下降沿") + "采样，虚线标出有效沿。"
                if s
                else "组合逻辑随输入更新。"
            )
            if c["timing"].get("delay"):
                info += (
                    f"蓝色为理想输出，橙色按固定延迟 {c['timing']['delay']} {c['timing']['unit']} 平移。"
                )
            yield note(info)
            yield wave(c, result)
