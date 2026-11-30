from pathlib import Path

import pytest
from pydantic import Field, ValidationError
from pydantic_settings import SettingsConfigDict

from telegram_bot_notifier.base_config import BaseConfig


def make_config(base_yaml: Path) -> type[BaseConfig]:
    class SampleConfig(BaseConfig):
        model_config = SettingsConfigDict(env_prefix="SAMPLE_", yaml_file=str(base_yaml))

        host: str = "default-host"
        port: int = 1

    return SampleConfig


def test_reads_values_from_base_yaml(tmp_path: Path) -> None:
    yaml_file = tmp_path / "base.yaml"
    yaml_file.write_text("host: yaml-host\nport: 8080\n")

    config = make_config(yaml_file)()

    assert (config.host, config.port) == ("yaml-host", 8080)  # pyright: ignore[reportAttributeAccessIssue]


def test_env_overrides_base_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    yaml_file = tmp_path / "base.yaml"
    yaml_file.write_text("host: yaml-host\nport: 8080\n")
    monkeypatch.setenv("SAMPLE_HOST", "env-host")

    config = make_config(yaml_file)()

    assert (config.host, config.port) == ("env-host", 8080)  # pyright: ignore[reportAttributeAccessIssue]


def test_config_is_frozen(tmp_path: Path) -> None:
    yaml_file = tmp_path / "base.yaml"
    yaml_file.write_text("host: yaml-host\n")
    config = make_config(yaml_file)()

    with pytest.raises(ValidationError):
        config.host = "changed"  # pyright: ignore[reportAttributeAccessIssue]


def test_unknown_yaml_keys_are_ignored(tmp_path: Path) -> None:
    yaml_file = tmp_path / "base.yaml"
    yaml_file.write_text("host: yaml-host\nunknown: 1\n")

    config = make_config(yaml_file)()

    assert config.host == "yaml-host"  # pyright: ignore[reportAttributeAccessIssue]


def test_later_yaml_file_overrides_nested_sections_field_by_field(tmp_path: Path) -> None:
    base = tmp_path / "base.yaml"
    base.write_text("db:\n  host: base-host\n  port: 1\n")
    local = tmp_path / "local.yaml"
    local.write_text("db:\n  port: 2\n")

    class NestedConfig(BaseConfig):
        model_config = SettingsConfigDict(yaml_file=(str(base), str(local)))

        db: dict[str, str | int] = Field(default_factory=dict[str, str | int])

    config = NestedConfig()

    assert config.db == {"host": "base-host", "port": 2}
