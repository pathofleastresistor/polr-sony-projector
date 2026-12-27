"""Binary sensor platform for the Sony Projector integration."""

from typing import Any, Final, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import Item
from .coordinator import SonyProjectorConfigEntry
from .entity import SonyProjectorItemEntity

PARALLEL_UPDATES = 0

# The status is a set of flags: several can be raised at once.
PROBLEMS: Final = {
    0x01: "lamp",
    0x02: "fan",
    0x04: "cover",
    0x08: "temperature",
    0x10: "5v_power",
    0x20: "power",
    0x40: "temperature_warning",
}

PROBLEM: Final = BinarySensorEntityDescription(
    key="problem",
    device_class=BinarySensorDeviceClass.PROBLEM,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector binary sensor from a config entry."""
    async_add_entities(
        [SonyProjectorProblem(entry.runtime_data, Item.STATUS_ERROR, PROBLEM)]
    )


class SonyProjectorProblem(SonyProjectorItemEntity, BinarySensorEntity):
    """Whether the projector reports an error."""

    @property
    @override
    def is_on(self) -> bool:
        """Return whether there is an error."""
        return bool(self._value)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what the errors are about."""
        value = self._value or 0
        return {"problems": [name for flag, name in PROBLEMS.items() if value & flag]}
