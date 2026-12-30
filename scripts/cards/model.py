"""The checked-in JSON Schema is also the offline runtime type contract."""

import json
import os
import re
import stat
from functools import lru_cache
from pathlib import Path, PureWindowsPath


class CardError(ValueError):
    def __init__(self, path, message):
        self.depth = path.count(".") + path.count("[")
        super().__init__(f"{path} · {message}")


def _unique(pairs):
    out = {}
    for key, val in pairs:
        if key in out:
            raise ValueError(f"JSON 重复字段 {key!r}")
        out[key] = val
    return out


def _nonfinite(s):
    raise ValueError(f"JSON 不允许 {s}")


@lru_cache(maxsize=1)
def schema():
    return json.loads((Path(__file__).resolve().parents[2] / "schema.json").read_text("utf-8"))


TYPES = {
    "array": (list,),
    "object": (dict,),
    "string": (str,),
    "number": (int, float),
    "integer": (int,),
    "boolean": (bool,),
}


def _check(data, spec, path):
    if "$ref" in spec:
        return _check(data, schema()["$defs"][spec["$ref"].split("/")[-1]], path)
    if "oneOf" in spec:
        errors = []
        for option in spec["oneOf"]:
            try:
                _check(data, option, path)
                return
            except CardError as error:
                errors.append(error)
        best = max(errors, key=lambda e: (e.depth, "类型应为" not in str(e)))
        if all("类型应为" in str(e) for e in errors) and best.depth == errors[0].depth:
            raise CardError(path, "类型应为 " + " / ".join(str(e).split("类型应为 ")[-1] for e in errors))
        raise best
    kind = spec["type"]
    if type(data) not in TYPES[kind]:
        raise CardError(path, f"类型应为 {kind}")
    if kind == "object":
        fields = spec.get("properties", {})
        for key in spec.get("required", []):
            if key not in data:
                raise CardError(f"{path}.{key}", "缺少必填字段")
        for key, value in data.items():
            child = fields.get(key, spec["additionalProperties"])
            if not child:
                raise CardError(f"{path}.{key}", "未知字段，可选 " + ", ".join(fields))
            if "propertyNames" in spec:
                _check(key, spec["propertyNames"], path + ".<节点名>")
            _check(value, child, f"{path}.{key}")
        if not spec.get("minProperties", 0) <= len(data) <= spec.get("maxProperties", 10000):
            raise CardError(path, f"字段数应为 {spec['minProperties']} 到 {spec['maxProperties']}")
    elif kind == "array":
        if not spec["minItems"] <= len(data) <= spec["maxItems"]:
            raise CardError(path, f"元素数应为 {spec['minItems']} 到 {spec['maxItems']}")
        for i, elem in enumerate(data):
            _check(elem, spec["items"], f"{path}[{i}]")
    elif kind == "string":
        if "enum" in spec and data not in spec["enum"]:
            raise CardError(path, "应选 " + ", ".join(spec["enum"]))
        if not spec.get("minLength", 0) <= len(data) <= spec.get("maxLength", 4096):
            raise CardError(path, f"字符串长度应为 1 到 {spec['maxLength']}")
        if "pattern" in spec and not re.search(spec["pattern"], data):
            raise CardError(path, "内容为空或格式不符 " + spec["pattern"])
        if re.search(r"[\x00-\x09\x0b-\x1f\ud800-\udfff]", data):
            raise CardError(path, r"非法控制字符。JSON 里的公式反斜杠要写成 \\")
    elif kind in ("integer", "number") and not spec["minimum"] <= data <= spec["maximum"]:
        raise CardError(path, f"数值范围 {spec['minimum']} 到 {spec['maximum']}")


def read_pages(source):
    if source.stat().st_size > 4_000_000:
        raise ValueError("输入超过 4 MB，请分批绘制")
    try:
        data = json.loads(
            source.read_text("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_nonfinite
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 第 {exc.lineno} 行第 {exc.colno} 列 · {exc.msg}") from exc
    except RecursionError as exc:
        raise ValueError("JSON 嵌套过深") from exc
    if isinstance(data, dict) and "pages" in data:
        _check(data, schema()["oneOf"][0], "$")
        return data["pages"]
    pages = data if isinstance(data, list) else [data]
    _check(pages, schema()["$defs"]["pages"], "$.pages")
    return pages


def photo_path(name, base, extra_roots=()):
    win = PureWindowsPath(name)
    tail = name[len(win.drive) :]
    if (
        name.startswith(("\\", "//"))
        or win.drive.startswith("\\")
        or ":" in tail
        or (win.drive and not win.is_absolute())
        or any(
            re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", p.rstrip(" .")) for p in win.parts
        )
    ):
        raise ValueError("photo.path 只接受本地文件，不允许网络、设备或 URI")
    raw = base / name
    if raw.suffix.lower() not in {".jpeg", ".jpg", ".png", ".bmp", ".webp", ".tiff", ".tif"}:
        raise ValueError("photo.path 需指向本地 JPG、PNG、BMP、WebP 或 TIFF")
    path = Path(os.path.abspath(raw))
    root = next((p for p in (base, *extra_roots) if path.is_relative_to(p)), None)
    if root is None or path.as_posix().startswith("//"):
        raise ValueError("photo.path 越界，请将照片放在 JSON 所在目录或明确指定 --photo-root")
    current = root
    for part in path.relative_to(root).parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError as exc:
            raise ValueError(f"照片不存在 {path.name}") from exc
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", None) == getattr(
            stat, "IO_REPARSE_TAG_MOUNT_POINT", -1
        ):
            raise ValueError("photo.path 不允许经由符号链接或目录联接读取")
    if not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError("photo.path 越界或目标不是文件")
    return path
