"""Unloaded first-order low-pass models with a zero initial condition."""

from math import pi

from .charts import figure, raster
from .graphics import BLUE, INK, INNER, MUTED, ORANGE


def constants(cfg):
    r = cfg["R"]
    if cfg["model"] == "RC" and "C" in cfg and "L" not in cfg:
        tau = r * cfg["C"]
    elif cfg["model"] == "RL" and "L" in cfg and "C" not in cfg:
        tau = cfg["L"] / r
    else:
        raise ValueError("RC 需电容 C（F），RL 需电感 L（H），只填对应参数")
    return tau, 1 / (2 * pi * tau)


def response(cfg, t):
    import numpy as np

    tau, fc = constants(cfg)
    v = cfg["volts"]
    output = "电容" if cfg["model"] == "RC" else "电阻"
    yield t.paragraph(
        f"理想串联 {cfg['model']}，初始储能为零，{output}两端空载取样。τ ≈ {tau:.4g} s，截止频率约 {fc:.4g} Hz。",
        30,
        INNER,
        MUTED,
    )
    for view in cfg["views"]:
        fig = figure(3.55)
        ax = fig.add_axes([0.135, 0.21, 0.82, 0.72])
        if view == "step":
            x = np.linspace(0, 5, 351)
            ax.step([-0.4, 0, 5], [0, v, v], where="post", color=ORANGE, label="Input", lw=2.6)
            ax.plot(np.r_[-0.4, x], np.r_[0, -v * np.expm1(-x)], color=BLUE, label="Output", lw=3)
            ax.set(xlabel=r"$t / \tau$", ylabel="Voltage (V)", xlim=(-0.4, 5))
            ax.scatter(1, v * (1 - np.exp(-1)), color=INK, zorder=4)
            ax.legend(loc="lower right", fontsize=14)
        else:
            f = np.geomspace(0.01, 100, 401)
            ax.semilogx(f, -10 * np.log10(1 + f * f), lw=3, color=BLUE)
            ax.scatter(1, -10 * np.log10(2), color=ORANGE, zorder=4)
            ax.axvline(1, color=ORANGE, ls="--", lw=1.5)
            ax.set(xlabel=r"$f / f_c$", ylabel="Gain (dB)", xlim=(0.01, 100))
        ax.grid(alpha=0.22)
        ax.tick_params(labelsize=13)
        ax.xaxis.label.set_size(14)
        ax.yaxis.label.set_size(14)
        yield raster(fig, "response")
