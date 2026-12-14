#!/usr/bin/env python3
"""扫描待公开目录。命中或无法检查时返回 1，参数错误返回 2。"""
import argparse
import re
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "__pycache__", "local_vault"}
ATTACHMENTS = set("""
.zip .rar .7z .gz .tar .pdf .doc .docx .xls .xlsx .ppt .pptx .csv .sqlite .db
.png .jpg .jpeg .webp .gif .heic .mov .mp4 .mkv .wav .mp3 .m4a .aac .pem .key .p12 .pfx
""".split())
TEMP = re.compile(r"(?i)^(?:~\$|\.~|thumbs\.db$|desktop\.ini$|\.ds_store$)|(?:~|\.(?:tmp|temp|bak|backup|orig|old|swp|swo|part|pyc))$")

PATTERNS = {
    'CN_mobile': re.compile(r'(?<!\d)1[3-9]\d{9}(?!\d)'),
    'CN_id_card': re.compile(r'(?<![\da-zA-Z])(?:[1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[0-9Xx])(?![\da-zA-Z])'),
    'email': re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'),
    'github_token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b'),
    'possible_vehicle_vin': re.compile(r'(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])'),
    "token_or_key": re.compile(
        r"(?<![\w-])(?:sk-[\w-]{16,}|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[\w-]{30,}|"
        r"xox[baprs]-[\w-]{12,}|glpat-[\w-]{15,}|gh[pousr]_[\w]{20,}|github_pat_[\w]{20,})",
        re.ASCII,
    ),
    "private_key": re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----"),
    "auth_header": re.compile(r"(?i)\b(?:bearer|basic)\s+[a-z0-9+/_.=-]{8,}"),
    "url_credentials": re.compile(r"://[^/\s:@]+:[^/\s@]+@"),
    "plaintext_credential": re.compile(
        r"""(?ix)(?<![a-z0-9])(?:password|passwd|pwd|passphrase|token|secret|api[_-]?key|"""
        r"""private[_-]?key|access[_-]?key|密码|口令|令牌|密钥)["']?\s*[:=：]\s*["']?"""
        r"""(?!null\b|none\b|true\b|false\b|os\.|re\.compile\(|process\.env|(?:x{3,}|redacted)\b)"""
        r"""[^\s'"\x60#<>$*{\[},;\]]"""
    ),
    "local_path": re.compile(
        r"(?i)(?<![a-z0-9])[a-z]:[\\/](?!/)|(?<![:/\w])/(?:users|home|root)/[^/\s]+"
        r"|(?<!\\)\\\\[\w.-]+\\[^\\\s]+"
    ),
}


def scan_file(path):
    name = path.name.lower()
    if TEMP.search(name):
        yield 0, "temp_or_backup"
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        yield 0, "env_file"
    if path.suffix.lower() in ATTACHMENTS:
        yield 0, "attachment_review"
        return
    try:
        with path.open(encoding="utf-8-sig") as stream:
            for number, line in enumerate(stream, 1):
                if "\0" in line:
                    yield 0, "binary_review"
                    return
                for kind, pattern in PATTERNS.items():
                    if kind == "local_path" and name == ".gitignore":
                        continue
                    if pattern.search(line):
                        yield number, kind
    except UnicodeDecodeError:
        yield 0, "non_utf8_review"


def scan(path):
    try:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            yield path, 0, "link_skipped"
        elif stat.S_ISDIR(info.st_mode):
            for child in sorted(path.iterdir()):
                if child.name.lower() not in SKIP_DIRS:
                    yield from scan(child)
        elif stat.S_ISREG(info.st_mode):
            for line, kind in scan_file(path):
                yield path, line, kind
        else:
            yield path, 0, "special_file_skipped"
    except OSError:
        yield path, 0, "read_error"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT, help="待检查目录，默认项目根目录")
    root = parser.parse_args().root
    if not root.is_dir():
        parser.error("请指定存在的目录")
    count = 0
    for path, line, kind in scan(root):
        label = path.relative_to(root).as_posix()
        if any(pattern.search(label) for pattern in PATTERNS.values()):
            label = "[文件名已遮蔽]"
        print(f"{label}:{line} {kind}" if line else f"{label} {kind}")
        count += 1
    print(f"需复核 {count} 项。仅检查常见模式，附件内容、身份线索和公开授权需人工核对。")
    return int(count > 0)


if __name__ == "__main__":
    raise SystemExit(main())
