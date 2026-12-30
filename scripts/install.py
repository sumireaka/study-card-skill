#!/usr/bin/env python3
"""Install into a private venv, test the staged package and switch it into service."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
NAME = "math-solution-image"
RESOURCES = (
    "SKILL.md",
    "README.md",
    "install.ps1",
    "schema.json",
    "requirements.txt",
    "requirements-optional.txt",
    "requirements-pdf.txt",
    "requirements-dev.txt",
    "agents",
    "assets",
    "examples",
    "references",
    "scripts",
    "tests",
)
MANIFEST = ".installed.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_location(path, base):
    if path.resolve() != base / path.name or path.is_symlink():
        raise ValueError(f"目标是链接或超出安装根目录，请检查 {path}")


def stage_source(target, previous, font):
    target.mkdir()
    for name in RESOURCES:
        src = SOURCE / name
        if src.is_dir():
            shutil.copytree(
                src, target / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
            )
        else:
            shutil.copy2(src, target / name)
    manifest = {p.relative_to(target).as_posix(): digest(p) for p in target.rglob("*") if p.is_file()}
    (target / MANIFEST).write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    if previous.exists():
        inventory = previous / MANIFEST
        old = json.loads(inventory.read_text("utf-8")) if inventory.exists() else {}
        for path in previous.rglob("*"):
            rel = path.relative_to(previous)
            if path.is_symlink() or not path.resolve().is_relative_to(previous):
                raise ValueError(f"旧版中有链接，请先检查 {rel}")
            if not path.is_file() or rel.name == MANIFEST or "__pycache__" in rel.parts:
                continue
            name = rel.as_posix()
            custom = name not in manifest and (name not in old or old[name] != digest(path))
            if custom or (name == "agents/openai.yaml" and digest(path) != old.get(name)):
                (target / rel).parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(path, target / rel)
    if font:
        if not font.is_file():
            raise ValueError(f"找不到中文字体 {font}，请使用 -Font 指定本地字体。")
        (target / "font-path.txt").write_text(str(font.resolve()), encoding="utf-8")


def archive(home, target):
    folder = home / "backups"
    folder.mkdir(exist_ok=True)
    check_location(folder, home)
    backup = Path(tempfile.mkdtemp(dir=folder, prefix="cards-"))
    target.rename(backup / NAME)
    print(f"旧版已归档 {backup}")
    return backup


def private_python(env):
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not env.exists():
        venv.EnvBuilder(with_pip=True).create(env)
        (env / ".cards-venv").touch()
    if not (env / "pyvenv.cfg").is_file() or not python.is_file():
        raise ValueError(f"虚拟环境不完整 {env}，请指定另一安装根目录或备份后重建。")
    subprocess.run(
        [
            str(python),
            "-I",
            "-c",
            "import sys, pathlib;sys.exit(0 if sys.prefix!=sys.base_prefix and pathlib.Path(sys.prefix).resolve()==pathlib.Path(sys.argv[1]) else 1)",
            str(env),
        ],
        check=True,
    )
    return str(python)


def install(args):
    home = args.home.resolve()
    skills = home / "skills"
    target = skills / NAME
    env = home / "venvs" / NAME
    for location in (skills, env.parent):
        check_location(location, home)
    check_location(target, skills)
    check_location(env, env.parent)
    if target.exists():
        descriptor = target / "SKILL.md"
        if (
            not descriptor.is_file()
            or f"name: {NAME}" not in descriptor.read_text("utf-8-sig").splitlines()
        ):
            raise ValueError(f"存在非本 Skill 的同名目录，保留原状 {target}")
    if args.uninstall:
        if target.exists():
            backup = archive(home, target)
            if (env / ".cards-venv").exists() and not Path(sys.executable).is_relative_to(env):
                env.rename(backup / "venv")
            elif env.exists():
                print(f"保留在用或非本安装器创建的虚拟环境 {env}")
        print("技能已停用，错题数据与配置已保留。")
        return
    skills.mkdir(exist_ok=True, parents=True)
    python = private_python(env)
    requirements = ["-r", str(SOURCE / "requirements.txt")]
    if args.all or (args.circuit and args.chemistry):
        requirements.extend(["-r", str(SOURCE / "requirements-optional.txt")])
    elif args.circuit:
        requirements.append("schemdraw>=0.23,<1")
    elif args.chemistry:
        requirements.append("rdkit>=2024.3")
    if args.pdf or args.all:
        requirements.extend(["-r", str(SOURCE / "requirements-pdf.txt")])
    subprocess.run(
        [
            python,
            "-I",
            "-m",
            "pip",
            "--isolated",
            "install",
            "--disable-pip-version-check",
            "--no-input",
            *requirements,
        ],
        check=True,
    )
    subprocess.run([python, "-I", "-m", "pip", "check"], check=True)
    with tempfile.TemporaryDirectory(dir=home, prefix=".install-cards-") as work:
        staged = Path(work) / NAME
        stage_source(staged, target, args.font)
        checks = ["01-linear"]
        if args.circuit or args.all:
            checks.append("06-circuit")
        if args.chemistry or args.all:
            checks.append("07-molecules")
        if args.pdf or args.all:
            subprocess.run([python, "-I", "-c", "import reportlab, pypdf, pypdfium2"], check=True)
        for example in checks:
            output = Path(work) / example
            subprocess.run(
                [
                    python,
                    "-E",
                    "-s",
                    "-B",
                    "-X",
                    "utf8",
                    str(staged / "scripts/render.py"),
                    str(staged / f"examples/{example}.json"),
                    "--out-dir",
                    str(output),
                ],
                check=True,
            )
        preview = home / "previews" / NAME
        preview.mkdir(parents=True, exist_ok=True)
        os.replace(Path(work) / checks[0] / "solution-01.png", preview / "install-test.png")
        same = target.is_dir() and all(
            (target / p.relative_to(staged)).is_file()
            and digest(target / p.relative_to(staged)) == digest(p)
            for p in staged.rglob("*")
            if p.is_file()
        )
        if not same:
            backup = archive(home, target) if target.exists() else None
            try:
                staged.rename(target)
            except OSError:
                if backup and not target.exists():
                    (backup / NAME).rename(target)
                raise
    print(f"Skill    {target}\nPython   {python}\nPNG      {preview / 'install-test.png'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home() / ".codex")
    parser.add_argument("--font", type=Path)
    for flag in ("circuit", "chemistry", "pdf", "all"):
        parser.add_argument("--" + flag, action="store_true")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--upgrade", action="store_true", help="Refresh the local package from this source"
    )
    actions.add_argument("--uninstall", action="store_true", help="Move the installed copy outside skills")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        parser.error("请使用 Python 3.10 或更高版本，推荐 3.12")
    try:
        install(args)
    except subprocess.CalledProcessError as exc:
        phase = (
            "安装依赖失败，请检查包源、网络和 Python 版本"
            if "pip" in exc.cmd
            else "示例或虚拟环境校验失败，请检查上方错误和中文字体，可用 -Font 指定"
        )
        parser.error(f"{phase}，退出码 {exc.returncode}")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
