"""Data update coordinator for the Sony Projector integration."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import timedelta
import logging
import re
from typing import Any, Final, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .adcp import POWER_ON, AdcpClient, SonyProjectorAuthError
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

SIGNAL_INTERVAL: Final = timedelta(seconds=5)
# After a few failures, such as when the projector doesn't have ADCP turned on.
SIGNAL_RETRY_INTERVAL: Final = timedelta(minutes=1)
SIGNAL_FAILURES: Final = 3
_NO_SIGNAL: Final = "invalid"
# What a signal format, such as 3840x2160/60p, can look like.
_TOKEN: Final = re.compile(r"[ -~]{1,40}")

# Readable in standby too. Everything else needs the projector to be on.
STATUS_ITEMS: Final = frozenset({Item.LAMP_HOURS, Item.STATUS_ERROR})

type SonyProjectorConfigEntry = ConfigEntry[SonyProjectorData]


async def _async_command(command: Awaitable[None]) -> None:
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


@dataclass(frozen=True, kw_only=True, slots=True)
class SonyProjectorData:
    """The coordinators of a projector."""

    main: SonyProjectorCoordinator
    signal: SonyProjectorSignalCoordinator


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
        await _async_command(self.client.async_set_power(on, attempts=ATTEMPTS))
        if self.data_or_none and self.data.is_on is on:
            # Nothing changes, so don't pretend that it is starting up.
            return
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
        await _async_command(self.client.async_set(item, value, attempts=ATTEMPTS))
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
        await _async_command(self.client.async_press_key(code))


@dataclass(frozen=True, kw_only=True, slots=True)
class SignalState:
    """What the projector last reported about its inputs."""

    # Fully on. While starting up or cooling down, having no signal means nothing.
    is_on: bool = False
    # Such as 3840x2160/60p, or None without a usable signal.
    format: str | None = None
    values: dict[str, Any] = field(default_factory=dict)


class SonyProjectorSignalCoordinator(DataUpdateCoordinator[SignalState]):
    """Poll the incoming signal, more often than the rest, while the projector is on."""

    config_entry: SonyProjectorConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SonyProjectorConfigEntry,
        client: AdcpClient,
        main: SonyProjectorCoordinator,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{config_entry.title} signal",
            update_interval=SIGNAL_INTERVAL,
            always_update=False,
        )
        self.client = client
        self._main = main
        self._failures = 0

    @override
    async def _async_update_data(self) -> SignalState:
        """Fetch the signal."""
        # Not every projector has ADCP turned on, or tells Home Assistant its
        # password. The rest works without, so failures aren't logged as errors.
        if not self._main.last_update_success:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN, translation_key="projector_unavailable"
            )
        if not self._main.data.is_on:
            return SignalState()
        try:
            state = await self._async_get_state()
        except SonyProjectorAuthError as err:
            self._count_failure()
            if self.client.password:
                raise ConfigEntryAuthFailed(
                    translation_domain=DOMAIN, translation_key="invalid_password"
                ) from err
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN, translation_key="password_needed"
            ) from err
        except SonyProjectorError as err:
            self._count_failure()
            previous = self.data_or_none
            if previous and previous.is_on and self._failures == 1:
                _LOGGER.debug("Keeping the previous signal: %s", err)
                return previous
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="signal_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self._failures = 0
        self.update_interval = SIGNAL_INTERVAL
        previous = self.data_or_none
        if state.format and previous and previous.is_on and not previous.format:
            # Picture settings can only be read with a signal. Show them again.
            await self._main.async_request_refresh()
        return state

    async def _async_get_state(self) -> SignalState:
        settings = sorted(set(self.async_contexts()))
        values = await self.client.async_get("power_status", "signal", *settings)
        # Differs from the main coordinator while starting up, and right after the
        # projector was turned off with its own remote.
        if values.pop("power_status", None) != POWER_ON:
            return SignalState()
        signal = values.pop("signal", None)
        if not isinstance(signal, str) or not _TOKEN.fullmatch(signal):
            raise SonyProjectorCommandError("The projector doesn't report its signal")
        return SignalState(
            is_on=True,
            format=None if signal.casefold() == _NO_SIGNAL else signal,
            values=values,
        )

    def _count_failure(self) -> None:
        self._failures += 1
        if self._failures >= SIGNAL_FAILURES:
            self.update_interval = SIGNAL_RETRY_INTERVAL

    async def async_set_value(self, name: str, value: str) -> None:
        """Change a setting."""
        await _async_command(self.client.async_set(name, value))
        self.async_set_updated_data(
            replace(self.data, values={**self.data.values, name: value})
        )

    @callback
    def async_when_supported(self, known: bool, add: Callable[[], None]) -> None:
        """Add entities once the projector has reported its signal.

        Known entities are added right away, so that they aren't missing when Home
        Assistant starts while the projector is off.
        """
        if known or (self.data_or_none and self.data.is_on):
            add()
            return

        waiting = True

        @callback
        def _stop() -> None:
            nonlocal waiting
            if waiting:
                waiting = False
                remove()

        @callback
        def _check() -> None:
            if self.data_or_none and self.data.is_on:
                _stop()
                add()

        remove = self.async_add_listener(_check)
        self.config_entry.async_on_unload(_stop)
