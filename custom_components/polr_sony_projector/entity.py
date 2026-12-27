"""Base entity for the Sony Projector integration."""

from typing import TYPE_CHECKING

from homeassistant.const import CONF_MODEL
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SERIAL_NUMBER, DOMAIN, MANUFACTURER
from .coordinator import SonyProjectorCoordinator


class SonyProjectorEntity(CoordinatorEntity[SonyProjectorCoordinator]):
    """Base for projector entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SonyProjectorCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        if TYPE_CHECKING:
            assert entry.unique_id is not None
        # The entry's unique ID is the projector's MAC address.
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            connections={(CONNECTION_NETWORK_MAC, entry.unique_id)},
            manufacturer=MANUFACTURER,
            model=entry.data[CONF_MODEL],
            name=entry.title,
            serial_number=entry.data[CONF_SERIAL_NUMBER],
        )
