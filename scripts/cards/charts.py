from .quality import LayoutError, mark, vector_plot


def figure(h):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(9, h), dpi=108)
    FigureCanvasAgg(fig)
    return fig


def raster(fig, kind):
    import numpy as np
    from PIL import Image

    fig.canvas.draw()
    im = Image.fromarray(np.asarray(fig.canvas.buffer_rgba())).convert("RGB")
    for ax in fig.axes:
        labels = list(ax.texts)
        if ax.axison:
            for axis in (ax.xaxis, ax.yaxis):
                low, high = sorted(axis.get_view_interval())
                labels.extend(t.label1 for t in axis.get_major_ticks() if low <= t.get_loc() <= high)
                labels.append(axis.label)
        boxes = []
        for label in labels:
            if not label.get_visible() or not label.get_text():
                continue
            box = label.get_window_extent()
            if (
                not fig.bbox.contains(*box.min)
                or not fig.bbox.contains(*box.max)
                or any(box.overlaps(b) for b in boxes)
            ):
                raise LayoutError(f"{kind} 标注 {label.get_text()} 拥挤，请缩短标签或简化时间轴")
            boxes.append(box)
    vector_plot(im, fig)
    fig.clear()
    return mark(im, kind)
