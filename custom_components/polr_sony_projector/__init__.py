"""The Sony Projector integration."""

from homeassistant.const import CONF_HOST, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant

from .adcp import AdcpClient
from .client import SonyProjectorClient
from .coordinator import (
    SonyProjectorConfigEntry,
    SonyProjectorCoordinator,
    SonyProjectorData,
    SonyProjectorSignalCoordinator,
)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.REMOTE,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(
    hass: HomeAssistant, entry: SonyProjectorConfigEntry
) -> None:
    """Set up a projector from a config entry."""
    coordinator = SonyProjectorCoordinator(
        hass, entry, SonyProjectorClient(entry.data[CONF_HOST])
    )
    # Deliberately not async_config_entry_first_refresh: if the projector or the
    # network is down, still create the entities as unavailable and keep polling.
    # It then recovers within one update interval, where a setup retry backs off
    # to 10 minutes and leaves automations without an entity in the meantime.
    await coordinator.async_refresh()

    signal = SonyProjectorSignalCoordinator(
        hass,
        entry,
        AdcpClient(entry.data[CONF_HOST], entry.data.get(CONF_PASSWORD)),
        coordinator,
    )
    await signal.async_refresh()

    entry.runtime_data = SonyProjectorData(main=coordinator, signal=signal)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Only what enabled entities use is polled, and now those are known.
    if coordinator.last_update_success:
        await coordinator.async_refresh()
        await signal.async_refresh()


async def async_unload_entry(
    hass: HomeAssistant, entry: SonyProjectorConfigEntry
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
