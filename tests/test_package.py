import importlib

PUBLIC_API = {
    "BotConfig",
    "Destination",
    "MessageSender",
    "NotificationError",
    "RetryConfig",
    "TelegramHttpxSender",
    "TelegramNotifier",
    "TelegramNotifierSync",
    "TelegramSendError",
}


def test_the_package_exports_exactly_the_public_api() -> None:
    package = importlib.import_module("telegram_bot_notifier")

    assert set(package.__all__) == PUBLIC_API
    assert all(hasattr(package, name) for name in PUBLIC_API)
