"""Tests for the XMPP notify platform."""

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import ANY, AsyncMock, MagicMock, call

import pytest
import slixmpp

from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.core import HomeAssistant

from . import BASE_CONFIG, DEFAULT_TEXT, FILE_URL, RECIPIENT, ROOM, SERVICE_NAME


async def _send(
    hass: HomeAssistant, disconnected: asyncio.Event, **service_data: Any
) -> None:
    """Call the XMPP notify action and wait until the bot disconnects."""
    await hass.services.async_call(
        NOTIFY_DOMAIN,
        SERVICE_NAME,
        {"message": "hello", **service_data},
        blocking=True,
    )
    # The action returns before the session_start handler runs as its own task
    async with asyncio.timeout(5):
        await disconnected.wait()


def _assert_file_sent(
    mock_upload_file: AsyncMock, mock_message_send: MagicMock, timeout: int
) -> None:
    """Assert that the image was uploaded and sent to the recipient."""
    mock_upload_file.assert_awaited_once_with(
        ANY, size=5, input_file=b"image", content_type="image/png", timeout=timeout
    )
    assert mock_upload_file.call_args.args[0].endswith(".png")
    sent = mock_message_send.call_args.args[0]
    assert sent["to"] == RECIPIENT
    assert sent["type"] == "chat"
    assert sent["body"] == FILE_URL
    assert sent["oob"]["url"] == FILE_URL


@pytest.mark.parametrize(
    ("xmpp_config", "service_data", "expected_texts"),
    [
        pytest.param(BASE_CONFIG, {}, [(RECIPIENT, DEFAULT_TEXT)], id="default_title"),
        pytest.param(
            BASE_CONFIG,
            {"title": "Alert"},
            [(RECIPIENT, "Alert: hello")],
            id="custom_title",
        ),
        pytest.param(
            BASE_CONFIG,
            {"target": ["one@example.com", "two@example.com"]},
            [("one@example.com", DEFAULT_TEXT), ("two@example.com", DEFAULT_TEXT)],
            id="target_override",
        ),
        pytest.param(
            {**BASE_CONFIG, "recipient": ["one@example.com", "two@example.com"]},
            {},
            [("one@example.com", DEFAULT_TEXT), ("two@example.com", DEFAULT_TEXT)],
            id="recipient_list",
        ),
    ],
)
@pytest.mark.usefixtures("mock_connect")
async def test_send_message(
    hass: HomeAssistant,
    disconnected: asyncio.Event,
    mock_send_message: MagicMock,
    mock_disconnect: MagicMock,
    service_data: dict[str, Any],
    expected_texts: list[tuple[str, str]],
) -> None:
    """Test that a text message is sent to each recipient, then disconnects."""
    manager = MagicMock()
    manager.attach_mock(mock_send_message, "send_message")
    manager.attach_mock(mock_disconnect, "disconnect")

    await _send(hass, disconnected, **service_data)

    assert manager.mock_calls == [
        *(
            call.send_message(ANY, mto=recipient, mbody=text, mtype="chat")
            for recipient, text in expected_texts
        ),
        call.disconnect(ANY),
    ]


@pytest.mark.parametrize(
    "xmpp_config", [pytest.param({**BASE_CONFIG, "room": ROOM}, id="room")]
)
@pytest.mark.usefixtures("mock_connect")
async def test_send_message_room(
    hass: HomeAssistant,
    disconnected: asyncio.Event,
    mock_join_muc: AsyncMock,
    mock_send_message: MagicMock,
    mock_disconnect: MagicMock,
) -> None:
    """Test that a room message joins the room and sends a group chat."""
    await _send(hass, disconnected)

    mock_join_muc.assert_awaited_once_with(
        ROOM, "sender@example.com/home-assistant", seconds=0
    )
    mock_send_message.assert_called_once_with(
        ANY, mto=ROOM, mbody=DEFAULT_TEXT, mtype="groupchat"
    )
    mock_disconnect.assert_called_once()


