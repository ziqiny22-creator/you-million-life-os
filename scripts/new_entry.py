"""Create a local-only draft in Beijing time. No publication or index change."""
import argparse
from datetime import datetime, timedelta, timezone
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TITLES = {"idea": "灵感标题", "decision": "决策标题", "project": "项目名称", "review": "一周/一月复盘"}


def main():
    parser = argparse.ArgumentParser(description="在 local_vault/drafts 下新建私人草稿")
    parser.add_argument("kind", choices=TITLES)
    parser.add_argument("title")
    args = parser.parse_args()
    title = " ".join(args.title.split())
    slug = re.sub(r'[\\/:*?"<>|\s]+', "-", title).strip("-. ")[:48]
    if not slug:
        parser.error("请提供有效标题")
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d")
    content = (ROOT / "templates" / f"{args.kind}.md").read_text("utf-8")
    folder = ROOT / "local_vault" / "drafts"
    if folder.resolve() != folder:
        parser.error("请使用真实的本地草稿目录")
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(1, 1000):
        stamp = f"{today}-{number:02d}"
        path = folder / f"{args.kind.upper()}-{stamp}-{slug}.md"
        try:
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(content.replace("YYYYMMDD-01", stamp).replace(TITLES[args.kind], title, 1))
        except FileExistsError:
            continue
        print("已创建本地草稿", path.relative_to(ROOT))
        return
    raise SystemExit("同名草稿过多")


if __name__ == "__main__":
    main()
