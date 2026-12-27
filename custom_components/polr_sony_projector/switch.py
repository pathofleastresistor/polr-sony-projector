"""Switch platform for the Sony Projector integration."""

from typing import Any, override

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SonyProjectorConfigEntry, SonyProjectorCoordinator
from .entity import SonyProjectorEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector switch from a config entry."""
    async_add_entities([SonyProjectorSwitch(entry.runtime_data)])


class SonyProjectorSwitch(SonyProjectorEntity, SwitchEntity):
    """Power switch of a projector."""

    _attr_name = None
    _attr_translation_key = "power"

    def __init__(self, coordinator: SonyProjectorCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, "power")

    @property
    @override
    def is_on(self) -> bool | None:
        """Return whether the projector is on."""
        return self.coordinator.data_or_none

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the projector on."""
        await self.coordinator.async_set_power(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the projector off."""
        await self.coordinator.async_set_power(False)
