"""Number platform for the Sony Projector integration."""

from typing import Final, override

from homeassistant.components.number import NumberEntity, NumberEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import Item
from .coordinator import SonyProjectorConfigEntry
from .entity import SonyProjectorItemEntity

PARALLEL_UPDATES = 1

NUMBERS: Final = (
    Item.CONTRAST,
    Item.BRIGHTNESS,
    Item.COLOR,
    Item.HUE,
    Item.SHARPNESS,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector numbers from a config entry."""
    async_add_entities(
        SonyProjectorNumber(
            entry.runtime_data.main,
            item,
            NumberEntityDescription(
                key=item.name.lower(),
                translation_key=item.name.lower(),
                native_min_value=0,
                native_max_value=100,
                native_step=1,
                entity_category=EntityCategory.CONFIG,
                entity_registry_enabled_default=False,
            ),
        )
        for item in NUMBERS
    )


class SonyProjectorNumber(SonyProjectorItemEntity, NumberEntity):
    """A picture setting with a level."""

    @property
    @override
    def native_value(self) -> int | None:
        """Return the level."""
        return self._value

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the level."""
        await self._async_set_value(int(value))
