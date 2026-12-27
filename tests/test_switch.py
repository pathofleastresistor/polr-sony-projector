"""Tests for the switch, including outages."""

from datetime import timedelta
import logging

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
)
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.polr_sony_projector.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import HOST, UNIQUE_ID
from .fake_projector import COOLING, POWER_ON, STANDBY, FakeProjector

ENTITY_ID = "switch.projector"


def _state(hass: HomeAssistant) -> str:
    state = hass.states.get(ENTITY_ID)
    assert state
    return state.state


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _wait(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int = 31
) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_entity_and_device(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """The switch keeps the name of its device."""
    await _setup(hass, entry)
    assert _state(hass) == STATE_OFF
    registered = er.async_get(hass).async_get(ENTITY_ID)
    assert registered
    assert registered.unique_id == f"{UNIQUE_ID}_power"
    device = dr.async_get(hass).async_get(registered.device_id)
    assert device
    assert (device.manufacturer, device.model, device.serial_number) == (
        "Sony",
        "VPL-VW295ES",
        "1234567",
    )
    assert (dr.CONNECTION_NETWORK_MAC, UNIQUE_ID) in device.connections


async def test_starts_while_offline_and_recovers(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The case that broke the core integration on a power outage."""
    await projector.stop()
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert _state(hass) == STATE_UNAVAILABLE

    for _ in range(5):
        await _wait(hass, freezer)
    assert _state(hass) == STATE_UNAVAILABLE

    projector.power = POWER_ON
    await projector.start()
    await _wait(hass, freezer)
    assert _state(hass) == STATE_ON
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


async def test_goes_offline_and_recovers(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An outage while running is logged once and recovers."""
    caplog.set_level(logging.INFO)
    await _setup(hass, entry)
    await projector.stop()
    for _ in range(3):
        await _wait(hass, freezer)
    assert _state(hass) == STATE_UNAVAILABLE
    assert caplog.text.count("Projector is unavailable") == 1

    await projector.start()
    await _wait(hass, freezer)
    assert _state(hass) == STATE_OFF
    assert caplog.text.count("Fetching Projector data recovered") == 1


async def test_dropped_connections_do_not_flicker(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Automations see on -> off, without unavailable in between."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    events = async_capture_events(hass, "state_changed")
    projector.power = COOLING
    projector.drop_next = 2
    await _wait(hass, freezer)
    changes = [
        (e.data["old_state"].state, e.data["new_state"].state)
        for e in events
        if e.data["entity_id"] == ENTITY_ID
    ]
    assert changes == [(STATE_ON, STATE_OFF)]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (0, STATE_OFF),
        (1, STATE_ON),
        (2, STATE_ON),
        (3, STATE_ON),
        (4, STATE_OFF),
        (5, STATE_OFF),
    ],
)
async def test_power_statuses(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    status: int,
    expected: str,
) -> None:
    """Every status maps the way the core integration maps it."""
    projector.power = status
    await _setup(hass, entry)
    assert _state(hass) == expected


@pytest.mark.parametrize(
    ("service", "before", "payload", "expected"),
    [
        ("turn_on", STANDBY, "0001", STATE_ON),
        ("turn_off", POWER_ON, "0000", STATE_OFF),
    ],
)
async def test_commands(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    service: str,
    before: int,
    payload: str,
    expected: str,
) -> None:
    """Commands send the same bytes as pySDCP and show at once."""
    projector.power = before
    await _setup(hass, entry)
    projector.requests.clear()
    await hass.services.async_call(
        "switch", service, {"entity_id": ENTITY_ID}, blocking=True
    )
    assert [r.hex() for r in projector.requests] == [f"020a534f4e5900013002{payload}"]
    assert _state(hass) == expected


async def test_command_errors(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """A failed command raises and leaves the state alone."""
    await _setup(hass, entry)
    projector.reject = True
    with pytest.raises(HomeAssistantError, match="did not accept"):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": ENTITY_ID}, blocking=True
        )
    await projector.stop()
    with pytest.raises(HomeAssistantError, match="Could not reach"):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": ENTITY_ID}, blocking=True
        )
    assert _state(hass) == STATE_OFF


async def test_rejected_poll_is_unavailable(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A projector that answers with an error is unavailable."""
    await _setup(hass, entry)
    projector.reject = True
    await _wait(hass, freezer)
    assert _state(hass) == STATE_UNAVAILABLE


async def test_unload_and_diagnostics(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """Diagnostics hide what identifies the device; unloading works."""
    await _setup(hass, entry)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["power"] == STANDBY
    assert HOST not in str(result)
    assert "1234567" not in str(result)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
