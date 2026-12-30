"""Render all shipped inputs into a browsable set of PNGs."""

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from render import render_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path("gallery"))
    destination = parser.parse_args().out_dir.resolve()
    destination.mkdir(exist_ok=True, parents=True)
    sources = [*sorted((ROOT / "examples").rglob("*.json")), ROOT / "assets" / "example.json"]
    total = 0
    with tempfile.TemporaryDirectory(dir=destination) as work:
        for source in sources:
            outputs = render_file(source, work)
            for i, (file, (w, h)) in enumerate(outputs, 1):
                suffix = f"-{i}" if len(outputs) > 1 else ""
                path = destination / f"{source.stem}{suffix}.png"
                file.replace(path)
                print(f"{path.name}  {w}x{h}")
                total += 1
    print(f"Rendered {len(sources)} inputs, {total} PNGs")


if __name__ == "__main__":
    main()
