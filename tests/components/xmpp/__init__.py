"""Tests for the XMPP integration."""

SERVICE_NAME = "xmpp"
FILE_URL = "https://example.com/image.png"
ROOM = "room@conference.example.com"
RECIPIENT = "user@example.com"
DEFAULT_TEXT = "Home Assistant: hello"
BASE_CONFIG = {
    "platform": "xmpp",
    "name": SERVICE_NAME,
    "sender": "sender@example.com",
    "password": "password",
    "recipient": RECIPIENT,
}
