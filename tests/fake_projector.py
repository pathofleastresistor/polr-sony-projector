"""A fake projector that speaks SDCP and ADCP over TCP.

Also runs on its own for trying the integration in a real Home Assistant:
python fake_projector.py
"""

import asyncio
import hashlib
import json

ON_ONLY = range(0x0001, 0x0100)
MAC = bytes.fromhex("0200000000aa")
STANDBY, START_UP, POWER_ON, COOLING = 0, 1, 3, 4


class FakeProjector:
    """An in-memory projector."""

    def __init__(self) -> None:
        """Initialize a projector that is in standby."""
        self.items: dict[int, bytes] = {
            0x0102: STANDBY.to_bytes(2),
            0x0101: b"\0\0",
            0x0113: (1234).to_bytes(2),
            0x0001: b"\0\2",
            0x0002: b"\0\0",
            0x0010: b"\0\x64",
            0x001A: b"\0\1",
            0x0020: b"\0\1",
            0x0030: b"\0\0",
            0x0059: b"\0\0",
            0x007C: b"\0\2",
            0x8001: b"VPL-VW295ES".ljust(20, b"\0"),
            0x8002: (1234567).to_bytes(4),
            0x9000: MAC,
        }
        self.requests: list[bytes] = []
        self.keys: list[int] = []
        self.reject = False
        self.not_applicable: set[int] = set()
        self.drop_next = 0
        self.port = 0
        self._server: asyncio.Server | None = None

    @property
    def power(self) -> int:
        """Return the power status."""
        return int.from_bytes(self.items[0x0102])

    @power.setter
    def power(self, value: int) -> None:
        self.items[0x0102] = value.to_bytes(2)

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> None:
        """Start, or come back on the same port."""
        self._server = await asyncio.start_server(self._handle, host, port or self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Go offline."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            header = await reader.readexactly(10)
            data = await reader.readexactly(header[9])
            self.requests.append(header + data)
            if self.drop_next:
                self.drop_next -= 1
                return
            item = int.from_bytes(header[7:9])
            if item >= 0x1700 and header[6] == 0 and item < 0x1C00:
                self.keys.append(item)
                return
            if (
                self.reject
                or item in self.not_applicable
                or (item in ON_ONLY and self.power != POWER_ON)
            ):
                ok, answer = 0, b"\x01\x80"
            elif header[6] == 0 and item == 0x0130:
                self.power = START_UP if data == b"\0\1" else COOLING
                ok, answer = 1, b""
            elif header[6] == 0 and item in self.items:
                self.items[item] = data
                ok, answer = 1, b""
            elif header[6] == 1 and item in self.items:
                ok, answer = 1, self.items[item]
            else:
                ok, answer = 0, b"\x01\x01"
            writer.write(
                header[:6] + bytes((ok,)) + header[7:9] + bytes((len(answer),)) + answer
            )
            await writer.drain()
        finally:
            writer.close()


class FakeAdcp:
    """The ADCP side of a projector, which has its own port and power status."""

    def __init__(self, projector: FakeProjector) -> None:
        """Initialize without a password, and with a 4K signal."""
        self.projector = projector
        self.password: str | None = None
        self.values: dict[str, str | list[str]] = {
            "signal": "3840x2160/60p",
            "warning": ["no_warn"],
            "hdmi_signal_format --hdmi1": "enhanced",
            "hdmi_signal_format --hdmi2": "standard",
            "dynamic_range --hdmi1": "auto",
            "dynamic_range --hdmi2": "limited",
        }
        self.power: str | None = None
        self.lines: list[str] = []
        self.drop_next = 0
        self.port = 0
        self._server: asyncio.Server | None = None

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> None:
        """Start, or come back on the same port."""
        self._server = await asyncio.start_server(self._handle, host, port or self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Turn ADCP off."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def _answer(self, line: str) -> str:
        if line == "power_status ?":
            power = {STANDBY: "standby", START_UP: "startup", POWER_ON: "on"}
            return json.dumps(self.power or power.get(self.projector.power, "cooling1"))
        name, _, value = line.rpartition(" ")
        if name not in self.values:
            return "err_cmd"
        if value == "?":
            return json.dumps(self.values[name])
        self.values[name] = json.loads(value)
        return "ok"

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            if self.drop_next:
                self.drop_next -= 1
                return
            nonce = "1a2b3c4d"
            writer.write(f"{nonce if self.password else 'NOKEY'}\r\n".encode())
            if self.password:
                digest = hashlib.sha256((nonce + self.password).encode()).hexdigest()
                if (await reader.readline()).decode().strip() != digest:
                    writer.write(b"err_auth\r\n")
                    return
                writer.write(b"OK\r\n")
            while line := (await reader.readline()).decode():
                # A real projector doesn't answer lines that end in anything else.
                assert line.endswith("\r\n")
                self.lines.append(line.strip())
                writer.write(f"{self._answer(line.strip())}\r\n".encode())
                await writer.drain()
        finally:
            writer.close()


async def _main() -> None:
    projector = FakeProjector()
    await projector.start("0.0.0.0", 53484)
    await FakeAdcp(projector).start("0.0.0.0", 53595)
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(_main())
