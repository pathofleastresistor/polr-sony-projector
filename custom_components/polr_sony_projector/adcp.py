"""Client for Sony projectors using ADCP (Advanced Display Control Protocol).

SDCP, which the rest of the integration uses, can't tell whether the projector
receives a picture. ADCP can. It is a line based protocol: the projector greets
with NOKEY, or with a nonce when it wants a password, and then answers each
line with one line. It serves one request at a time, for all clients together.
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
import hashlib
import json
import re
from typing import Any, Final

from .client import (
    TIMEOUT,
    SonyProjectorCommandError,
    SonyProjectorConnectionError,
    SonyProjectorError,
)

PORT: Final = 53595

POWER_ON: Final = "on"
_NO_PASSWORD: Final = "NOKEY"
_ERROR: Final = "err_"
# Nothing proves that it is the projector that answers, so don't trust the answers.
_NONCE: Final = re.compile(r"[0-9a-fA-F]{1,64}")
_MAX_LINE: Final = 4096

type _Send = Callable[[str], Awaitable[str]]


class SonyProjectorAuthError(SonyProjectorError):
    """The projector wants a password, or a different one."""


class AdcpClient:
    """Talk to one projector."""

    def __init__(self, host: str, password: str | None = None) -> None:
        """Initialize the client."""
        self.host = host
        self.password = password

    async def async_check(self) -> None:
        """Raise if the projector doesn't accept the connection."""
        await self.async_get("power_status")

    async def async_get(self, *names: str) -> dict[str, Any]:
        """Return values, without those that the projector doesn't have right now."""

        async def _get(send: _Send) -> dict[str, Any]:
            answers = {name: await send(f"{name} ?") for name in names}
            return {
                name: _parse(name, answer)
                for name, answer in answers.items()
                if not answer.startswith(_ERROR)
            }

        return await self._async_session(_get)

    async def async_set(self, name: str, value: str) -> None:
        """Change a setting."""

        async def _set(send: _Send) -> None:
            if (answer := await send(f'{name} "{value}"')) != "ok":
                raise SonyProjectorCommandError(
                    f"Projector answered {_shorten(answer)} to {name} {value}"
                )

        await self._async_session(_set)

    async def _async_session[T](self, talk: Callable[[_Send], Awaitable[T]]) -> T:
        """Connect, log in and talk."""
        try:
            async with asyncio.timeout(TIMEOUT):
                reader, writer = await asyncio.open_connection(
                    self.host, PORT, limit=_MAX_LINE
                )

                async def _send(line: str) -> str:
                    writer.write(f"{line}\r\n".encode())
                    await writer.drain()
                    return await _async_read_line(reader)

                try:
                    await self._async_log_in(await _async_read_line(reader), _send)
                    return await talk(_send)
                finally:
                    writer.close()
                    with suppress(OSError):
                        await writer.wait_closed()
        except TimeoutError as err:
            raise SonyProjectorConnectionError(
                f"No ADCP answer from {self.host} within {TIMEOUT} seconds"
            ) from err
        except OSError as err:
            raise SonyProjectorConnectionError(
                f"ADCP connection to {self.host} failed: {err}"
            ) from err

    async def _async_log_in(self, greeting: str, send: _Send) -> None:
        if greeting == _NO_PASSWORD:
            return
        if not _NONCE.fullmatch(greeting):
            # Don't give a digest of the password to something that isn't ADCP.
            raise SonyProjectorCommandError(
                f"Unexpected ADCP greeting {_shorten(greeting)}"
            )
        if not self.password:
            raise SonyProjectorAuthError("The projector asks for its ADCP password")
        digest = hashlib.sha256((greeting + self.password).encode()).hexdigest()
        if await send(digest) != "OK":
            raise SonyProjectorAuthError("The projector rejected the ADCP password")


async def _async_read_line(reader: asyncio.StreamReader) -> str:
    try:
        line = await reader.readline()
    except ValueError as err:
        raise SonyProjectorCommandError("Projector sent an endless line") from err
    if not line.endswith(b"\n"):
        raise ConnectionResetError("closed by the projector")
    return line.decode("ascii", errors="replace").strip()


def _parse(name: str, answer: str) -> Any:
    try:
        return json.loads(answer)
    except (ValueError, RecursionError) as err:
        raise SonyProjectorCommandError(
            f"Projector answered {_shorten(answer)} to {name}"
        ) from err


def _shorten(answer: str) -> str:
    """Return an answer in a form that is safe to log and show."""
    return ascii(answer)[:60]
