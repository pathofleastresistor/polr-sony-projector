"""Base entity for the Sony Projector integration."""

from typing import TYPE_CHECKING, override

from homeassistant.const import CONF_MODEL
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import Item
from .const import CONF_SERIAL_NUMBER, DOMAIN, MANUFACTURER
from .coordinator import SonyProjectorCoordinator


class SonyProjectorEntity(CoordinatorEntity[SonyProjectorCoordinator]):
    """Base for projector entities."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SonyProjectorCoordinator, key: str, item: Item | None = None
    ) -> None:
        """Initialize the entity."""
        # The item is the context, so the coordinator only polls enabled entities.
        super().__init__(coordinator, item)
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


class SonyProjectorItemEntity(SonyProjectorEntity):
    """Base for entities that show one status or setting."""

    def __init__(
        self,
        coordinator: SonyProjectorCoordinator,
        item: Item,
        description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, description.key, item)
        self.entity_description = description
        self._item = item

    @property
    @override
    def available(self) -> bool:
        """Return whether the projector reports this item at the moment."""
        return super().available and self._value is not None

    @property
    def _value(self) -> int | None:
        data = self.coordinator.data_or_none
        return data.values.get(self._item) if data else None

    async def _async_set_value(self, value: int) -> None:
        await self.coordinator.async_set_value(self._item, value)
