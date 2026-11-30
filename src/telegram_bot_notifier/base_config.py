import re
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)
from pydantic_settings.sources.types import Traversable

_INT_TAG = "tag:yaml.org,2002:int"
# PyYAML's YAML 1.1 integers, minus the base-60 form (`1:30` read as 90).
_INT = re.compile(
    r"^(?:[-+]?0b[0-1_]+|[-+]?0[0-7_]+|[-+]?(?:0|[1-9][0-9_]*)|[-+]?0x[0-9a-fA-F_]+)$"
)


class _Loader(yaml.SafeLoader):
    """`SafeLoader` that leaves `-333:42`, a chat and its topic, as a string."""


_Loader.yaml_implicit_resolvers = {
    first_char: [(tag, _INT if tag == _INT_TAG else pattern) for tag, pattern in resolvers]
    for first_char, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


class _YamlSource(YamlConfigSettingsSource):
    def _read_file(self, file_path: Path | Traversable) -> dict[str, Any]:
        with file_path.open(encoding=self.yaml_file_encoding or "utf-8") as file:
            return yaml.load(file, Loader=_Loader) or {}  # a SafeLoader subclass


class BaseConfig(BaseSettings):
    """Base class for every root, self-loading settings class in the project.

    Precedence: init > env/`.env` > the class's `yaml_file`s (later files win, field by field).
    """

    model_config = SettingsConfigDict(
        frozen=True,
        extra="ignore",
        env_nested_delimiter="__",
        env_file=".env",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            _YamlSource(settings_cls, deep_merge=True),
        )
