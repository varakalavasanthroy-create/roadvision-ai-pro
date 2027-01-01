"""ISO 16750-2 engineering screens. Severity levels require agreement with the vehicle owner."""

import math
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

from pod.bench.gpio import Lines
from pod.bench.platform_io import linux_host

IGN_SENSE = 17
OFF_SECONDS = 15
SHUTDOWN_SECONDS = 25  # design allocation, includes flushing, systemd teardown and halt
LOAD_W = 27.5  # SYS5 hot budget, including downstream 3V3
POLL_S = 0.05


@dataclass(frozen=True)
class Reserve:
    """Effective series bank, charged independently of a 12 or 24 V accessory feed."""

    farads: float = 35
    charged_v: float = 15
    minimum_v: float = 9
    end_of_life: float = 0.75
    efficiency: float = 0.85
    esr_ohm: float = 0.10

    def usable_j(self) -> float:
        # Worst current occurs at minimum converter input. Leave I*R headroom at the bank.
        current = LOAD_W / self.efficiency / self.minimum_v
        stop = self.minimum_v + current * self.esr_ohm
        if not (
            0 < self.end_of_life <= 1
            and 0 < self.efficiency <= 1
            and self.esr_ohm >= 0
            and 0 < self.minimum_v <= stop < self.charged_v
            and self.farads > 0
        ):
            raise ValueError("invalid reserve")
        return (
            0.5
            * self.farads
            * self.end_of_life
            * (self.charged_v**2 - stop**2)
            * self.efficiency
            * self.minimum_v
            / stop
        )


@dataclass
class Ignition:
    last: float = -1
    low: float | None = None
    rise: float | None = None
    requested: bool = False

    def sample(self, at: float, high: bool) -> bool:
        """One shot. Count low from first edge, require 200 ms continuous high to reset."""
        if not math.isfinite(at) or at < 0 or at <= self.last or type(high) is not bool:
            raise ValueError("invalid IGN sample")
        self.last = at
        if high:
            if self.rise is None:
                self.rise = at
            if at - self.rise >= 0.2:
                self.low = None
        else:
            self.rise = None
            if self.low is None:
                self.low = at
        if not self.requested and self.low is not None and at - self.low > OFF_SECONDS:
            self.requested = True
            return True
        return False


def crank(bus: int, *, cold: bool, dip_ms: int, low_v: float, bank: Reserve = Reserve()) -> float:
    """One millisecond steps. Entire sub-9 V interval is on hold-up, no recharge credit."""
    if bus not in (12, 24) or not (
        (cold and 15 <= dip_ms <= 50 and low_v == 2.8)
        or (not cold and dip_ms == 5 and 5 <= low_v <= 6)
    ):
        raise ValueError("unsupported test point")
    remaining = bank.usable_j()
    guard = Ignition()
    recovery = 6 if cold else 8
    duration = 10000 if cold else 1000
    for ms in range(dip_ms + duration + 350):
        t = ms - dip_ms
        v = (
            low_v
            if t < 0
            else low_v + (recovery - low_v) * min(t / 100, 1)
            if t < 100
            else recovery
            if t < duration + 100
            else bus
        )
        if v < 9:
            remaining -= LOAD_W / 1000
        if guard.sample(ms / 1000, v >= 9) or remaining <= 0:
            raise ValueError("cranking interrupted supply")
    return remaining


def protection(bus: int, *, suppressed: bool, reverse: bool = False) -> float:
    """Downstream peak with ideal reverse isolation. Legacy pulses 5a/5b."""
    from virtual_gates.gate2v_pod_radio import surge

    if bus not in (12, 24):
        raise ValueError("bus")
    if reverse:
        return 0.0
    peak, r, ms = (87, 1.5, 200) if bus == 12 else (174, 4.0, 350)
    if suppressed:
        peak = 35 if bus == 12 else 58
    return max(surge(bus, peak, r, ms, t)["clamp_v"] for t in (25, 125))


@dataclass
class Sequencer:
    """LP87745-Q1 board abstraction. Interpret the OTP-specific pins in the adapter."""

    running: bool = False
    tripped: bool = False
    flushed: bool = False

    def sample(
        self,
        *,
        rails_good: bool,
        fault: bool,
        stopping: bool,
        inhibit: Callable[[], None],
        persist_pending: Callable[[], None],
    ) -> bool:
        # A partial sequence at boot is distinct from a rail collapsing in operation.
        if fault is not False or stopping is not False or (self.running and rails_good is not True):
            self.tripped = True
        self.running = rails_good is True and not self.tripped
        if self.tripped and not self.flushed:
            inhibit()
            # Must preserve the pending trial and counter. Never mark the image good.
            persist_pending()
            self.flushed = True
        return self.running


def shutdown(flush: Callable[[], None], sync: Callable[[], None], halt: Callable[[], None]) -> None:
    # A failed log drain must not consume the remaining supply.
    try:
        flush()
    finally:
        try:
            sync()
        finally:
            halt()


def main() -> None:
    if not linux_host():
        raise SystemExit("Linux GPIO and systemd required")

    def run(*cmd: str) -> None:
        subprocess.run(cmd, timeout=3, check=True)

    def flush() -> None:
        run(
            "/usr/bin/systemctl",
            "stop",
            "roadvision-safety-pod.service",
            "roadvision-vision-worker.service",
        )
        run("/usr/bin/journalctl", "--sync")

    guard = Ignition()
    with Lines("/dev/gpiochip0", (IGN_SENSE,), ()) as gpio:
        while True:
            try:
                high = bool(gpio.get_value(IGN_SENSE))
            except OSError:
                high = False
            if guard.sample(time.monotonic(), high):
                shutdown(
                    flush,
                    lambda: run("/usr/bin/sync"),
                    lambda: run("/usr/bin/systemctl", "--no-block", "poweroff"),
                )
                return
            time.sleep(POLL_S)


if __name__ == "__main__":
    main()
