#!/usr/bin/env python3
"""Offline, deterministic mobile solution-card renderer from UTF-8 JSON."""

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path


def make_renderer(source, font=None, width=1080, photo_roots=()):
    if not 720 <= width <= 1800:
        raise ValueError("--width 需在 720 到 1800 之间")
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "math-solution-image-mpl"))
    try:
        import matplotlib

        matplotlib.use("Agg")
        matplotlib.rcParams["text.usetex"] = False
        from cards.layout import Renderer
    except ImportError as exc:
        raise ValueError(
            f"缺少基础库 {exc}。请在虚拟环境运行 python -m pip install Pillow matplotlib"
        ) from exc
    return Renderer(source, font, width, [Path(p).resolve() for p in photo_roots])


def render_file(source, out_dir, *, font=None, width=1080, photo_roots=(), report=False):
    from cards.model import read_pages

    return render_pages(
        read_pages(Path(source).resolve()),
        Path(source).resolve(),
        out_dir,
        font=font,
        width=width,
        photo_roots=photo_roots,
        report=report,
    )


def render_pages(pages, source, out_dir, *, font=None, width=1080, photo_roots=(), report=False):
    renderer = make_renderer(source, font, width, photo_roots)
    audits = []
    destination = Path(out_dir).resolve()
    destination.mkdir(exist_ok=True, parents=True)
    outputs = []
    with tempfile.TemporaryDirectory(dir=destination, prefix=".cards-") as temp:
        for index, page in enumerate(pages):
            try:
                for im in renderer.render(page):
                    target = destination / f"solution-{len(outputs) + 1:02d}.png"
                    if target.is_symlink() or (target.exists() and not target.is_file()):
                        raise ValueError(f"拒绝写入链接或非文件 {target}")
                    im.save(Path(temp) / target.name, optimize=False, compress_level=3)
                    audits.append({"problem": index + 1, "file": target.name, **im.info["audit"]})
                    outputs.append((target, im.size))
            except (ValueError, RuntimeError, OSError) as exc:
                raise ValueError(f"pages[{index}].{exc}") from exc
        if report:
            details = {
                "layout": "passed",
                "math": "requires_agent_verification",
                "graphics": "structural_and_sample_checks_only",
                "pages": audits,
            }
            (Path(temp) / "quality.json").write_text(
                json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        for target, _ in outputs:
            os.replace(Path(temp) / target.name, target)
        if report:
            os.replace(Path(temp) / "quality.json", destination / "quality.json")
    return outputs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out-dir", type=Path, default=Path("math-images"))
    ap.add_argument("--font", type=Path, help="CJK TTF/TTC/OTF file")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument(
        "--photo-root",
        type=Path,
        action="append",
        default=[],
        help="Additional trusted local photo directory (repeatable)",
    )
    ap.add_argument(
        "--report", action="store_true", help="Write quality.json including measured ink bounds"
    )
    args = ap.parse_args()
    start = time.perf_counter()
    outputs = render_file(
        args.input,
        args.out_dir,
        font=args.font,
        width=args.width,
        photo_roots=args.photo_root,
        report=args.report,
    )
    for target, (w, h) in outputs:
        print(f"{target} | {w}x{h}")
    print(f"Rendered {len(outputs)} page(s) in {time.perf_counter() - start:.2f}s", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, OverflowError, ImportError) as exc:
        print(f"Render failed: {exc}", file=sys.stderr)
        sys.exit(1)
