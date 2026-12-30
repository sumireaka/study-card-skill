"""Measure complete local rendering calls, excluding any Agent work."""

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from render import render_file


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs", type=int, default=5)
    args = cli.parse_args()
    if not 1 <= args.runs <= 100:
        cli.error("runs must be between 1 and 100")
    example = ROOT / "examples" / "01-linear.json"
    print(platform.platform(), platform.python_version(), platform.machine())
    for dep in ["Pillow", "matplotlib", "numpy"]:
        print(dep, version(dep))
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        out = temp / "out"
        batch = temp / "four.json"
        sources = sorted((ROOT / "examples").glob("0[1-4]-*.json"))
        batch.write_text(json.dumps([json.loads(p.read_text("utf-8")) for p in sources]), "utf-8")
        common = temp / "common-mpl"
        os.environ["MPLCONFIGDIR"] = str(common)

        def process(source, cache):
            cmd = [
                sys.executable,
                "-X",
                "utf8",
                str(ROOT / "scripts" / "render.py"),
                str(source),
                "--out-dir",
                str(out),
            ]
            run = subprocess.run(
                cmd, check=False, capture_output=True, env={**os.environ, "MPLCONFIGDIR": str(cache)}
            )
            if run.returncode:
                raise RuntimeError(run.stderr.decode("utf-8"))
            return run.stdout.count(b".png |")

        def measure(name, fn, count):
            times = []
            for i in range(args.runs):
                start = time.perf_counter()
                n = fn(i)
                times.append(time.perf_counter() - start)
                if n != count:
                    raise RuntimeError(f"expected {count} cards, got {n}")
            print(
                f"{name}  median={statistics.median(times):.3f}s  runs=",
                " ".join(f"{n:.3f}" for n in times),
                flush=True,
            )

        measure("cold_empty_mpl_1", lambda i: process(example, temp / f"cold-{i}"), 1)
        process(example, common)
        measure("new_process_cached_mpl_1", lambda i: process(example, common), 1)
        measure("new_process_cached_mpl_4", lambda i: process(batch, common), 4)
        render_file(example, out)
        measure("warm_same_process_1", lambda i: len(render_file(example, out)), 1)
        render_file(batch, out)
        measure("warm_same_process_4", lambda i: len(render_file(batch, out)), 4)


if __name__ == "__main__":
    main()
