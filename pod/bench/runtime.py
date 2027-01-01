"""One bench acquisition cycle. Hardware adapters supply event times, never dequeue estimates."""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from time import perf_counter_ns, thread_time_ns

from pod.bench.companion import Gatt, send
from pod.bench.edge import Detection, Engine, Rgb, Tensor, detect
from pod.bench.fusion import Fusion, Hazard, Snapshot
from pod.bench.recovery import LatestFrames
from pod.bench.sensors import ImuMonitor, LightControl, Motion, ThermalGuard
from pod.bench.streams import Fix, RadarFrame
from pod.calibration.status import notify
from pod.time_sync import WINDOW_US, Sensor, TimeSync
from protocol.hazard_packet import HazardPacket, State
from protocol.link_transport import WATCHDOG_US, PacketBuffer, Session, heartbeat_due


@dataclass(frozen=True)
class Capture:
    radar: RadarFrame
    radar_us: int
    rgb: Rgb | None  # None selects the asynchronous vision mailbox.
    exposure_us: int
    imu: tuple[Motion | None, Motion | None]
    fix: Fix | None
    fix_us: int
    lux: float
    reference: tuple[float, float] | None
    profile: str
    obscured: bool = False
    temperatures: tuple[float, float] | None = None
    imu_fault: int | None = None
    stationary_verified: bool = False
    noise_rise_db: float = 0.0
    pressure_psi: float | None = None


