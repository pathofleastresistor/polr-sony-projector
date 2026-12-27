"""Tests for the SDCP client."""

import asyncio
from unittest.mock import patch

import pytest

from custom_components.polr_sony_projector.client import (
    Item,
    SonyProjectorClient,
    SonyProjectorCommandError,
    SonyProjectorConnectionError,
)

from .conftest import HOST
from .fake_projector import FakeProjector


async def test_silent_projector_times_out(projector: FakeProjector) -> None:
    """A projector that accepts the connection but never answers."""

    async def _hang(*_: object) -> None:
        await asyncio.sleep(1)

    with (
        patch.object(projector, "_handle", _hang),
        patch("custom_components.polr_sony_projector.client.TIMEOUT", 0.05),
    ):
        await projector.stop()
        await projector.start()
        with pytest.raises(SonyProjectorConnectionError, match="No answer"):
            await SonyProjectorClient(HOST).async_get(Item.STATUS_POWER)


async def test_empty_status(projector: FakeProjector) -> None:
    """An empty answer is not mistaken for standby."""
    projector.items[0x0102] = b""
    with pytest.raises(SonyProjectorCommandError):
        await SonyProjectorClient(HOST).async_get(Item.STATUS_POWER)
