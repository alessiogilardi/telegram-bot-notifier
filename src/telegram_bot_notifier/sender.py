from typing import Any, cast

import httpx

_DEFAULT_BASE_URL = "https://api.telegram.org"
_TOO_MANY_REQUESTS = 429
_BAD_REQUEST = 400
_CANT_PARSE = "can't parse entities"
_NO_DESCRIPTION = "no description"


class TelegramSendError(Exception):
    """A `sendMessage` call failed.

    The message never contains the bot token (it is part of the request URL): only the HTTP
    status and Telegram's own `description`.
    """

    def __init__(self, message: str, *, transient: bool, retry_after: float = 0.0) -> None:
        super().__init__(message)
        self.transient = transient
        """Worth retrying: network trouble, flood control, Telegram-side errors."""
        self.retry_after = retry_after
        """Seconds Telegram asked us to wait (flood control), 0 when it did not say."""


class TelegramHttpxSender:
    """Minimal Telegram Bot API client: just `sendMessage`, over `httpx`.

    The text is sent with `parse_mode=HTML`, so templates may use `<b>`, `<i>`, `<code>`...
    """

    def __init__(
        self,
        token: str,
        *,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        # The token lives in the URL path, as the Bot API wants; it must never reach a log
        # or an error message (see `TelegramSendError`).
        self._token = token
        self._url = f"{base_url.rstrip('/')}/bot{token}/sendMessage"
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=min(timeout, 5.0)), transport=transport
        )

    async def send_message(self, chat_id: int, text: str, topic_id: int | None = None) -> None:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if topic_id is not None:
            payload["message_thread_id"] = topic_id
        response: httpx.Response | None = None
        network_error = ""
        try:
            response = await self._client.post(self._url, json=payload)
            if response.status_code == _BAD_REQUEST and _CANT_PARSE in _read_error(response)[0]:
                # Broken markup in a template: better the raw text than a lost notification.
                del payload["parse_mode"]
                response = await self._client.post(self._url, json=payload)
        except httpx.TransportError as error:
            response, network_error = None, type(error).__name__
        if response is None:
            # Raised outside the `except`: httpx errors hold the request, hence the token,
            # and must not stay reachable from ours.
            raise TelegramSendError(f"network error: {network_error}", transient=True) from None
        if response.is_success:
            return
        description, retry_after = _read_error(response)
        message = f"telegram answered {response.status_code}: {description}"
        if self._token:  # replacing "" would insert the mark between all the characters
            message = message.replace(self._token, "<redacted>")  # a proxy may echo the URL
        transient = response.status_code == _TOO_MANY_REQUESTS or response.is_server_error
        raise TelegramSendError(message, transient=transient, retry_after=retry_after) from None

    async def aclose(self) -> None:
        """Releases the HTTP connections (call once, at shutdown)."""
        await self._client.aclose()


def _as_dict(value: object) -> dict[str, Any]:
    return cast("dict[str, Any]", value) if isinstance(value, dict) else {}


def _read_error(response: httpx.Response) -> tuple[str, float]:
    """Telegram's `description` and `parameters.retry_after`; tolerates non-JSON bodies."""
    try:
        body: object = response.json()
    except ValueError:
        return _NO_DESCRIPTION, 0.0
    fields = _as_dict(body)
    description = fields.get("description")
    retry_after = _as_dict(fields.get("parameters")).get("retry_after")
    return (
        description if isinstance(description, str) else _NO_DESCRIPTION,
        float(retry_after) if isinstance(retry_after, int | float) else 0.0,
    )
