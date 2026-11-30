"""Minimal library to send Telegram messages."""

from telegram_bot_notifier.config import BotConfig, Destination, RetryConfig
from telegram_bot_notifier.exceptions import NotificationError
from telegram_bot_notifier.notifier import MessageSender, TelegramNotifier
from telegram_bot_notifier.sender import TelegramHttpxSender, TelegramSendError
from telegram_bot_notifier.sync import TelegramNotifierSync

__all__ = [
    "BotConfig",
    "Destination",
    "MessageSender",
    "NotificationError",
    "RetryConfig",
    "TelegramHttpxSender",
    "TelegramNotifier",
    "TelegramNotifierSync",
    "TelegramSendError",
]
