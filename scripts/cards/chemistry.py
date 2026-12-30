"""Chemical notation from explicit species, and 2-D structures from verified SMILES."""

import io
import re

from PIL import Image, ImageDraw

from .equations import glyph
from .graphics import BLUE, INK, INNER, LINE, blank, fit, paste
from .quality import mark


def molecules(value, typography):
    try:
        from rdkit import Chem, rdBase
        from rdkit.Chem import rdDepictor
        from rdkit.Chem.Draw import rdMolDraw2D
    except ImportError as exc:
        raise ValueError(
            '分子结构需 RDKit，请在虚拟环境运行 python -m pip install "rdkit>=2024.3"'
        ) from exc
    items = value if isinstance(value, list) else [value]
    w = INNER // len(items)
    cells = []
    for entry in items:
        parser = Chem.SmilesParserParams()
        parser.parseName = False
        parser.allowCXSMILES = False
        with rdBase.BlockLogs():
            mol = Chem.MolFromSmiles(entry["smiles"], parser)
        if (
            not mol
            or not 1 <= mol.GetNumAtoms() <= 100
            or any(atom.GetAtomicNum() == 0 for atom in mol.GetAtoms())
        ):
            raise ValueError(f"SMILES 无效、结构未确定或超过 100 个原子 · {entry['smiles'][:70]}")
        rdDepictor.Compute2DCoords(mol)
        h = 284 if mol.GetNumAtoms() <= 12 else 420
        draw = rdMolDraw2D.MolDraw2DCairo(w * 2, h * 2)
        opts = draw.drawOptions()
        opts.padding = 0.1
        opts.bondLineWidth = 6
        opts.maxFontSize = 88
        opts.setAtomPalette({6: (0.07, 0.17, 0.26), 8: (0.77, 0.27, 0.05), 7: (0.07, 0.36, 0.76)})
        draw.DrawMolecule(mol)
        draw.FinishDrawing()
        with Image.open(io.BytesIO(draw.GetDrawingText())) as src:
            img = src.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
        caption = (
            typography.paragraph(entry["label"], 31, w - 20, INK, True, "center")
            if "label" in entry
            else None
        )
        cells.append((img, caption))
    height = max(img.height for img, cap in cells)
    cap_h = max((cap.height + 9 if cap else 0 for _, cap in cells))
    out = blank(INNER, height + cap_h)
    for i, (img, cap) in enumerate(cells):
        paste(out, mark(img, "molecule"), i * w, (height - img.height) // 2)
        if i:
            ImageDraw.Draw(out).line((i * w, 12, i * w, height - 12), fill=LINE, width=2)
        if cap:
            paste(out, cap, i * w + (w - cap.width) // 2, height + 9)
    return out


def species(item):
    formula = item["formula"]
    if not re.fullmatch(r"e|(?:[A-Z][a-z]?|\(|\)(?:[1-9]\d*)?|[1-9]\d*)+", formula):
        raise ValueError(f"无法排版的化学式 {formula!r}，电荷和计量数请单独填写")
    depth = 0
    for c in formula:
        depth += (c == "(") - (c == ")")
        if depth < 0:
            break
    if depth or "()" in formula or re.search(r"\(\d", formula):
        raise ValueError(f"化学式括号或下标错误 {formula}")
    raw = re.sub(r"\d+", lambda m: "_{" + m[0] + "}", formula)
    term = r"\mathrm{" + raw + "}"
    coeff = item.get("coefficient", 1)
    if coeff != 1:
        term = str(coeff) + r"\," + term
    charge = item.get("charge", 0)
    if charge:
        term += "^{" + (str(abs(charge)) if abs(charge) != 1 else "") + ("+" if charge > 0 else "-") + "}"
    if "state" in item:
        term += r"\mathrm{(" + item["state"] + ")}"
    return term


def reaction(cfg, typography):
    left, right = [glyph("+".join(species(t) for t in cfg[side]), 45) for side in ("reactants", "products")]
    tag = typography.line(cfg["condition"], 27, BLUE, True) if "condition" in cfg else None
    span = max(100, tag.width + 22 if tag else 0)
    gap = 18
    baseline = max((tag.height + 30 if tag else 0), left.height // 2, right.height // 2, 22)
    height = baseline + max((left.height + 1) // 2, (right.height + 1) // 2, 22)
    out = blank(left.width + right.width + span + 2 * gap, height, None)
    x0 = left.width + gap
    x1 = x0 + span - 1
    paste(out, left, 0, baseline - left.height // 2)
    paste(out, right, x1 + gap + 1, baseline - right.height // 2)
    if tag:
        paste(out, tag, x0 + (span - tag.width) // 2, baseline - tag.height - 23)
    draw = ImageDraw.Draw(out)
    if cfg.get("reversible"):
        draw.line([(x0, baseline - 6), (x1, baseline - 6), (x1 - 16, baseline - 16)], fill=BLUE, width=3)
        draw.line([(x1, baseline + 6), (x0, baseline + 6), (x0 + 16, baseline + 16)], fill=BLUE, width=3)
    else:
        draw.line((x0, baseline, x1 - 10, baseline), fill=BLUE, width=3)
        draw.polygon([(x1, baseline), (x1 - 20, baseline - 9), (x1 - 20, baseline + 9)], fill=BLUE)
    return fit(out, INNER, 0.76)
