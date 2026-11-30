# pyright: reportCallIssue=false, reportArgumentType=false
# pydantic-settings fills the fields from env/YAML, which pyright cannot see.
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from telegram_bot_notifier.config import BotConfig, Destination, RetryConfig

REPO_ROOT = Path(__file__).resolve().parent.parent


def chats(*ids: int) -> list[Destination]:
    return [Destination(chat_id=chat_id) for chat_id in ids]


def write_yaml(content: str, name: str = "bot_config.yaml") -> None:
    path = Path("configs") / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(content)


def test_reads_chat_ids_from_a_yaml_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    write_yaml("chat_ids:\n  - 111\n  - -100222\n")

    assert BotConfig().chat_ids == chats(111, -100222)


def test_local_yaml_overrides_base_yaml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    write_yaml("chat_ids: [1]\n")
    write_yaml("chat_ids: [2, 3]\n", name="bot_config.local.yaml")

    assert BotConfig().chat_ids == chats(2, 3)


def test_env_overrides_local_yaml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "9")
    write_yaml("chat_ids: [2, 3]\n", name="bot_config.local.yaml")

    assert BotConfig().chat_ids == chats(9)


def test_committed_yaml_is_valid_and_leaves_chat_ids_to_local_or_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "configs").mkdir()
    shutil.copy(REPO_ROOT / "configs" / "bot_config.yaml", tmp_path / "configs")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")

    assert BotConfig().chat_ids == []

    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "1")
    config = BotConfig()
    assert config.chat_ids == chats(1)
    assert (
        config.retry.max_attempts,
        config.retry.base_delay_seconds,
        config.retry.max_delay_seconds,
    ) == (5, 2.0, 60.0)


def test_reads_token_and_chat_ids_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "111,-1002, 222")

    config = BotConfig()

    assert config.bot_token.get_secret_value() == "123:abc"
    assert config.chat_ids == chats(111, -1002, 222)


def test_single_chat_id_gives_a_one_element_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "111")

    assert BotConfig().chat_ids == chats(111)


def test_token_is_not_leaked_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:super-secret")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "1")

    config = BotConfig()

    assert "super-secret" not in repr(config)
    assert "super-secret" not in str(config)


def test_missing_token_is_rejected() -> None:
    with pytest.raises(ValidationError):
        BotConfig()


@pytest.mark.parametrize("chat_ids", ["", " ", ","])
def test_empty_chat_ids_mean_no_destinations(
    monkeypatch: pytest.MonkeyPatch, chat_ids: str
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", chat_ids)

    assert BotConfig().chat_ids == []


@pytest.mark.parametrize("content", ["", "# only comments\n# chat_ids: [1]\n"])
def test_an_empty_or_comment_only_local_yaml_is_harmless(
    monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    required_env(monkeypatch)
    write_yaml(content, name="bot_config.local.yaml")

    assert BotConfig().chat_ids == chats(1)


def required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "1")


def retry_values(config: BotConfig) -> tuple[int, float, float]:
    retry = config.retry
    return (retry.max_attempts, retry.base_delay_seconds, retry.max_delay_seconds)


def test_retry_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    required_env(monkeypatch)

    assert retry_values(BotConfig()) == (5, 2.0, 60.0)


def test_retry_section_is_read_from_yaml(monkeypatch: pytest.MonkeyPatch) -> None:
    required_env(monkeypatch)
    write_yaml("retry:\n  max_attempts: 3\n  base_delay_seconds: 0.5\n")

    assert retry_values(BotConfig()) == (3, 0.5, 60.0)


def test_env_overrides_a_single_retry_field_and_keeps_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    required_env(monkeypatch)
    monkeypatch.setenv("TELEGRAM_RETRY__MAX_ATTEMPTS", "8")
    write_yaml("retry:\n  max_attempts: 3\n  base_delay_seconds: 0.5\n")

    assert retry_values(BotConfig()) == (8, 0.5, 60.0)


def test_local_yaml_overrides_single_retry_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    required_env(monkeypatch)
    write_yaml("retry:\n  max_attempts: 3\n  base_delay_seconds: 1.0\n")
    write_yaml("retry:\n  max_attempts: 7\n", name="bot_config.local.yaml")

    assert retry_values(BotConfig()) == (7, 1.0, 60.0)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TELEGRAM_RETRY__MAX_ATTEMPTS", "0"),
        ("TELEGRAM_RETRY__BASE_DELAY_SECONDS", "0"),
        ("TELEGRAM_RETRY__BASE_DELAY_SECONDS", "-1"),
        ("TELEGRAM_RETRY__MAX_DELAY_SECONDS", "0"),
    ],
)
def test_invalid_retry_settings_are_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    required_env(monkeypatch)
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        BotConfig()


