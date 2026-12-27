"""Tests against a device that misbehaves on purpose.

SDCP and ADCP have no encryption and don't prove who answers, so anything on the
network could pose as the projector. That must not get further than an error.
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
import logging
from unittest.mock import patch

from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.polr_sony_projector.adcp import (
    AdcpClient,
    SonyProjectorAuthError,
)
from custom_components.polr_sony_projector.client import (
    Item,
    SonyProjectorClient,
    SonyProjectorError,
)

from .conftest import HOST
from .fake_projector import POWER_ON, FakeAdcp, FakeProjector

type Serve = Callable[[bytes], Awaitable[list[bytes]]]


@pytest.fixture
async def serve(hass: HomeAssistant, socket_enabled: None) -> AsyncGenerator[Serve]:
    """Answer every connection with the same bytes, and record what is received."""
    servers: list[asyncio.Server] = []
    patches = []

    async def _serve(answer: bytes) -> list[bytes]:
        received: list[bytes] = []

        async def _handle(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            try:
                writer.write(answer)
                await writer.drain()
                while data := await reader.read(1000):
                    received.append(data)
            except OSError:
                pass
            finally:
                writer.close()

        server = await asyncio.start_server(_handle, HOST, 0)
        servers.append(server)
        port = server.sockets[0].getsockname()[1]
        for module in ("adcp", "client"):
            patcher = patch(
                f"custom_components.polr_sony_projector.{module}.PORT", port
            )
            patcher.start()
            patches.append(patcher)
        return received

    with (
        patch("custom_components.polr_sony_projector.adcp.TIMEOUT", 0.5),
        patch("custom_components.polr_sony_projector.client.TIMEOUT", 0.5),
    ):
        yield _serve
    for patcher in reversed(patches):
        patcher.stop()
    for server in servers:
        server.close()


@pytest.mark.parametrize(
    "answer",
    [
        b"",
        b"\r\n",
        b"NOKEY\r\n",
        b"NOKEY\r\n\r\n",
        b"NOKEY\r\n" + b"\xff" * 100 + b"\r\n",
        b"NOKEY\r\n" + b"[" * 60000 + b"\r\n",
        b"NOKEY\r\n" + b"9" * 60000 + b"\r\n",
        b"NOKEY\r\n" + b"x" * 200000,
        b"x" * 200000,
    ],
    ids=lambda answer: f"{answer[:12]!r}x{len(answer)}",
)
async def test_adcp_garbage(serve: Serve, answer: bytes) -> None:
    """Garbage ends in one of the client's own errors, with a short message."""
    await serve(answer)
    with pytest.raises(SonyProjectorError) as err:
        await AdcpClient(HOST).async_get("signal")
    assert len(str(err.value)) < 300
    assert str(err.value).isprintable()


@pytest.mark.parametrize(
    "answer",
    [
        b"",
        b"\x02\x0aSONY\x01\x01\x02\xff",
        b"\x02\x0aSONY\x01\x01\x02\x00",
        b"\xff" * 300,
        bytes(300),
    ],
)
async def test_sdcp_garbage(serve: Serve, answer: bytes) -> None:
    """The same for the other protocol."""
    await serve(answer)
    with pytest.raises(SonyProjectorError) as err:
        await SonyProjectorClient(HOST).async_get(Item.STATUS_POWER)
    assert len(str(err.value)) < 300


@pytest.mark.parametrize("greeting", [b"err_auth", b"", b"please log in", b"a" * 5000])
async def test_password_only_answers_a_nonce(serve: Serve, greeting: bytes) -> None:
    """Nothing derived from the password goes to something that isn't ADCP."""
    received = await serve(greeting + b"\r\n")
    with pytest.raises(SonyProjectorError):
        await AdcpClient(HOST, "secret").async_get("signal")
    await asyncio.sleep(0.05)
    assert received == []


async def test_password_is_never_sent(serve: Serve) -> None:
    """A device that asks gets a digest."""
    received = await serve(b"1a2b3c4d\r\nerr_auth\r\n")
    with pytest.raises(SonyProjectorAuthError) as err:
        await AdcpClient(HOST, "secret").async_get("signal")
    await asyncio.sleep(0.05)
    assert b"secret" not in b"".join(received)
    assert "secret" not in str(err.value)


@pytest.mark.parametrize(
    ("signal", "warning"),
    [
        ("x" * 5000, 5),
        ("\x1b[31m<script>", {"a": 1}),
        (["3840x2160/60p"], [["nested"], 7, "y" * 5000]),
        (None, "text"),
    ],
)
async def test_wrong_types(
    hass: HomeAssistant,
    projector: FakeProjector,
    adcp: FakeAdcp,
    entry: MockConfigEntry,
    entity_registry_enabled_by_default: None,
    caplog: pytest.LogCaptureFixture,
    signal: object,
    warning: object,
) -> None:
    """Valid JSON of the wrong kind neither breaks entities nor fills the log."""
    projector.power = POWER_ON
    adcp.values["signal"] = signal
    adcp.values["warning"] = warning
    adcp.values["hdmi_signal_format --hdmi1"] = {"a": []}
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_PASSWORD: "secret"}
    )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get("switch.projector")
    assert state
    assert state.state == "on"
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    ours = [r for r in caplog.records if "polr_sony" in r.name]
    assert all(len(r.getMessage()) < 500 for r in ours)
    assert "secret" not in caplog.text
    for state in hass.states.async_all():
        assert len(str(state.attributes)) < 2000
