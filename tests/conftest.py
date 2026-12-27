"""Fixtures for the Sony Projector tests."""

from collections.abc import AsyncGenerator, Generator
from unittest.mock import patch

from homeassistant.const import CONF_HOST, CONF_MODEL
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.polr_sony_projector.const import CONF_SERIAL_NUMBER, DOMAIN

from .fake_projector import FakeAdcp, FakeProjector

HOST = "127.0.0.1"
UNIQUE_ID = "02:00:00:00:00:aa"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components."""


@pytest.fixture(autouse=True)
def _no_retry_delay() -> Generator[None]:
    with patch("custom_components.polr_sony_projector.client.RETRY_DELAY", 0):
        yield


@pytest.fixture
async def projector(
    hass: HomeAssistant, socket_enabled: None
) -> AsyncGenerator[FakeProjector]:
    """Run a fake projector."""
    fake = FakeProjector()
    await fake.start()
    with patch("custom_components.polr_sony_projector.client.PORT", fake.port):
        yield fake
    await fake.stop()


@pytest.fixture(autouse=True)
async def adcp(
    hass: HomeAssistant, projector: FakeProjector
) -> AsyncGenerator[FakeAdcp]:
    """Run the ADCP side of the fake projector."""
    fake = FakeAdcp(projector)
    await fake.start()
    with patch("custom_components.polr_sony_projector.adcp.PORT", fake.port):
        yield fake
    await fake.stop()


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Add a config entry, without setting it up."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Projector",
        unique_id=UNIQUE_ID,
        data={
            CONF_HOST: HOST,
            CONF_MODEL: "VPL-VW295ES",
            CONF_SERIAL_NUMBER: "1234567",
        },
    )
    entry.add_to_hass(hass)
    return entry