@pytest.mark.parametrize(
    ("xmpp_config", "expected"),
    [
        pytest.param(
            BASE_CONFIG,
            {
                "enable_starttls": True,
                "enable_direct_tls": True,
                "enable_plaintext": False,
                "unencrypted_scram": False,
                "ssl_invalid_cert_handlers": 0,
            },
            id="default",
        ),
        pytest.param(
            {**BASE_CONFIG, "tls": False},
            {
                "enable_starttls": False,
                "enable_direct_tls": False,
                "enable_plaintext": True,
                "unencrypted_scram": True,
                "ssl_invalid_cert_handlers": 0,
            },
            id="no_tls",
        ),
        pytest.param(
            {**BASE_CONFIG, "verify": False},
            {
                "enable_starttls": True,
                "enable_direct_tls": True,
                "enable_plaintext": False,
                "unencrypted_scram": False,
                "ssl_invalid_cert_handlers": 1,
            },
            id="no_verify",
        ),
    ],
)
@pytest.mark.usefixtures("mock_send_message", "mock_disconnect")
async def test_bot_settings(
    hass: HomeAssistant,
    disconnected: asyncio.Event,
    mock_connect: MagicMock,
    expected: dict[str, bool | int],
) -> None:
    """Test that the tls and verify options configure the bot."""
    await _send(hass, disconnected)

    bot: slixmpp.ClientXMPP = mock_connect.call_args.args[0]
    assert {
        "enable_starttls": bot.enable_starttls,
        "enable_direct_tls": bot.enable_direct_tls,
        "enable_plaintext": bot.enable_plaintext,
        "unencrypted_scram": bot.plugin["feature_mechanisms"].unencrypted_scram,
        "ssl_invalid_cert_handlers": bot.event_handled("ssl_invalid_cert"),
    } == expected


@pytest.mark.parametrize(
    ("data", "verify", "timeout"),
    [
        pytest.param({"url": FILE_URL}, True, 10, id="url"),
        pytest.param(
            {"url_template": "{{ 'https://example.com/' ~ 'image.png' }}"},
            True,
            10,
            id="url_template",
        ),
        pytest.param(
            {"url": FILE_URL, "timeout": 30, "verify": False},
            False,
            30,
            id="timeout_and_no_verify",
        ),
    ],
)
@pytest.mark.usefixtures("mock_connect")
async def test_send_file_from_url(
    hass: HomeAssistant,
    disconnected: asyncio.Event,
    mock_requests_get: MagicMock,
    mock_upload_file: AsyncMock,
    mock_message_send: MagicMock,
    mock_send_message: MagicMock,
    mock_disconnect: MagicMock,
    data: dict[str, Any],
    verify: bool,
    timeout: int,
) -> None:
    """Test that a file from a URL is uploaded and sent with the text."""
    await _send(hass, disconnected, data=data)

    mock_requests_get.assert_called_once_with(FILE_URL, verify=verify, timeout=timeout)
    _assert_file_sent(mock_upload_file, mock_message_send, timeout)
    mock_send_message.assert_called_once()
    mock_disconnect.assert_called_once()


@pytest.mark.usefixtures("mock_connect")
async def test_send_file_from_path(
    hass: HomeAssistant,
    disconnected: asyncio.Event,
    tmp_path: Path,
    mock_upload_file: AsyncMock,
    mock_message_send: MagicMock,
    mock_send_message: MagicMock,
    mock_disconnect: MagicMock,
) -> None:
    """Test that a file from an allowed path is uploaded and sent with the text."""
    file_path = tmp_path / "image.png"
    file_path.write_bytes(b"image")
    hass.config.allowlist_external_dirs = {str(tmp_path)}

    await _send(hass, disconnected, data={"path": str(file_path)})

    _assert_file_sent(mock_upload_file, mock_message_send, 10)
    mock_send_message.assert_called_once()
    mock_disconnect.assert_called_once()


@pytest.mark.parametrize(
    "connect_event", [pytest.param("failed_all_auth", id="failed_all_auth")]
)
@pytest.mark.usefixtures("mock_connect")
async def test_login_failed(
    hass: HomeAssistant,
    disconnected: asyncio.Event,
    mock_send_message: MagicMock,
    mock_disconnect: MagicMock,
) -> None:
    """Test that a failed login disconnects and sends nothing."""
    await _send(hass, disconnected)

    mock_send_message.assert_not_called()
    mock_disconnect.assert_called_once()
