"""Sensor platform for the Sony Projector integration."""

from typing import Final, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import Item
from .coordinator import SonyProjectorConfigEntry
from .entity import SonyProjectorItemEntity

PARALLEL_UPDATES = 0

LAMP_HOURS: Final = SensorEntityDescription(
    key="lamp_hours",
    translation_key="lamp_hours",
    device_class=SensorDeviceClass.DURATION,
    native_unit_of_measurement=UnitOfTime.HOURS,
    # Goes back to zero with a new lamp.
    state_class=SensorStateClass.TOTAL_INCREASING,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector sensor from a config entry."""
    async_add_entities(
        [SonyProjectorSensor(entry.runtime_data, Item.LAMP_HOURS, LAMP_HOURS)]
    )


class SonyProjectorSensor(SonyProjectorItemEntity, SensorEntity):
    """A number the projector reports."""

    @property
    @override
    def native_value(self) -> int | None:
        """Return the number."""
        return self._value
