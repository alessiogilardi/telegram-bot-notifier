"""Guards against committing personal data: chat ids identify real people."""

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# A Telegram chat id has 7+ digits (negative for groups). Small test values are fine.
# An id counts when it follows one of the ways of naming a destination...
BIG_ID_AFTER_A_DESTINATION = re.compile(
    r"(?:(?:chat_ids?|CHAT_IDS)[\"']?\s*[:=]|\bto\s*=|\bDestination(?:\.model_validate)?\().*"
    r"(?<!\d)-?\d{7,}"
)
# ...or when it is a YAML list item on its own, possibly quoted, possibly with a topic.
BIG_ID_AS_A_LIST_ITEM = re.compile(r"^\s*#?\s*-\s*([\"']?)-?\d{7,}(:\d+)?\1\s*(#.*)?$")


def looks_like_a_chat_id(line: str) -> bool:
    return bool(BIG_ID_AFTER_A_DESTINATION.search(line) or BIG_ID_AS_A_LIST_ITEM.search(line))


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
            if looks_like_a_chat_id(line):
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
        f"  - chat_id: -{big}",
        f"    chat_id: {big}",
        f"chat_ids: [{{chat_id: -{big}, topic_id: 42}}]",
        f'  - "-{big}:42"',
        f"  - -{big}:42",
        f'tn.send("x", to=-{big})',
        f'tn.send("x", to=[111, -{big}])',
        f"Destination(chat_id=-{big}, topic_id=42)",
        f"Destination.model_validate(-{big})",
        f'{{"chat_id": -{big}}}',
    ]
    for line in caught:
        assert looks_like_a_chat_id(line), line

    harmless = [
        "chat_ids: [1, -2]",
        "TELEGRAM_CHAT_IDS=1,2",
        "retry: 5",
        "port: 8000",
        "  - chat_id: -333",
        '  - "-333:42"',
        'tn.send("x", to=-222)',
        "Destination(chat_id=-333, topic_id=42)",
        "max_bytes = 5242880",
    ]
    for line in harmless:
        assert not looks_like_a_chat_id(line), line
