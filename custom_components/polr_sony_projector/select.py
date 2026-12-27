"""Select platform for the Sony Projector integration."""

from dataclasses import dataclass
from typing import Final, override

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import Item
from .coordinator import (
    SonyProjectorConfigEntry,
    SonyProjectorCoordinator,
    SonyProjectorSignalCoordinator,
)
from .entity import (
    SonyProjectorItemEntity,
    SonyProjectorSignalEntity,
    async_add_signal_entities,
)

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class SonyProjectorSelectDescription(SelectEntityDescription):
    """Describes a setting with a list of options."""

    item: Item
    values: dict[str, int]


# The values were tried on a VPL-VW295ES. It rejects Stretch, Impulse, Combination
# and BT.2020, at least for some pictures, but other models have them.
SELECTS: Final = (
    SonyProjectorSelectDescription(
        key="input",
        translation_key="input",
        item=Item.INPUT,
        values={
            "hdmi_1": 2,
            "hdmi_2": 3,
        },
    ),
    SonyProjectorSelectDescription(
        key="picture_preset",
        translation_key="picture_preset",
        item=Item.PICTURE_PRESET,
        values={
            "cinema_film_1": 0,
            "cinema_film_2": 1,
            "reference": 2,
            "tv": 3,
            "photo": 4,
            "game": 5,
            "bright_cinema": 6,
            "bright_tv": 7,
            "user": 8,
        },
    ),
    SonyProjectorSelectDescription(
        key="aspect_ratio",
        translation_key="aspect_ratio",
        item=Item.ASPECT_RATIO,
        values={
            "normal": 1,
            "v_stretch": 11,
            "zoom_1_85": 12,
            "zoom_2_35": 13,
            "stretch": 14,
            "squeeze": 15,
        },
    ),
    SonyProjectorSelectDescription(
        key="hdr",
        translation_key="hdr",
        item=Item.HDR,
        values={
            "auto": 2,
            "hdr10": 1,
            "hdr_reference": 4,
            "hlg": 3,
            "off": 0,
        },
        entity_category=EntityCategory.CONFIG,
    ),
    SonyProjectorSelectDescription(
        key="motionflow",
        translation_key="motionflow",
        item=Item.MOTIONFLOW,
        values={
            "off": 0,
            "smooth_high": 1,
            "smooth_low": 2,
            "impulse": 3,
            "combination": 4,
            "true_cinema": 5,
        },
        entity_category=EntityCategory.CONFIG,
    ),
    SonyProjectorSelectDescription(
        key="lamp_control",
        translation_key="lamp_control",
        item=Item.LAMP_CONTROL,
        values={
            "low": 0,
            "high": 1,
        },
        entity_category=EntityCategory.CONFIG,
    ),
    SonyProjectorSelectDescription(
        key="contrast_enhancer",
        translation_key="contrast_enhancer",
        item=Item.CONTRAST_ENHANCER,
        values={
            "off": 0,
            "low": 1,
            "middle": 3,
            "high": 2,
        },
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    SonyProjectorSelectDescription(
        key="color_temperature",
        translation_key="color_temperature",
        item=Item.COLOR_TEMPERATURE,
        values={
            "d93": 0,
            "d75": 1,
            "d65": 2,
            "d55": 9,
            "custom_1": 3,
            "custom_2": 4,
            "custom_3": 5,
            "custom_4": 6,
            "custom_5": 8,
        },
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    SonyProjectorSelectDescription(
        key="color_space",
        translation_key="color_space",
        item=Item.COLOR_SPACE,
        values={
            "bt709": 0,
            "bt2020": 8,
            "color_space_1": 3,
            "color_space_2": 4,
            "color_space_3": 5,
            "custom": 6,
        },
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    SonyProjectorSelectDescription(
        key="gamma_correction",
        translation_key="gamma_correction",
        item=Item.GAMMA_CORRECTION,
        values={
            "off": 0,
            "gamma_1_8": 1,
            "gamma_2_0": 2,
            "gamma_2_1": 3,
            "gamma_2_2": 4,
            "gamma_2_4": 5,
            "gamma_2_6": 6,
            "gamma_7": 7,
            "gamma_8": 8,
            "gamma_9": 9,
            "gamma_10": 10,
        },
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    SonyProjectorSelectDescription(
        key="noise_reduction",
        translation_key="noise_reduction",
        item=Item.NOISE_REDUCTION,
        values={
            "off": 0,
            "low": 1,
            "middle": 2,
            "high": 3,
            "auto": 4,
        },
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)


@dataclass(frozen=True, kw_only=True)
class SonyProjectorInputSelectDescription(SelectEntityDescription):
    """Describes a setting of one HDMI input, which only ADCP has."""

    command: str


INPUT_SELECTS: Final = tuple(
    SonyProjectorInputSelectDescription(
        key=f"hdmi_{number}_{key}",
        translation_key=f"hdmi_{key}",
        translation_placeholders={"input": f"HDMI {number}"},
        command=f"{command} --hdmi{number}",
        options=options,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=enabled,
    )
    for key, command, options, enabled in (
        ("signal_format", "hdmi_signal_format", ["standard", "enhanced"], True),
        ("dynamic_range", "dynamic_range", ["auto", "limited", "full"], False),
    )
    for number in (1, 2)
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonyProjectorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the projector selects from a config entry."""
    async_add_entities(
        SonyProjectorSelect(entry.runtime_data.main, description)
        for description in SELECTS
    )
    signal = entry.runtime_data.signal
    async_add_signal_entities(
        signal,
        async_add_entities,
        lambda: [
            SonyProjectorInputSelect(signal, description)
            for description in INPUT_SELECTS
        ],
    )


class SonyProjectorSelect(SonyProjectorItemEntity, SelectEntity):
    """A setting with a list of options."""

    entity_description: SonyProjectorSelectDescription

    def __init__(
        self,
        coordinator: SonyProjectorCoordinator,
        description: SonyProjectorSelectDescription,
    ) -> None:
        """Initialize the select."""
        super().__init__(coordinator, description.item, description)
        self._attr_options = list(description.values)
        self._names = {value: name for name, value in description.values.items()}

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected option, or None for one this integration doesn't know."""
        return None if self._value is None else self._names.get(self._value)

    @override
    async def async_select_option(self, option: str) -> None:
        """Select an option."""
        await self._async_set_value(self.entity_description.values[option])


class SonyProjectorInputSelect(SonyProjectorSignalEntity, SelectEntity):
    """A setting of one HDMI input."""

    entity_description: SonyProjectorInputSelectDescription

    def __init__(
        self,
        coordinator: SonyProjectorSignalCoordinator,
        description: SonyProjectorInputSelectDescription,
    ) -> None:
        """Initialize the select."""
        super().__init__(coordinator, description, description.command)

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected option, or None for one this integration doesn't know."""
        return self._value if self._value in self.options else None

    @override
    async def async_select_option(self, option: str) -> None:
        """Select an option."""
        await self.coordinator.async_set_value(self.entity_description.command, option)
