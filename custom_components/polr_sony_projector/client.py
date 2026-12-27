"""Async client for Sony projectors using SDCP (Simple Display Control Protocol).

Replaces the blocking pySDCP library used by the integration in Home Assistant
Core. A projector is addressed with one short TCP connection per request:

    request:   version, category, community (4), action, item (2), length, data
    response:  version, category, community (4), result, item (2), length, data
"""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from enum import IntEnum
import logging
from typing import Final

_LOGGER = logging.getLogger(__name__)

PORT: Final = 53484
TIMEOUT: Final = 5
RETRY_DELAY: Final = 2

_VERSION: Final = 2
_CATEGORY_PROJECTOR: Final = 10
_COMMUNITY: Final = b"SONY"
_PREFIX: Final = bytes((_VERSION, _CATEGORY_PROJECTOR)) + _COMMUNITY
_HEADER_LENGTH: Final = 10


class _Action(IntEnum):
    SET = 0x00
    GET = 0x01


class Item(IntEnum):
    """Item numbers. Settings can be read and written while the projector is on."""

    INPUT = 0x0001
    PICTURE_PRESET = 0x0002
    CONTRAST = 0x0010
    BRIGHTNESS = 0x0011
    COLOR = 0x0012
    HUE = 0x0013
    SHARPNESS = 0x0014
    COLOR_TEMPERATURE = 0x0017
    LAMP_CONTROL = 0x001A
    CONTRAST_ENHANCER = 0x001C
    ASPECT_RATIO = 0x0020
    GAMMA_CORRECTION = 0x0022
    NOISE_REDUCTION = 0x0025
    PICTURE_MUTING = 0x0030
    COLOR_SPACE = 0x003B
    MOTIONFLOW = 0x0059
    REALITY_CREATION = 0x0067
    HDR = 0x007C
    INPUT_LAG_REDUCTION = 0x0099

    STATUS_ERROR = 0x0101
    STATUS_POWER = 0x0102
    LAMP_HOURS = 0x0113
    SET_POWER = 0x0130

    MODEL_NAME = 0x8001
    SERIAL_NUMBER = 0x8002
    MAC_ADDRESS = 0x9000


class PowerStatus(IntEnum):
    """Power status as reported by the projector."""

    STANDBY = 0
    START_UP = 1
    START_UP_LAMP = 2
    POWER_ON = 3
    COOLING = 4
    COOLING2 = 5


# Error codes for items that a model doesn't have, as opposed to items that only
# don't apply to the current picture.
_UNSUPPORTED_ERRORS: Final = frozenset({b"\x01\x01", b"\x01\x02"})

OFF_STATUSES: Final = frozenset(
    {PowerStatus.STANDBY, PowerStatus.COOLING, PowerStatus.COOLING2}
)


class SonyProjectorError(Exception):
    """Base error for the projector client."""


class SonyProjectorConnectionError(SonyProjectorError):
    """The projector could not be reached."""


class SonyProjectorCommandError(SonyProjectorError):
    """The projector answered, but rejected the request or sent nonsense."""


class SonyProjectorUnsupportedError(SonyProjectorCommandError):
    """The projector model doesn't have the requested item."""


@dataclass(frozen=True, kw_only=True, slots=True)
class ProjectorInfo:
    """Fixed details that identify a projector."""

    mac_address: str
    model: str
    serial_number: str


def _request(action: _Action, item: int, data: bytes = b"") -> bytes:
    """Return the bytes of a request."""
    return _PREFIX + bytes((action,)) + item.to_bytes(2) + bytes((len(data),)) + data


