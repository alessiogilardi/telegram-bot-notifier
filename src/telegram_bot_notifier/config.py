from typing import Annotated, Any, Self, cast

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import NoDecode, SettingsConfigDict

from telegram_bot_notifier.base_config import BaseConfig


class Destination(BaseModel):
    """Where a message goes: a chat and, in a group with topics, one of its topics.

    `model_validate` also accepts a chat id (`-222`) and a string (`"-222"`, `"-333:42"`).
    """

    # hide_input_in_errors: chat ids identify people, validation errors must not repeat them.
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    chat_id: int
    topic_id: int | None = Field(default=None, gt=0)
    """The topic's `message_thread_id`. Leave it out for the "General" topic."""

    @model_validator(mode="before")
    @classmethod
    def _from_shorthand(cls, value: Any) -> Any:
        if isinstance(value, bool):  # an `int` to Python: `true` would mean chat 1
            raise ValueError("a chat id is a number, not a boolean")
        if isinstance(value, int):
            return {"chat_id": value}
        if isinstance(value, str):
            chat_id, separator, topic_id = value.partition(":")
            if separator:
                return {"chat_id": chat_id.strip(), "topic_id": topic_id.strip()}
            return {"chat_id": chat_id.strip()}
        return value


class RetryConfig(BaseModel):
    """The `retry:` section: how transient Telegram errors are retried, per destination."""

    model_config = ConfigDict(frozen=True, extra="forbid")  # forbid: a typo must not pass silently

    max_attempts: int = Field(default=5, ge=1)
    """Total tries per destination (1 = never retry)."""
    base_delay_seconds: float = Field(default=2.0, gt=0)
    """Wait before the first retry; doubles on every further retry."""
    max_delay_seconds: float = Field(default=60.0, gt=0)
    """Upper bound for a single wait between retries."""

    @model_validator(mode="after")
    def _max_delay_not_below_base_delay(self) -> Self:
        if self.max_delay_seconds < self.base_delay_seconds:
            raise ValueError("max_delay_seconds must be >= base_delay_seconds")
        return self

    def backoff(self, failed_attempt: int) -> float:
        """Delay before the next try, after attempt number `failed_attempt` (1-based) failed."""
        return min(self.max_delay_seconds, self.base_delay_seconds * 2 ** (failed_attempt - 1))


class BotConfig(BaseConfig):
    """Telegram settings.

    Precedence: `TELEGRAM_*` env vars (or `.env`) > `configs/bot_config.local.yaml`
    (git-ignored) > `configs/bot_config.yaml` (committed). Paths are relative to the working
    directory. Secrets (the token) belong in the environment only.
    """

    model_config = SettingsConfigDict(
        env_prefix="TELEGRAM_",
        yaml_file=("configs/bot_config.yaml", "configs/bot_config.local.yaml"),
        hide_input_in_errors=True,
    )

    bot_token: SecretStr = Field(min_length=1)
    chat_ids: Annotated[list[Destination], NoDecode, Field(default_factory=list[Destination])]
    """Default destinations of a notification, may be empty.

    YAML: a list of chat ids or `{chat_id, topic_id}` mappings. Env: comma-separated, with
    topics as `chat:topic` (`1,-222,-333:42`).
    """

    retry: RetryConfig = Field(default_factory=RetryConfig)

    @field_validator("chat_ids", mode="before")
    @classmethod
    def _normalise_list(cls, value: Any) -> Any:
        if value is None:  # a `chat_ids:` key with every entry commented out
            return cast("list[Any]", [])
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value
