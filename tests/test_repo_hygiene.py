"""Guards against committing personal data: chat ids identify real people."""

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# A Telegram chat id has 7+ digits (negative for groups). Small test values are fine.
BIG_ID_ON_A_CHAT_LINE = re.compile(r"(chat_ids|CHAT_IDS)\S*\s*[:=].*-?\d{7,}")
BIG_ID_AS_A_LIST_ITEM = re.compile(r"^\s*#?\s*-\s*-?\d{7,}\s*$")


def tracked_text_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout
    return [
        REPO_ROOT / name
        for name in out.splitlines()
        if name != "uv.lock" and (REPO_ROOT / name).is_file()
    ]


def test_no_tracked_file_contains_something_that_looks_like_a_real_chat_id() -> None:
    offenders = []
    for path in tracked_text_files():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(lines, start=1):
            if BIG_ID_ON_A_CHAT_LINE.search(line) or BIG_ID_AS_A_LIST_ITEM.search(line):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{number}")

    assert offenders == [], f"chat-id-like numbers in tracked files: {offenders}"


def test_the_guard_itself_catches_the_shapes_it_is_meant_to_catch() -> None:
    # Built from "1" * 8 so that this file does not contain an id-like number itself
    # (the guard scans every tracked file, this one included).
    big = "1" * 8
    caught = [
        f"chat_ids: [{big}, {big}]",
        f"#   - {big}",
        f"#   - -{big}",
        f"TELEGRAM_CHAT_IDS={big},-{big}",
        f"# TELEGRAM_CHAT_IDS={big}",
    ]
    for line in caught:
        assert BIG_ID_ON_A_CHAT_LINE.search(line) or BIG_ID_AS_A_LIST_ITEM.search(line), line

    harmless = ["chat_ids: [1, -2]", "TELEGRAM_CHAT_IDS=1,2", "retry: 5", "port: 8000"]
    for line in harmless:
        assert not BIG_ID_ON_A_CHAT_LINE.search(line), line
        assert not BIG_ID_AS_A_LIST_ITEM.search(line), line
