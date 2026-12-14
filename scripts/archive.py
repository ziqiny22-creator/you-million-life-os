"""Load the snapshot and search facts and events without contacting any service."""
import argparse
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def date(value):
    """Old records may have only a year or a month. Keep that precision."""
    suffix = {4: "-01-01", 7: "-01", 10: ""}.get(len(value))
    require(suffix is not None, f"Invalid date: {value}")
    return dt.date.fromisoformat(value + suffix)


def source(name):
    path = ROOT / name
    require(path.resolve().is_relative_to(ROOT) and path.is_file()
            and path.relative_to(ROOT).as_posix() == name
            and not set(path.parts).intersection({"local_vault", ".git", ".."}),
            f"Missing or unsafe source: {name}")
    return path


def value(row):
    item = row["value"]
    return "、".join(map(str, item)) if isinstance(item, list) else str(item)


def load():
    manifest = json.loads(source("MANIFEST.json").read_text("utf-8"))
    data = json.loads(source("data/facts.json").read_text("utf-8"))
    events = [json.loads(line) for line in
              source("data/events.jsonl").read_text("utf-8").splitlines()]
    public = manifest["edition"] == "public"
    require(manifest["edition"] in {"public", "private"}, "Unknown edition")
    require(re.fullmatch(r"\d+\.\d+\.\d+", manifest["project_version"]), "Bad version")
    require(data["schema_version"] == manifest["schema_version"], "Schema mismatch")
    require(data["as_of"] == manifest["snapshot_date"], "Snapshot dates differ")
    snapshot = dt.date.fromisoformat(manifest["snapshot_date"])
    topics = manifest["topics"]
    require(len(topics) == len(set(topics)) and topics, "Invalid topic list")
    for topic in topics:
        require(re.fullmatch(r"\d\d_[^/]+/[^/]+\.md", topic), f"Invalid topic: {topic}")
        source(topic)

    facts = {}
    for row in data["facts"]:
        key = row["id"]
        require(key and key not in facts and row["field"] and row["value"] is not None
                and row["value"] not in ("", []), f"Invalid fact: {key}")
        require(date(row["as_of"]) <= snapshot, f"Future fact: {key}")
        require(type(row["publishable"]) is bool, f"Missing visibility: {key}")
        facts[key] = row
    seen = set()
    for event in events:
        key = (event["event_date"], event["category"], event["summary"])
        require(key not in seen and all(key), "Duplicate or incomplete event")
        seen.add(key)
        require(dt.date.fromisoformat(key[0]) <= dt.date.fromisoformat(event["logged_at"])
                <= snapshot, f"Bad event dates: {key[0]}")
        require(type(event["is_independently_verified"]) is bool, "Missing verification flag")
    for row in [*facts.values(), *events]:
        require(set(row["evidence"].split("/")) <= set("UDQAHS"), "Invalid evidence")
        if public:
            require(row.get("publishable") is True and row.get("source"),
                    "Public index contains an unapproved or unsourced record")
            require(row["source"] in [*topics, "CHANGELOG.md"], "Unexpected public source")
        if row.get("source"):
            source(row["source"])
    for key, row in facts.items():
        seen_ids = {key}
        while "superseded_by" in row:
            other = row["superseded_by"]
            require(other in facts and other not in seen_ids, f"Invalid successor for {key}")
            require(date(facts[other]["as_of"]) >= date(row["as_of"]), f"Older successor: {key}")
            seen_ids.add(other)
            row = facts[other]
    for group in manifest["focus"]:
        require(group["topic"] in topics and group["ids"], "Invalid focus group")
        for key in group["ids"]:
            require(key in facts and "superseded_by" not in facts[key],
                    f"Focus references an outdated or unknown fact: {key}")
    return manifest, facts, events


def main():
    parser = argparse.ArgumentParser(description="按关键词、事实 ID 或日期查档。默认列出当前状态。")
    parser.add_argument("keyword", nargs="?", default="")
    parser.add_argument("--since", type=dt.date.fromisoformat, help="事件发生或事实确认起日 YYYY-MM-DD")
    args = parser.parse_args()
    _, facts, events = load()
    if not (args.keyword or args.since):
        print(source("当前状态.md").read_text("utf-8"), end="")
        return
    results = []
    for row in [*facts.values(), *events]:
        fact = "id" in row
        when = row["as_of" if fact else "event_date"]
        # Compare without inventing a day for records with partial dates.
        if args.since and when < args.since.isoformat()[:len(when)]:
            continue
        label = row["id"] if fact else "事件/" + row["category"]
        detail = value(row) if fact else row["summary"]
        if args.keyword.casefold() not in " ".join((label, row.get("field", ""), detail)).casefold():
            continue
        mark = f" [S] → {row['superseded_by']}" if "superseded_by" in row else ""
        ref = row.get("source", "")
        if row.get("source_ref"):
            ref += " · " + row["source_ref"]
        results.append((when, f"{when} [{row['evidence']}] {label}{mark}  {detail}  {ref}"))
    for _, result in sorted(results, reverse=True):
        print(result.rstrip())
    if not results:
        print("未找到匹配记录。")


if __name__ == "__main__":
    main()