class SonyProjectorClient:
    """Talk to one projector."""

    def __init__(self, host: str) -> None:
        """Initialize the client."""
        self.host = host
        # Requests go one at a time, so a command never overlaps a poll.
        self._lock = asyncio.Lock()

    async def async_get_info(self) -> ProjectorInfo:
        """Return the details that identify the projector."""
        mac_address = await self._async_request(_Action.GET, Item.MAC_ADDRESS)
        model = await self._async_request(_Action.GET, Item.MODEL_NAME)
        serial_number = await self._async_request(_Action.GET, Item.SERIAL_NUMBER)
        if len(mac_address) != 6 or not any(mac_address):
            raise SonyProjectorCommandError("Projector did not report a MAC address")
        return ProjectorInfo(
            mac_address=mac_address.hex(":"),
            model=model.rstrip(b"\0").decode("ascii", errors="replace"),
            serial_number=str(int.from_bytes(serial_number)),
        )

    async def async_get(self, item: Item, *, attempts: int = 1) -> int:
        """Return the value of a status or setting."""
        data = await self._async_request(_Action.GET, item, attempts=attempts)
        if not data:
            raise SonyProjectorCommandError(f"Projector sent no value for 0x{item:04x}")
        return int.from_bytes(data)

    async def async_set(self, item: Item, value: int, *, attempts: int = 1) -> None:
        """Change a setting."""
        await self._async_request(
            _Action.SET, item, value.to_bytes(2), attempts=attempts
        )

    async def async_set_power(self, on: bool, *, attempts: int = 1) -> None:
        """Turn the projector on or off."""
        await self._async_request(
            _Action.SET,
            Item.SET_POWER,
            int(on).to_bytes(2),
            attempts=attempts,
        )

    async def async_press_key(self, code: int) -> None:
        """Press a key of the remote control. The projector doesn't confirm it."""
        async with self._lock:
            try:
                async with asyncio.timeout(TIMEOUT):
                    _, writer = await asyncio.open_connection(self.host, PORT)
                    try:
                        writer.write(_request(_Action.SET, code))
                        await writer.drain()
                    finally:
                        writer.close()
                        with suppress(OSError):
                            await writer.wait_closed()
            except (TimeoutError, OSError) as err:
                raise SonyProjectorConnectionError(
                    f"Connection to {self.host} failed: {err}"
                ) from err

    async def _async_request(
        self, action: _Action, item: Item, data: bytes = b"", *, attempts: int = 1
    ) -> bytes:
        """Send a request, trying again if the projector can't be reached."""
        async with self._lock:
            for attempt in range(1, attempts + 1):
                try:
                    return await self._async_exchange(action, item, data)
                except SonyProjectorConnectionError as err:
                    if attempt == attempts:
                        raise
                    _LOGGER.debug("Attempt %s/%s failed: %s", attempt, attempts, err)
                    await asyncio.sleep(RETRY_DELAY)
        raise ValueError("attempts must be at least 1")

    async def _async_exchange(self, action: _Action, item: Item, data: bytes) -> bytes:
        """Send one request over its own connection and return the answer's data."""
        try:
            async with asyncio.timeout(TIMEOUT):
                reader, writer = await asyncio.open_connection(self.host, PORT)
                try:
                    writer.write(_request(action, item, data))
                    await writer.drain()
                    header = await reader.readexactly(_HEADER_LENGTH)
                    answer = await reader.readexactly(header[9])
                finally:
                    writer.close()
                    with suppress(OSError):
                        await writer.wait_closed()
        except TimeoutError as err:
            raise SonyProjectorConnectionError(
                f"No answer from {self.host} within {TIMEOUT} seconds"
            ) from err
        except (OSError, asyncio.IncompleteReadError) as err:
            raise SonyProjectorConnectionError(
                f"Connection to {self.host} failed: {err}"
            ) from err

        if header[:6] != _PREFIX or header[7:9] != item.to_bytes(2):
            raise SonyProjectorCommandError(
                f"Unexpected answer to 0x{item:04x}: {header.hex()}"
            )
        if header[6] != 1:
            error = (
                SonyProjectorUnsupportedError
                if answer in _UNSUPPORTED_ERRORS
                else SonyProjectorCommandError
            )
            raise error(f"Projector rejected 0x{item:04x} with error 0x{answer.hex()}")
        return answer
