"""Separate authenticated D5 maintenance channel for the companion, never an FCW."""

import asyncio
import hmac
import struct
from dataclasses import dataclass

from pod.bench.companion import Gatt
from protocol.link_transport import Session

CHARACTERISTIC = "3309aa93-8549-4500-9eb8-90700ac78891"
CODES = ("CAL_DEGRADED", "POD_DETACHED")
BODY = struct.Struct("<IQB")


async def notify(client: Gatt, session: Session, tx_us: int, status: str) -> None:
    body = BODY.pack(session.session_id, tx_us, CODES.index(status))
    async with asyncio.timeout(0.010):
        await client.write_gatt_char(
            CHARACTERISTIC, body + session.tag(b"D5" + body), response=True
        )


@dataclass
class MaintenanceHud:
    """Companion status line at +8 degrees, independent of the blank hazard layer."""

    session: Session
    stamp: int = -1
    label: str = ""

    def receive(self, payload: bytes, at_us: int) -> bool:
        self.label = ""
        body = payload[: BODY.size]
        if len(payload) != BODY.size + 32 or not hmac.compare_digest(
            payload[BODY.size :], self.session.tag(b"D5" + body)
        ):
            return False
        session, stamp, code = BODY.unpack(body)
        if (
            session != self.session.session_id
            or not self.stamp < stamp <= at_us
            or at_us - stamp >= 40_000
            or code >= len(CODES)
        ):
            return False
        self.label = CODES[code]
        self.stamp = stamp
        return True

    def render(self, at_us: int, *, connected: bool, thermal_ok: bool) -> str:
        if not connected or not thermal_ok or not 0 <= at_us - self.stamp < 150_000:
            self.label = ""
        return self.label