def test_max_delay_below_base_delay_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    required_env(monkeypatch)
    monkeypatch.setenv("TELEGRAM_RETRY__BASE_DELAY_SECONDS", "10")
    monkeypatch.setenv("TELEGRAM_RETRY__MAX_DELAY_SECONDS", "5")

    with pytest.raises(ValidationError):
        BotConfig()


def test_a_typo_in_the_retry_section_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    required_env(monkeypatch)
    write_yaml("retry:\n  max_attempt: 3\n")

    with pytest.raises(ValidationError):
        BotConfig()


def test_example_env_is_a_valid_config_without_chats(tmp_path: Path) -> None:
    shutil.copy(REPO_ROOT / "example.env", tmp_path / ".env")

    config = BotConfig()

    assert config.bot_token.get_secret_value()
    assert config.chat_ids == []


THREE_DESTINATIONS = [
    Destination(chat_id=111),
    Destination(chat_id=-222),
    Destination(chat_id=-333, topic_id=42),
]


def token_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")


def test_yaml_accepts_plain_chats_and_topics(monkeypatch: pytest.MonkeyPatch) -> None:
    token_env(monkeypatch)
    write_yaml("chat_ids:\n  - 111\n  - -222\n  - chat_id: -333\n    topic_id: 42\n")

    assert BotConfig().chat_ids == THREE_DESTINATIONS


def test_env_accepts_chat_colon_topic(monkeypatch: pytest.MonkeyPatch) -> None:
    token_env(monkeypatch)
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "111,-222, -333:42")

    assert BotConfig().chat_ids == THREE_DESTINATIONS


def test_quoted_chat_colon_topic_in_yaml(monkeypatch: pytest.MonkeyPatch) -> None:
    token_env(monkeypatch)
    write_yaml('chat_ids:\n  - "-333:42"\n')

    assert BotConfig().chat_ids == [Destination(chat_id=-333, topic_id=42)]


def test_null_chat_ids_in_yaml_means_none(monkeypatch: pytest.MonkeyPatch) -> None:
    token_env(monkeypatch)
    write_yaml("chat_ids:\n  # - 111\n")

    assert BotConfig().chat_ids == []


@pytest.mark.parametrize("chat_ids", ["abc", "1,abc", "-333:", "-333:0", "-333:-1", "1:2:3"])
def test_invalid_destinations_in_env_are_rejected(
    monkeypatch: pytest.MonkeyPatch, chat_ids: str
) -> None:
    token_env(monkeypatch)
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", chat_ids)

    with pytest.raises(ValidationError):
        BotConfig()


@pytest.mark.parametrize(
    "content",
    [
        "chat_ids: [{chat_id: 1, topic: 2}]\n",
        "chat_ids: [{topic_id: 2}]\n",
        "chat_ids: 111\n",
    ],
)
def test_invalid_destinations_in_yaml_are_rejected(
    monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    token_env(monkeypatch)
    write_yaml(content)

    with pytest.raises(ValidationError):
        BotConfig()


def test_validation_errors_hide_the_values(monkeypatch: pytest.MonkeyPatch) -> None:
    token_env(monkeypatch)
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "111,abc123456")

    with pytest.raises(ValidationError) as from_config:
        BotConfig()
    with pytest.raises(ValidationError) as from_destination:
        Destination.model_validate("abc123456")

    assert "123456" not in str(from_config.value)
    assert "123456" not in str(from_destination.value)


def test_backoff_doubles_and_is_capped() -> None:
    capped = RetryConfig(max_attempts=4, base_delay_seconds=10, max_delay_seconds=15)

    assert [capped.backoff(attempt) for attempt in (1, 2, 3)] == [10, 15, 15]
    assert [RetryConfig().backoff(attempt) for attempt in (1, 2, 3)] == [2, 4, 8]


def test_empty_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")

    with pytest.raises(ValidationError):
        BotConfig()


def test_unquoted_chat_colon_topic_in_yaml_is_a_topic(monkeypatch: pytest.MonkeyPatch) -> None:
    # Plain YAML 1.1 would read these as base-60 numbers, that is as other chats.
    token_env(monkeypatch)
    write_yaml("chat_ids:\n  - -333:42\n  - 111:7\n")

    assert BotConfig().chat_ids == [
        Destination(chat_id=-333, topic_id=42),
        Destination(chat_id=111, topic_id=7),
    ]


def test_a_boolean_is_not_a_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    token_env(monkeypatch)
    write_yaml("chat_ids: [true]\n")

    with pytest.raises(ValidationError):
        BotConfig()
    with pytest.raises(ValidationError):
        Destination.model_validate(True)
