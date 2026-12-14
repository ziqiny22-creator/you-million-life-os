"""Build the current brief and portable Markdown. Only include named topics."""
import argparse
import posixpath
import re
from urllib.parse import unquote, urlsplit

from archive import ROOT, load, require, source, value

LINK = re.compile(r"\]\(([^)\s]+)\)")
BRIEF = "当前状态.md"


def rebase(text, topic, anchors):
    """A link in a topic must still resolve when read from the root."""
    def adjust(match):
        dest = match[1]
        if urlsplit(dest).scheme:
            return match[0]
        name, sep, fragment = dest.partition("#")
        target = posixpath.normpath(posixpath.join(posixpath.dirname(topic), name)) if name else topic
        if not sep and target in anchors:
            return "](#" + anchors[target] + ")"
        return "](" + target + sep + fragment + ")"
    return LINK.sub(adjust, text)


def render(info, facts):
    public = info["edition"] == "public"
    master = "单文件阅读版.md" if public else "个人完整档案_单文件阅读版.md"
    require(info["master"] == master, "Invalid output for edition")
    kind = "公开版" if public else "本地完整版 · 请勿公开"
    stamp = f"{kind} · v{info['project_version']} · {info['snapshot_date']}（北京时间）"
    brief = ["# 尤百万 · 当前状态", "", "> " + stamp, "",
             "日期表示各条信息的最后依据。较早的目标和安排需要结合后来的实际结果阅读。",
             "标记含义为 [U] 本人陈述、[D] 文件记录、[H] 待确认、[A] 建议或分析。"]
    for group in info["focus"]:
        brief.extend(["", f"## [{group['label']}]({group['topic']})", ""])
        for key in group["ids"]:
            row = facts[key]
            brief.append(f"- {row['as_of']} [{row['evidence']}] {value(row)}（`{key}`）")
        if group.get("unknown"):
            brief.append("- [H] " + group["unknown"])
    content = "\n".join(brief[4:])
    brief.extend(["", "[阅读指南](README.md) · [下次补什么](08_持续更新/未来行动与风险清单.md)"])
    anchors = {name: f"topic-{i:02d}" for i, name in enumerate(info["topics"], 1)}
    anchors[BRIEF] = "current"
    contents = ["[当前状态](#current)"] + [
        f"[{name.split('/')[-1][:-3]}](#{anchors[name]})" for name in info["topics"]
    ]
    parts = ["# 尤百万人生档案 · 单文件阅读版", "> " + stamp,
             "先读当前状态，再按需查阅各主题。更新请修改来源文件并重建本页。",
             " · ".join(contents), '<a id="current"></a>', "## 当前状态",
             rebase(content.replace("\n## ", "\n### "), BRIEF, anchors)]
    for name in info["topics"]:
        text = source(name).read_text("utf-8").strip()
        parts.extend(["---", f'<!-- 来源：{name} -->\n<a id="{anchors[name]}"></a>',
                      rebase(text, name, anchors)])
    return {BRIEF: "\n".join(brief) + "\n", master: "\n\n".join(parts) + "\n"}


def check_links(outputs):
    files = {p.relative_to(ROOT).as_posix(): p.read_text("utf-8")
             for pattern in ("*.md", "[0-9][0-9]_*/**/*.md", "templates/*.md")
             for p in ROOT.glob(pattern) if p.is_file() and not p.is_symlink()}
    files.update(outputs)
    for name, text in files.items():
        for m in LINK.finditer(text):
            dest = urlsplit(m[1])
            if dest.scheme in ("https", "http", "mailto"):
                continue
            require(not dest.scheme and not dest.netloc, f"Unexpected URL in {name}")
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(dest.path))) if dest.path else name
            if target in outputs and dest.fragment:
                require(f'id="{dest.fragment}"' in outputs[target], f"Missing anchor in {name}")
            if target not in outputs:
                source(target)


def main():
    parser = argparse.ArgumentParser(description="重建当前状态和单文件阅读版")
    parser.add_argument("--check", action="store_true", help="只检查，不写入")
    args = parser.parse_args()
    info, facts, events = load()
    outputs = render(info, facts)
    check_links(outputs)
    stale = []
    for name, text in outputs.items():
        path = ROOT / name
        require(not path.is_symlink() and path.resolve() == path, f"Unsafe output: {name}")
        if path.exists() and path.read_text("utf-8") == text:
            continue
        if args.check:
            stale.append(name)
        else:
            path.write_bytes(text.encode("utf-8"))
    require(not stale, "请重建 " + "、".join(stale))
    print(f"{info['edition']} v{info['project_version']} | {len(facts)} facts | "
          f"{len(events)} events | {len(info['topics'])} topics | OK")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(f"检查未通过 · {error}") from None
