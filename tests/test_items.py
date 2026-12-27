"""Tests for the settings, sensors and remote."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.polr_sony_projector.const import DOMAIN

from .conftest import UNIQUE_ID
from .fake_projector import POWER_ON, STANDBY, FakeProjector


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(seconds=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def _state(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state, entity_id
    return state.state


def _polled(projector: FakeProjector) -> set[int]:
    return {int.from_bytes(r[7:9]) for r in projector.requests}


async def test_states(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """Everything enabled by default has a value right after setup."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    assert {s.entity_id: s.state for s in hass.states.async_all()} == {
        "switch.projector": "on",
        "switch.projector_blank_picture": "off",
        "remote.projector_remote": "on",
        "select.projector_input": "hdmi_1",
        "select.projector_picture_preset": "cinema_film_1",
        "select.projector_aspect_ratio": "normal",
        "select.projector_hdr": "auto",
        "select.projector_motionflow": "off",
        "select.projector_lamp_control": "high",
        "sensor.projector_lamp_hours": "1234",
        "binary_sensor.projector_problem": "off",
        "binary_sensor.projector_video_signal": "on",
        "sensor.projector_signal_format": "3840x2160/60p",
        "select.projector_hdmi_1_signal_format": "enhanced",
        "select.projector_hdmi_2_signal_format": "standard",
    }


async def test_standby(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Settings need the projector to be on; lamp hours and errors don't."""
    projector.power = STANDBY
    await _setup(hass, entry)
    assert _state(hass, "select.projector_input") == STATE_UNAVAILABLE
    assert _state(hass, "sensor.projector_lamp_hours") == "1234"
    assert 0x0001 not in _polled(projector)

    projector.power = POWER_ON
    await _poll(hass, freezer)
    assert _state(hass, "select.projector_input") == "hdmi_1"

    await hass.services.async_call(
        "remote", "turn_off", {"entity_id": "remote.projector_remote"}, blocking=True
    )
    assert _state(hass, "switch.projector") == "off"
    assert _state(hass, "select.projector_input") == STATE_UNAVAILABLE
    assert _state(hass, "sensor.projector_lamp_hours") == "1234"
    await hass.services.async_call(
        "remote", "turn_on", {"entity_id": "remote.projector_remote"}, blocking=True
    )
    assert _state(hass, "switch.projector") == "on"


@pytest.mark.parametrize(
    ("domain", "service", "entity_id", "data", "item", "value", "state"),
    [
        ("select", "select_option", "input", {"option": "hdmi_2"}, 1, 3, "hdmi_2"),
        ("select", "select_option", "picture_preset", {"option": "tv"}, 2, 3, "tv"),
        ("switch", "turn_on", "blank_picture", {}, 0x30, 1, "on"),
        ("switch", "turn_off", "blank_picture", {}, 0x30, 0, "off"),
        ("number", "set_value", "contrast", {"value": 80}, 0x10, 80, "80"),
    ],
)
async def test_change(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    domain: str,
    service: str,
    entity_id: str,
    data: dict[str, str | int],
    item: int,
    value: int,
    state: str,
) -> None:
    """Changes reach the projector and show at once."""
    er.async_get(hass).async_get_or_create(
        "number",
        DOMAIN,
        f"{UNIQUE_ID}_contrast",
        suggested_object_id="projector_contrast",
        disabled_by=None,
    )
    projector.power = POWER_ON
    await _setup(hass, entry)
    entity_id = f"{domain}.projector_{entity_id}"
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )
    assert projector.items[item] == value.to_bytes(2)
    assert _state(hass, entity_id) == state


async def test_disabled_entities_are_not_polled(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """Contrast is disabled by default."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    assert 0x0002 in _polled(projector)
    assert 0x0010 not in _polled(projector)


async def test_unsupported_and_not_applicable(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """One bad item doesn't affect the rest."""
    projector.power = POWER_ON
    del projector.items[0x0059]
    projector.not_applicable = {0x0020}
    projector.items[0x007C] = b"\0\x63"
    await _setup(hass, entry)
    assert _state(hass, "switch.projector") == "on"
    assert _state(hass, "select.projector_motionflow") == STATE_UNAVAILABLE
    assert _state(hass, "select.projector_aspect_ratio") == STATE_UNAVAILABLE
    assert _state(hass, "select.projector_hdr") == STATE_UNKNOWN

    projector.requests.clear()
    projector.not_applicable = set()
    await _poll(hass, freezer)
    assert _state(hass, "select.projector_aspect_ratio") == "normal"
    assert 0x0059 not in _polled(projector)


async def test_drop_between_items_keeps_values(
    hass: HomeAssistant,
    projector: FakeProjector,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A connection that drops after the power state keeps the other values."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    handle = projector._handle

    async def _only_power(reader, writer) -> None:
        if projector.requests:
            writer.close()
        else:
            await handle(reader, writer)

    await projector.stop()
    projector.requests.clear()
    projector._handle = _only_power
    await projector.start()
    await _poll(hass, freezer)
    assert _polled(projector) == {0x0102}
    assert _state(hass, "switch.projector") == "on"
    assert _state(hass, "select.projector_input") == "hdmi_1"


async def test_problem(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """Several errors can be reported at once."""
    projector.items[0x0101] = b"\0\x48"
    await _setup(hass, entry)
    state = hass.states.get("binary_sensor.projector_problem")
    assert state
    assert state.state == "on"
    assert state.attributes["problems"] == ["temperature", "temperature_warning"]


async def test_remote(
    hass: HomeAssistant, projector: FakeProjector, entry: MockConfigEntry
) -> None:
    """Keys are sent in order."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    target = {"entity_id": "remote.projector_remote", "delay_secs": 0}
    await hass.services.async_call(
        "remote",
        "send_command",
        {**target, "command": ["menu", "down"], "num_repeats": 2},
        blocking=True,
    )
    assert projector.keys == [0x1729, 0x1736] * 2

    with pytest.raises(ServiceValidationError, match="Unknown key popcorn"):
        await hass.services.async_call(
            "remote", "send_command", {**target, "command": "popcorn"}, blocking=True
        )
    await projector.stop()
    with pytest.raises(HomeAssistantError, match="Could not reach"):
        await hass.services.async_call(
            "remote", "send_command", {**target, "command": "menu"}, blocking=True
        )
