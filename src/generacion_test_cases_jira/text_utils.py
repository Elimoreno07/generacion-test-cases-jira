from __future__ import annotations

import re
from pathlib import Path


EXPLICIT_BLOCK_PATTERN = re.compile(
    r"\[TEST CASE\](?P<body>.*?)\[/TEST CASE\]",
    re.IGNORECASE | re.DOTALL,
)


def read_text_file(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text()


def normalize_line(line: str) -> str:
    line = line.strip()
    line = re.sub(r"^[\-*+]\s+", "", line)
    line = re.sub(r"^\d+[.)]\s+", "", line)
    return re.sub(r"\s+", " ", line).strip()


def meaningful_lines(text: str) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    for index, raw_line in enumerate(text.splitlines(), start=1):
        line = normalize_line(raw_line)
        if not line:
            continue
        if set(line) <= {"-", "=", "_"}:
            continue
        lines.append((index, line))
    return lines


def contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = text.casefold()
    return any(_contains_keyword(lowered, keyword.casefold()) for keyword in keywords)


def _contains_keyword(text: str, keyword: str) -> bool:
    pattern = rf"(?<!\w){re.escape(keyword)}(?!\w)"
    return re.search(pattern, text) is not None


def extract_label_value(body: str, label: str) -> str | None:
    pattern = re.compile(rf"^{label}\s*:\s*(?P<value>.+)$", re.IGNORECASE | re.MULTILINE)
    match = pattern.search(body)
    if not match:
        return None
    return normalize_line(match.group("value"))
