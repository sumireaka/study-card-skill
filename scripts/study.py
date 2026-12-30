"""Local review cards and A4 export."""

import argparse
import json
import os
import sys
from pathlib import Path

from cards.model import read_pages
from cards.notebook import add, make_item, mark, select


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="action", required=True)
    for action in ("add", "list", "review", "mark", "pdf"):
        p = subs.add_parser(action)
        p.add_argument(
            "--book",
            type=Path,
            default=Path(
                os.environ.get("MATH_CARDS_BOOK", Path.home() / ".math-solution-image" / "notebook")
            ),
        )
        if action == "mark":
            p.add_argument("key")
            p.add_argument("--mastery", type=int, choices=range(4), required=True)
            continue
        if action in ("add", "pdf"):
            p.add_argument("source", type=Path, **({"nargs": "?"} if action == "pdf" else {}))
            p.add_argument("--font", type=Path)
        if action != "add":
            p.add_argument("--id", dest="ids", action="append", default=[])
            p.add_argument("--unmastered", action="store_true")
        p.add_argument("--subject")
        p.add_argument("--chapter")
        p.add_argument("--type", dest="kind")
        p.add_argument("--date", dest="when")
        p.add_argument("--tag", dest="tags", action="append", default=[])
        if action == "pdf":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--order", choices=("paired", "test"), default="paired")
            p.add_argument("--duplex", action="store_true")
            p.add_argument("--title", default="错题复习册")
    args = cli.parse_args()
    book = args.book.expanduser().resolve()
    if args.action == "mark":
        item = select(book, ids=[args.key])[0]
        mark(item, args.mastery)
        print(json.dumps(item.meta, ensure_ascii=False))
        return
    filters = {k: getattr(args, k) for k in ("subject", "chapter", "kind", "tags", "when")}
    if getattr(args, "source", None):
        if getattr(args, "ids", None) or getattr(args, "unmastered", False):
            cli.error("直接导出 JSON 与错题库筛选不能混用")
        path = args.source.resolve()
        items = [make_item(page, path, **filters) for page in read_pages(path)]
    else:
        items = select(book, **filters, ids=args.ids, unmastered=args.unmastered)
    if args.action == "add":
        for item in items:
            key, new = add(book, item, args.font)
            print(key, "已保存" if new else "已存在，保留原记录", book / key)
    elif args.action == "list":
        print(json.dumps([{"id": x.folder.name, **x.meta} for x in items], ensure_ascii=False, indent=2))
    elif not items:
        cli.error("无符合条件的题目")
    elif args.action == "review":
        for face in ("front", "back"):
            for i, item in enumerate(items, 1):
                for path in sorted((item.folder / face).glob("solution-*.png")):
                    print(f"{face} {i:02d} {item.folder.name} {path}")
    elif args.action == "pdf":
        from cards.booklet import export

        export(items, args.out, args.order, args.duplex, args.title, args.font)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        print(f"操作失败 · {exc}", file=sys.stderr)
        sys.exit(1)
