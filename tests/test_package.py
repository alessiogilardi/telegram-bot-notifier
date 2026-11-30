import importlib


def test_package_imports() -> None:
    assert importlib.import_module("telegram_bot_notifier").__all__ == []
