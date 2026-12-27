"""Base entity for the Sony Projector integration."""

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, override

from homeassistant.components.binary_sensor import DOMAIN as BINARY_SENSOR_DOMAIN
from homeassistant.const import CONF_MODEL
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import Item
from .const import CONF_SERIAL_NUMBER, DOMAIN, MANUFACTURER, VIDEO_SIGNAL_KEY
from .coordinator import SonyProjectorCoordinator, SonyProjectorSignalCoordinator


class SonyProjectorEntity[
    CoordinatorT: SonyProjectorCoordinator | SonyProjectorSignalCoordinator
](CoordinatorEntity[CoordinatorT]):
    """Base for projector entities."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: CoordinatorT, key: str, context: Item | str | None = None
    ) -> None:
        """Initialize the entity."""
        # The context is what to poll, so the coordinator only polls enabled entities.
        super().__init__(coordinator, context)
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


class SonyProjectorItemEntity(SonyProjectorEntity[SonyProjectorCoordinator]):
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


class SonyProjectorSignalEntity(SonyProjectorEntity[SonyProjectorSignalCoordinator]):
    """Base for entities about the inputs, which only exist with ADCP."""

    def __init__(
        self,
        coordinator: SonyProjectorSignalCoordinator,
        description: EntityDescription,
        command: str | None = None,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, description.key, command)
        self.entity_description = description
        self._command = command

    @property
    @override
    def available(self) -> bool:
        """Return whether the projector is on, and reports this."""
        return (
            super().available
            and self.coordinator.data.is_on
            and (self._command is None or self._value is not None)
        )

    @property
    def _value(self) -> Any:
        data = self.coordinator.data_or_none
        return data.values.get(self._command) if data and self._command else None


@callback
def async_add_signal_entities(
    coordinator: SonyProjectorSignalCoordinator,
    async_add_entities: AddConfigEntryEntitiesCallback,
    create: Callable[[], Iterable[Entity]],
) -> None:
    """Add entities that need ADCP, if and when it turns out to work."""
    entry = coordinator.config_entry
    known = er.async_get(coordinator.hass).async_get_entity_id(
        BINARY_SENSOR_DOMAIN, DOMAIN, f"{entry.unique_id}_{VIDEO_SIGNAL_KEY}"
    )
    coordinator.async_when_supported(
        known is not None, lambda: async_add_entities(create())
    )