@dataclass(frozen=True)
class VisionResult:
    exposure_us: int
    epochs: tuple[int, ...]
    objects: tuple[Detection, ...]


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
    health: ImuMonitor = field(default_factory=ImuMonitor)
    light: LightControl = field(default_factory=LightControl)
    thermal: ThermalGuard = field(default_factory=ThermalGuard)
    cached: tuple[int, Fix] | None = None
    navigation: str = "DENIED"
    slot: PacketBuffer = field(default_factory=PacketBuffer, init=False, repr=False)
    link_ns: int | None = None
    link_cpu_ns: int | None = None

    # Single inference producer, single link consumer. deque append/pop are
    # atomic. No inference, raw pixels or blocking queue on the packet thread.
    vision: deque[VisionResult] = field(default_factory=lambda: deque(maxlen=1), init=False)
    current: HazardPacket | None = field(default=None, init=False)
    current_generation: int | None = field(default=None, init=False)

    def infer_latest(
        self, frames: LatestFrames, now_local: Callable[[], int], *, scratch: Tensor | None = None
    ) -> None:
        """Worker only. Retain the exposure and PPS epoch even if inference stalls."""
        epochs = tuple(self.clock.clocks[s].epoch for s in Sensor)
        try:
            with frames.latest(now_local()) as (exposure, rgb):
                objects = tuple(detect(rgb, self.model, self.engine, scratch=scratch))
            self.vision.append(VisionResult(exposure, epochs, objects))
        except Exception:
            self.vision.clear()
            raise

    def invalidate(self) -> None:
        """Require fresh D1 confirmation after a missed deadline or ambiguous send."""
        self.current = None
        self.fusion.geofence_advisory = self.fusion.wet_advisory = None
        self.vision.clear()
        self.fusion.tracker.tracks.clear()
        self.fusion.request_reacquisition = False
        self.cached = self.fusion.last_fix = None

    def navigation_fix(self, raw: Fix | None, fix_us: int, now_local_us: int) -> tuple[int, Fix]:
        self.navigation = "DENIED"
        if raw is not None:
            if not raw.valid:
                self.cached = None
                raise ValueError("invalid navigation")
            self.cached = (fix_us, raw)
        if not self.cached or not 0 <= now_local_us - self.cached[0] <= 100000:
            self.cached = None
            raise ValueError("expired speed holdover")
        self.navigation = "HOLDOVER" if raw is None else "FIX"
        return self.cached

    def sample(self, raw: Capture, now_local_us: int) -> Snapshot:
        """One local monotonic domain, one PPS reference epoch. Erase input on every path."""
        try:
            mode = self.thermal.update(now_local_us, raw.temperatures)
            if mode in ("audio", "off"):
                raise ValueError("thermal withdrawal")
            epochs = tuple(self.clock.clocks[s].epoch for s in Sensor)
            if epochs != self.epochs:
                self.fusion.tracker.tracks.clear()
                self.cached = None
                self.health = ImuMonitor()
                self.light = LightControl(previous=self.previous_lux)
                self.epochs = epochs
            fix_at, fix = self.navigation_fix(raw.fix, raw.fix_us, now_local_us)
            motions = self.health.update(
                raw.imu, raw.radar_us, raw.imu_fault, stationary_verified=raw.stationary_verified
            )
            exposure = raw.exposure_us
            if raw.rgb is None:
                try:
                    ready = self.vision.pop()
                except IndexError as exc:
                    raise ValueError("no completed exposure") from exc
                if ready.epochs != epochs or not 0 <= now_local_us - ready.exposure_us <= 35000:
                    raise ValueError("stale inference")
                exposure = ready.exposure_us
                objects = ready.objects
            else:
                objects = tuple(detect(raw.rgb, self.model, self.engine))
            stamps = {
                Sensor.RADAR: raw.radar_us,
                Sensor.CAMERA: exposure,
                Sensor.IMU: motions[0].edge_us,
                Sensor.GNSS: fix_at,
            }
            aligned = self.clock.align(stamps, now={s: now_local_us for s in Sensor})
            samples = tuple(
                replace(
                    m,
                    edge_us=self.clock.clocks[Sensor.IMU].aligned_us(
                        m.edge_us, now_us=now_local_us
                    ),
                )
                for m in motions
            )
            lighting = self.light.update(raw.lux)
            return Snapshot(
                aligned[Sensor.RADAR],
                raw.radar,
                aligned[Sensor.CAMERA],
                objects,
                samples,
                aligned[Sensor.GNSS],
                fix,
                lighting,
                raw.profile,
                raw.reference,
                raw.obscured or raw.lux > 50000,
                self.health.failed,
                raw.fix is None
                or any(c.holdover(now_local_us) for c in self.clock.clocks.values()),
                mode,
                raw.lux,
                noise_rise_db=raw.noise_rise_db,
                pressure_psi=raw.pressure_psi,
            )
        finally:
            if raw.rgb is not None:
                raw.rgb.fill(0)

    async def latest(
        self,
        frames: LatestFrames,
        inputs: Callable[[int, Rgb], Capture],
        now_local: Callable[[], int],
        client: Gatt,
    ) -> list[Hazard]:
        """Consume exactly one fresh exposure. Empty or stale queues withdraw immediately."""
        from contextlib import ExitStack

        with ExitStack() as lease:
            try:
                exposure, rgb = lease.enter_context(frames.latest(now_local()))
                raw = inputs(exposure, rgb)
                if raw.rgb is not rgb or raw.exposure_us != exposure:
                    raise ValueError("relabelled camera frame")
            except (OSError, ValueError, RuntimeError):
                return await self.cycle(None, now_local, client)
            return await self.cycle(raw, now_local, client)

    async def cycle(
        self, raw: Capture | None, now_local: Callable[[], int], client: Gatt
    ) -> list[Hazard]:
        """Immediately withdraw on invalid data. End a broken session on timebase loss."""
        try:
            if raw is None:
                raise ValueError("capture lost")
            snapshot = self.sample(raw, now_local())
            now = now_local()
            # Inference may cross a PPS fault or an expired holdover on any input.
            times = self.clock.align({s: now for s in Sensor}, now={s: now for s in Sensor})
            if max(times.values()) - min(times.values()) >= WINDOW_US:
                raise ValueError("RV-08 skew")
            if self.epochs != tuple(self.clock.clocks[s].epoch for s in Sensor):
                raise ValueError("capture epoch changed during inference")
            tx = times[Sensor.RADAR]
            packet, hazards = self.fusion.step(snapshot, tx)
            if self._regresses(packet):
                raise ValueError("result predates the last withdrawal")
        except (ValueError, OSError, RuntimeError, KeyError):
            self.fusion.tracker.tracks.clear()
            self.fusion.request_reacquisition = False
            self.fusion.geofence_advisory = self.fusion.wet_advisory = None
            self.fusion.wet.clear = 0
            self.fusion.seq += 1
            now = now_local()
            # No timestamp forgery on a clock fault. Let the peer watchdog expire.
            tx = self.clock.clocks[Sensor.RADAR].aligned_us(now, now_us=now)
            # A camera outage must never hide simultaneous radome attenuation.
            # Fault paths can set the latch but cannot clear it.
            if raw is not None and raw.reference is not None:
                drop = raw.reference[0] - raw.reference[1]
                if drop >= 2:
                    self.fusion.wet.update(tx, drop)
            packet = HazardPacket(
                self.fusion.seq,
                tx,
                State.CRITICAL_FAULT,
                session_id=self.session.session_id,
                observed_us=tx,
            )
            hazards = []
        if self.last and tx - self.last.observed_us >= WATCHDOG_US:
            self.invalidate()
            packet = HazardPacket(
                self.fusion.seq,
                tx,
                State.CRITICAL_FAULT,
                session_id=self.session.session_id,
                observed_us=tx,
            )
            hazards = []
        self.current = packet
        self.current_generation = self.fusion.tracker.mount.generation
        await self._publish(packet, client)
        return hazards if self.current is not None else []

    def _regresses(self, p: HazardPacket) -> bool:
        # The receiver reconstructs an age rounded UP to milliseconds.
        # An inference completing after withdrawal can predate its watermark.
        if self.last is None:
            return False
        prev = self.last.tx_us - self.last.age_ms * 1000
        observed = p.tx_us - p.age_ms * 1000
        return observed < prev or (
            observed == prev and bool(p.threats) and p.threats != self.last.threats
        )

    async def heartbeat(
        self, now_local: Callable[[], int], client: Gatt, *, due_us: int | None = None
    ) -> None:
        """25 Hz timer on the same writer as event-driven 40 Hz cycle calls.

        Never extend the lifetime of a measurement. Missing or expired snapshots
        withdraw immediately. An unlocked clock must expire the peer watchdog.
        """
        now = now_local()
        times = self.clock.align({s: now for s in Sensor}, now={s: now for s in Sensor})
        tx = times[Sensor.RADAR]
        p = self.current
        mount = self.fusion.tracker.mount
        self.fusion.seq += 1
        pending = replace(p, seq=self.fusion.seq, tx_us=tx) if p is not None else None
        if (
            max(times.values()) - min(times.values()) >= WINDOW_US
            or any(c.holdover(now) for c in self.clock.clocks.values())
            or (due_us is not None and not 0 <= now - due_us < 10_000)
            or (self.last is not None and tx - self.last.observed_us >= WATCHDOG_US)
            or pending is None
            or p is None
            or not 0 <= tx - p.tx_us <= self.fusion.tracker.period_us
            or not 0 <= tx - p.observed_us <= 35000
            or self.fusion.last_fix is None
            or not 0 <= tx - self.fusion.last_fix[0] <= 100000
            or self.epochs != tuple(self.clock.clocks[s].epoch for s in Sensor)
            or not mount.enabled
            or mount.generation != self.current_generation
            or self.thermal.state != "normal"
            or self.fusion.wet.wet
            or self.health.failed is not None
            or self._regresses(pending)
        ):
            self.invalidate()
            packet = HazardPacket(
                self.fusion.seq,
                tx,
                State.CRITICAL_FAULT,
                session_id=self.session.session_id,
                observed_us=tx,
            )
        else:
            packet = pending
        await self._publish(packet, client, periodic=True)
        # A write can individually take <10 ms yet finish after the timer budget.
        # Do not reuse its observation or confirmations on the next cycle.
        if due_us is not None and not 0 <= now_local() - due_us < 10_000:
            self.invalidate()

    async def _publish(self, packet: HazardPacket, client: Gatt, *, periodic: bool = False) -> None:
        if self.last and packet.tx_us <= self.last.tx_us:
            raise ValueError("lost common epoch")
        self.link_ns = self.link_cpu_ns = None
        if periodic or self.last is None or heartbeat_due(self.last, packet):
            cpu = thread_time_ns()
            started = perf_counter_ns()
            try:
                await send(client, self.session, packet, self.slot)
                self.last = packet
                alignment = self.fusion.alignment
                if (
                    alignment
                    and not packet.threats
                    and alignment.status != "ALIGNED"
                    and self.fusion.wet.wet is False
                    and packet.state == State.RADAR_BLOCKED
                ):
                    await notify(client, self.session, packet.tx_us, alignment.status)
            except BaseException:
                self.invalidate()
                raise
            finally:
                self.link_ns = perf_counter_ns() - started
                self.link_cpu_ns = thread_time_ns() - cpu
                if self.link_ns >= 10_000_000:
                    self.invalidate()
