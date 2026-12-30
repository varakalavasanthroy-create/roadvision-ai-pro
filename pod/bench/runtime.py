"""One bench acquisition cycle. Hardware adapters supply event times, never dequeue estimates."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from pod.bench.companion import Gatt, send
from pod.bench.edge import Engine, Rgb, detect
from pod.bench.fusion import Fusion, Hazard, Snapshot
from pod.bench.sensors import Motion, lighting
from pod.bench.streams import Fix, RadarFrame
from pod.time_sync import Sensor, TimeSync
from protocol.hazard_packet import HazardPacket, State
from protocol.link_transport import Session, heartbeat_due


@dataclass(frozen=True)
class Capture:
    radar: RadarFrame
    radar_us: int
    rgb: Rgb
    exposure_us: int
    imu: tuple[Motion, Motion]
    fix: Fix
    fix_us: int
    lux: float
    reference: tuple[float, float] | None
    profile: str
    obscured: bool = False


@dataclass
class PodRuntime:
    clock: TimeSync
    fusion: Fusion
    model: str
    engine: Engine
    session: Session
    previous_lux: float | None = None
    last: HazardPacket | None = None
    epochs: tuple[int, ...] | None = None

    def sample(self, raw: Capture, now_local_us: int) -> Snapshot:
        """One local monotonic domain, one PPS reference epoch. Erase input on every path."""
        try:
            stamps = {
                Sensor.RADAR: raw.radar_us,
                Sensor.CAMERA: raw.exposure_us,
                Sensor.IMU: raw.imu[0].edge_us,
                Sensor.GNSS: raw.fix_us,
            }
            aligned = self.clock.align(stamps, now={s: now_local_us for s in Sensor})
            other = self.clock.clocks[Sensor.IMU].aligned_us(
                raw.imu[1].edge_us, now_us=now_local_us
            )
            epochs = tuple(self.clock.clocks[s].epoch for s in Sensor)
            if epochs != self.epochs:
                self.fusion.tracker.tracks.clear()
                self.previous_lux = None
                self.epochs = epochs
            mode = lighting(raw.lux, self.previous_lux)
            self.previous_lux = raw.lux
            objects = detect(raw.rgb, self.model, self.engine)
            return Snapshot(
                aligned[Sensor.RADAR],
                raw.radar,
                aligned[Sensor.CAMERA],
                tuple(objects),
                (
                    replace(raw.imu[0], edge_us=aligned[Sensor.IMU]),
                    replace(raw.imu[1], edge_us=other),
                ),
                aligned[Sensor.GNSS],
                raw.fix,
                mode,
                raw.profile,
                raw.reference,
                raw.obscured,
            )
        finally:
            raw.rgb.fill(0)

    async def cycle(self, raw: Capture, now_local: Callable[[], int], client: Gatt) -> list[Hazard]:
        """Immediately withdraw on invalid data. End a broken session on timebase loss."""
        try:
            snapshot = self.sample(raw, now_local())
            now = now_local()
            # Inference may cross a PPS fault or an expired holdover on any input.
            times = self.clock.align({s: now for s in Sensor}, now={s: now for s in Sensor})
            if self.epochs != tuple(self.clock.clocks[s].epoch for s in Sensor):
                raise ValueError("capture epoch changed during inference")
            tx = times[Sensor.RADAR]
            packet, hazards = self.fusion.step(snapshot, tx)
        except (ValueError, OSError, RuntimeError, KeyError):
            self.fusion.tracker.tracks.clear()
            self.fusion.seq += 1
            now = now_local()
            # No timestamp forgery on a clock fault. Let the peer watchdog expire.
            tx = self.clock.clocks[Sensor.RADAR].aligned_us(now, now_us=now)
            packet = HazardPacket(
                self.fusion.seq,
                tx,
                State.CRITICAL_FAULT,
                session_id=self.session.session_id,
                observed_us=tx,
            )
            hazards = []
        if self.last and packet.tx_us <= self.last.tx_us:
            raise ValueError("lost common epoch")
        if self.last is None or heartbeat_due(self.last, packet):
            await send(client, self.session, packet)
            self.last = packet
        return hazards
