import asyncio
import json
from collections.abc import Callable

import httpx
import pytest

from telegram_bot_notifier.sender import TelegramHttpxSender, TelegramSendError

TOKEN = "123456:ABC-fake-token"

Handler = Callable[[httpx.Request], httpx.Response]


def make_sender(handler: Handler) -> TelegramHttpxSender:
    return TelegramHttpxSender(TOKEN, transport=httpx.MockTransport(handler))


def send(handler: Handler, chat_id: int = 1, text: str = "hello") -> None:
    asyncio.run(make_sender(handler).send_message(chat_id, text))


def telegram_error(status: int, description: str, **parameters: int) -> httpx.Response:
    body = {"ok": False, "error_code": status, "description": description}
    if parameters:
        body["parameters"] = parameters  # type: ignore[assignment]
    return httpx.Response(status, json=body)


def test_posts_the_chat_and_text_as_json_to_send_message() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True, "result": {}})

    send(handler, chat_id=-100222, text="paper collection tomorrow ✅")

    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == f"/bot{TOKEN}/sendMessage"
    assert json.loads(request.content) == {
        "chat_id": -100222,
        "text": "paper collection tomorrow ✅",
        "parse_mode": "HTML",
    }


def test_markup_rejected_by_telegram_is_resent_as_plain_text() -> None:
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            return telegram_error(400, "Bad Request: can't parse entities: Unsupported start tag")
        return httpx.Response(200, json={"ok": True, "result": {}})

    send(handler, text="<b>rotto")

    assert [body.get("parse_mode") for body in bodies] == ["HTML", None]
    assert bodies[1]["text"] == "<b>rotto"


def test_other_bad_requests_are_not_resent() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return telegram_error(400, "Bad Request: chat not found")

    with pytest.raises(TelegramSendError):
        send(handler)

    assert len(calls) == 1


def test_uses_the_given_base_url() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True, "result": {}})

    sender = TelegramHttpxSender(
        TOKEN, base_url="http://127.0.0.1:9999", transport=httpx.MockTransport(handler)
    )
    asyncio.run(sender.send_message(1, "hello"))

    assert seen[0].url.host == "127.0.0.1"
    assert seen[0].url.port == 9999


def test_flood_control_is_transient_and_carries_the_retry_after() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return telegram_error(429, "Too Many Requests: retry after 7", retry_after=7)

    with pytest.raises(TelegramSendError) as excinfo:
        send(handler)

    assert excinfo.value.transient is True
    assert excinfo.value.retry_after == 7.0


def test_flood_control_without_retry_after_still_is_transient() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return telegram_error(429, "Too Many Requests")

    with pytest.raises(TelegramSendError) as excinfo:
        send(handler)

    assert excinfo.value.transient is True
    assert excinfo.value.retry_after == 0.0


def test_server_errors_are_transient_even_when_the_body_is_not_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="<html>Bad Gateway</html>")

    with pytest.raises(TelegramSendError) as excinfo:
        send(handler)

    assert excinfo.value.transient is True
    assert "502" in str(excinfo.value)


@pytest.mark.parametrize("error", [httpx.ConnectError("down"), httpx.ReadTimeout("slow")])
def test_network_errors_are_transient(error: httpx.TransportError) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(TelegramSendError) as excinfo:
        send(handler)

    assert excinfo.value.transient is True


@pytest.mark.parametrize(
    ("status", "description"),
    [(400, "Bad Request: chat not found"), (403, "Forbidden: bot was blocked by the user")],
)
def test_client_errors_are_permanent_and_say_why(status: int, description: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return telegram_error(status, description)

    with pytest.raises(TelegramSendError) as excinfo:
        send(handler)

    assert excinfo.value.transient is False
    assert str(status) in str(excinfo.value)
    assert description in str(excinfo.value)


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: telegram_error(400, f"bad {request.url}"),
        lambda request: httpx.Response(502, text=f"gateway for {request.url}"),
        lambda request: (_ for _ in ()).throw(httpx.ConnectError(f"cannot reach {request.url}")),
    ],
    ids=["client-error", "server-error", "network-error"],
)
def test_errors_never_leak_the_token(handler: Handler) -> None:
    with pytest.raises(TelegramSendError) as excinfo:
        send(handler)

    assert TOKEN not in str(excinfo.value)
    assert excinfo.value.__cause__ is None
    assert excinfo.value.__suppress_context__


def test_aclose_closes_the_underlying_transport() -> None:
    class RecordingTransport(httpx.MockTransport):
        closed = False

        async def aclose(self) -> None:
            self.closed = True

    transport = RecordingTransport(lambda request: httpx.Response(200, json={"ok": True}))

    asyncio.run(TelegramHttpxSender(TOKEN, transport=transport).aclose())

    assert transport.closed


def test_topic_is_sent_as_message_thread_id() -> None:
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True, "result": {}})

    asyncio.run(make_sender(handler).send_message(-333, "hello", topic_id=42))

    assert bodies == [
        {"chat_id": -333, "text": "hello", "parse_mode": "HTML", "message_thread_id": 42}
    ]


def test_plain_text_resend_keeps_the_topic() -> None:
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            return telegram_error(400, "Bad Request: can't parse entities: Unsupported start tag")
        return httpx.Response(200, json={"ok": True, "result": {}})

    asyncio.run(make_sender(handler).send_message(-333, "<b>broken", topic_id=42))

    assert bodies[1] == {"chat_id": -333, "text": "<b>broken", "message_thread_id": 42}


def test_an_empty_token_does_not_garble_the_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return telegram_error(404, "Not Found")

    sender = TelegramHttpxSender("", transport=httpx.MockTransport(handler))

    with pytest.raises(TelegramSendError) as excinfo:
        asyncio.run(sender.send_message(1, "hello"))

    assert str(excinfo.value) == "telegram answered 404: Not Found"


def test_a_network_error_keeps_no_reference_to_the_httpx_error() -> None:
    # The httpx exception holds the request, hence the URL with the token.
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}")

    with pytest.raises(TelegramSendError) as excinfo:
        send(handler)

    assert excinfo.value.__context__ is None
