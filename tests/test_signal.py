"""Tests for the video signal and the HDMI settings, which use ADCP."""

from datetime import timedelta
import logging

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.polr_sony_projector.const import DOMAIN

from .conftest import UNIQUE_ID
from .fake_projector import (
    COOLING,
    POWER_ON,
    STANDBY,
    START_UP,
    FakeAdcp,
    FakeProjector,
)

SIGNAL = "binary_sensor.projector_video_signal"
FORMAT = "sensor.projector_signal_format"
HDMI_1 = "select.projector_hdmi_1_signal_format"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int = 6
) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def _states(hass: HomeAssistant, *entity_ids: str) -> list[str | None]:
    states = [hass.states.get(entity_id) for entity_id in entity_ids]
    return [state.state if state else None for state in states]


async def test_dropout(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A dropout shows within seconds, and picture settings return with the signal."""
    projector.power = POWER_ON
    projector.not_applicable = {0x0020}
    await _setup(hass, entry)
    assert _states(hass, SIGNAL, FORMAT) == [STATE_ON, "3840x2160/60p"]

    adcp.values["signal"] = "Invalid"
    await _poll(hass, freezer)
    assert _states(hass, SIGNAL, FORMAT, HDMI_1) == [
        STATE_OFF,
        STATE_UNKNOWN,
        "enhanced",
    ]

    projector.not_applicable = set()
    adcp.values["signal"] = "1080/60p"
    await _poll(hass, freezer)
    assert _states(hass, SIGNAL, FORMAT) == [STATE_ON, "1080/60p"]
    await _poll(hass, freezer, 1)
    assert _states(hass, "select.projector_aspect_ratio") == ["normal"]


@pytest.mark.parametrize("power", [STANDBY, START_UP, COOLING])
async def test_not_on_is_not_a_dropout(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    power: int,
) -> None:
    """Without a picture to show, the signal is unavailable rather than lost."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    projector.power = power
    adcp.values["signal"] = "Invalid"
    # The signal is polled before the power state that the switch shows.
    await _poll(hass, freezer)
    assert _states(hass, "switch.projector", SIGNAL, FORMAT) == [
        STATE_ON,
        STATE_UNAVAILABLE,
        STATE_UNAVAILABLE,
    ]
    await _poll(hass, freezer, 31)
    assert _states(hass, SIGNAL, FORMAT) == [STATE_UNAVAILABLE] * 2


async def test_not_polled_while_off(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The entities appear when a new projector is first turned on."""
    await _setup(hass, entry)
    await _poll(hass, freezer)
    assert adcp.lines == []
    assert _states(hass, SIGNAL, FORMAT, HDMI_1) == [None] * 3

    projector.power = POWER_ON
    await _poll(hass, freezer, 31)
    await _poll(hass, freezer)
    await _poll(hass, freezer)
    assert _states(hass, SIGNAL, FORMAT, HDMI_1) == [
        STATE_ON,
        "3840x2160/60p",
        "enhanced",
    ]
    # After a restart they are there from the start.
    projector.power = STANDBY
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _states(hass, SIGNAL, FORMAT, HDMI_1) == [STATE_UNAVAILABLE] * 3


@pytest.mark.parametrize("reason", ["off", "password", "no signal command"])
async def test_without_adcp(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    reason: str,
) -> None:
    """The rest works, without extra entities, errors or a request for a password."""
    projector.power = POWER_ON
    if reason == "off":
        await adcp.stop()
    elif reason == "password":
        adcp.password = "secret"
    else:
        del adcp.values["signal"]
    await _setup(hass, entry)
    for _ in range(4):
        await _poll(hass, freezer)
    assert _states(hass, "switch.projector", SIGNAL, FORMAT, HDMI_1) == [
        STATE_ON,
        None,
        None,
        None,
    ]
    assert not hass.config_entries.flow.async_progress()
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    if reason == "no signal command":
        # Down to once a minute.
        adcp.lines.clear()
        await _poll(hass, freezer, 30)
        assert adcp.lines == []
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_failed_polls(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """One failure doesn't show; more do, and it recovers."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    adcp.drop_next = 1
    await _poll(hass, freezer)
    assert adcp.drop_next == 0
    assert _states(hass, SIGNAL) == [STATE_ON]
    # Counting the one before, this makes three in a row.
    adcp.drop_next = 2
    for _ in range(2):
        await _poll(hass, freezer)
    assert _states(hass, SIGNAL) == [STATE_UNAVAILABLE]
    await _poll(hass, freezer, 61)
    assert _states(hass, SIGNAL) == [STATE_ON]


async def test_settings(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
) -> None:
    """A setting can be changed, and what isn't enabled isn't polled."""
    projector.power = POWER_ON
    await _setup(hass, entry)
    assert not [line for line in adcp.lines if line.startswith(("dynamic", "warn"))]

    data = {"entity_id": HDMI_1, "option": "standard"}
    await hass.services.async_call("select", "select_option", data, blocking=True)
    assert adcp.values["hdmi_signal_format --hdmi1"] == "standard"
    assert adcp.values["hdmi_signal_format --hdmi2"] == "standard"
    assert _states(hass, HDMI_1) == ["standard"]

    del adcp.values["hdmi_signal_format --hdmi1"]
    with pytest.raises(HomeAssistantError, match="did not accept"):
        await hass.services.async_call("select", "select_option", data, blocking=True)


async def test_disabled_by_default(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
) -> None:
    """Signal warning and dynamic range work once enabled."""
    registry = er.async_get(hass)
    for domain, key in (
        ("binary_sensor", "signal_warning"),
        ("select", "hdmi_2_dynamic_range"),
    ):
        registry.async_get_or_create(
            domain,
            DOMAIN,
            f"{UNIQUE_ID}_{key}",
            suggested_object_id=f"projector_{key}",
            disabled_by=None,
        )
    projector.power = POWER_ON
    adcp.values["warning"] = ["signal_warn"]
    await _setup(hass, entry)
    state = hass.states.get("binary_sensor.projector_signal_warning")
    assert state
    assert state.state == STATE_ON
    assert state.attributes["warnings"] == ["signal_warn"]
    assert _states(hass, "select.projector_hdmi_2_dynamic_range") == ["limited"]
    created = registry.async_get("select.projector_hdmi_1_dynamic_range")
    assert created
    assert created.disabled
