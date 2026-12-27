"""The Sony Projector integration."""

from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant

from .client import SonyProjectorClient
from .coordinator import SonyProjectorConfigEntry, SonyProjectorCoordinator

PLATFORMS = [Platform.SWITCH]


async def async_setup_entry(
    hass: HomeAssistant, entry: SonyProjectorConfigEntry
) -> None:
    """Set up a projector from a config entry."""
    coordinator = SonyProjectorCoordinator(
        hass, entry, SonyProjectorClient(entry.data[CONF_HOST])
    )
    # Deliberately not async_config_entry_first_refresh: if the projector or the
    # network is down, still create the switch as unavailable and keep polling.
    # It then recovers within one update interval, where a setup retry backs off
    # to 10 minutes and leaves automations without an entity in the meantime.
    await coordinator.async_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant, entry: SonyProjectorConfigEntry
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
