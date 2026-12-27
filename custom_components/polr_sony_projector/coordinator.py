"""Data update coordinator for the Sony Projector integration."""

from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import Final, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .client import (
    OFF_STATUSES,
    Item,
    PowerStatus,
    SonyProjectorClient,
    SonyProjectorCommandError,
    SonyProjectorConnectionError,
    SonyProjectorError,
    SonyProjectorUnsupportedError,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL: Final = timedelta(seconds=30)
ATTEMPTS: Final = 3

# Readable in standby too. Everything else needs the projector to be on.
STATUS_ITEMS: Final = frozenset({Item.LAMP_HOURS, Item.STATUS_ERROR})

type SonyProjectorConfigEntry = ConfigEntry[SonyProjectorCoordinator]


@dataclass(frozen=True, kw_only=True, slots=True)
class ProjectorState:
    """What the projector last reported."""

    power: int
    values: dict[Item, int] = field(default_factory=dict)

    @property
    def is_on(self) -> bool:
        """Return whether the projector is on or starting up."""
        return self.power not in OFF_STATUSES


class SonyProjectorCoordinator(DataUpdateCoordinator[ProjectorState]):
    """Poll the power state, and the items that enabled entities use."""

    config_entry: SonyProjectorConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SonyProjectorConfigEntry,
        client: SonyProjectorClient,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=config_entry.title,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self.client = client
        self._unsupported: set[Item] = set()

    @override
    async def _async_update_data(self) -> ProjectorState:
        """Fetch the state of the projector."""
        # Ride out a dropped connection rather than flicker to unavailable: an
        # on -> unavailable -> off sequence is missed by on -> off triggers.
        # Before the first success there is no state to protect, so don't hold
        # up Home Assistant's startup.
        attempts = 1 if self.data_or_none is None else ATTEMPTS
        try:
            power = await self.client.async_get(Item.STATUS_POWER, attempts=attempts)
        except SonyProjectorConnectionError as err:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        except SonyProjectorCommandError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        return ProjectorState(power=power, values=await self._async_get_values(power))

    async def _async_get_values(self, power: int) -> dict[Item, int]:
        """Fetch the items in use. Trouble with one doesn't affect the power state."""
        previous = self.data_or_none.values if self.data_or_none else {}
        wanted = set(self.async_contexts()) - self._unsupported
        if power != PowerStatus.POWER_ON:
            wanted &= STATUS_ITEMS
        values: dict[Item, int] = {}
        for item in sorted(wanted):
            try:
                values[item] = await self.client.async_get(item)
            except SonyProjectorUnsupportedError:
                _LOGGER.debug("%s was rejected as unsupported", item.name)
                # Only conclude that while on, as standby may restrict what it reads.
                if power == PowerStatus.POWER_ON:
                    self._unsupported.add(item)
            except SonyProjectorConnectionError as err:
                _LOGGER.debug("Keeping previous values: %s", err)
                return {i: previous[i] for i in wanted if i in previous} | values
            except SonyProjectorCommandError as err:
                # Such as a setting that doesn't apply to the current picture, or
                # anything while the projector locks on to a new input.
                _LOGGER.debug("No value for %s: %s", item.name, err)
        return values

    async def async_set_power(self, on: bool) -> None:
        """Turn the projector on or off."""
        await self._async_command(self.client.async_set_power(on, attempts=ATTEMPTS))
        # The projector accepted the command but needs a moment to report the
        # new state. Show it now; this also pushes the next poll a full interval
        # out, so it can't read the old state and flip the switch back.
        values = self.data_or_none.values if self.data_or_none else {}
        self.async_set_updated_data(
            ProjectorState(
                power=PowerStatus.START_UP if on else PowerStatus.COOLING,
                values={i: v for i, v in values.items() if i in STATUS_ITEMS},
            )
        )

    async def async_set_value(self, item: Item, value: int) -> None:
        """Change a setting."""
        await self._async_command(self.client.async_set(item, value, attempts=ATTEMPTS))
        if item is Item.PICTURE_PRESET:
            # Each preset has its own picture settings.
            await self.async_refresh()
        else:
            self.async_set_updated_data(
                ProjectorState(
                    power=self.data.power, values={**self.data.values, item: value}
                )
            )

    async def async_press_key(self, code: int) -> None:
        """Press a key of the remote control."""
        await self._async_command(self.client.async_press_key(code))

    async def _async_command(self, command: Awaitable[None]) -> None:
        """Run a command, and raise an error that Home Assistant can show."""
        try:
            await command
        except SonyProjectorError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cannot_connect"
                if isinstance(err, SonyProjectorConnectionError)
                else "command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
