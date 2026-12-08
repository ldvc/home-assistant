"""Fixtures for the XMPP tests."""

import asyncio
from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import slixmpp
from slixmpp.plugins.xep_0045 import XEP_0045
from slixmpp.plugins.xep_0363.http_upload import XEP_0363
from slixmpp.stanza import Message

from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from . import BASE_CONFIG, FILE_URL


@pytest.fixture
def xmpp_config() -> dict[str, Any]:
    """Return the XMPP notify platform configuration."""
    return BASE_CONFIG


@pytest.fixture(autouse=True)
async def setup_xmpp(hass: HomeAssistant, xmpp_config: dict[str, Any]) -> None:
    """Set up the XMPP notify platform."""
    assert await async_setup_component(
        hass, NOTIFY_DOMAIN, {NOTIFY_DOMAIN: [xmpp_config]}
    )
    await hass.async_block_till_done()


@pytest.fixture
def connect_event() -> str:
    """Return the event the server answers the connection with."""
    return "session_start"


@pytest.fixture
def mock_connect(connect_event: str) -> Generator[MagicMock]:
    """Mock the connection to fire an event instead of reaching a server."""

    def _connect(bot: slixmpp.ClientXMPP, *args: Any, **kwargs: Any) -> None:
        bot.event(connect_event)

    with patch.object(
        slixmpp.ClientXMPP, "connect", autospec=True, side_effect=_connect
    ) as mock:
        yield mock


@pytest.fixture
def disconnected() -> asyncio.Event:
    """Return an event set when the bot disconnects."""
    return asyncio.Event()


@pytest.fixture
def mock_disconnect(disconnected: asyncio.Event) -> Generator[MagicMock]:
    """Spy on the disconnection from the server."""
    real_disconnect = slixmpp.ClientXMPP.disconnect

    def _disconnect(
        bot: slixmpp.ClientXMPP, *args: Any, **kwargs: Any
    ) -> asyncio.Future[None]:
        disconnected.set()
        return real_disconnect(bot, *args, **kwargs)

    with patch.object(
        slixmpp.ClientXMPP, "disconnect", autospec=True, side_effect=_disconnect
    ) as mock:
        yield mock


@pytest.fixture
def mock_send_message() -> Generator[MagicMock]:
    """Mock sending a text message."""
    with patch.object(slixmpp.ClientXMPP, "send_message", autospec=True) as mock:
        yield mock


@pytest.fixture
def mock_join_muc() -> Generator[AsyncMock]:
    """Mock joining a multi-user chat room."""
    with patch.object(XEP_0045, "join_muc_wait", AsyncMock()) as mock:
        yield mock


@pytest.fixture
def mock_requests_get() -> Generator[MagicMock]:
    """Mock fetching the attachment URL."""
    response = MagicMock(
        status_code=200, content=b"image", headers={"Content-Type": "image/png"}
    )
    with patch("requests.get", return_value=response) as mock:
        yield mock


@pytest.fixture
def mock_upload_file() -> Generator[AsyncMock]:
    """Mock the HTTP upload to the XMPP server."""
    with patch.object(
        XEP_0363, "upload_file", AsyncMock(return_value=FILE_URL)
    ) as mock:
        yield mock


@pytest.fixture
def mock_message_send() -> Generator[MagicMock]:
    """Mock sending the attachment message."""
    with patch.object(Message, "send", autospec=True) as mock:
        yield mock
