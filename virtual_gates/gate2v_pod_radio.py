"""Pre-fab electrical screens, virtual firmware transport and plane-wave attenuation."""

import asyncio
import csv
import hmac
import json
import math
import re
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

from hardware.pcb import generate_pod_carrier_netlist as pcb
from mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems import BAND
from mechanical.ansys.rf_hfss_openems.coated_window import COAT, oblique
from ml.training.synthetic import ROOT
from pod.bench.companion import Companion, send
from pod.bench.recovery import WetLatch, extrinsics
from pod.bench.sil import Loopback
from pod.power.automotive_transient_guard import (
    LOAD_W,
    OFF_SECONDS,
    POLL_S,
    SHUTDOWN_SECONDS,
    Reserve,
    Sequencer,
    crank,
)
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import HEARTBEAT_US, Bearer, PacketBuffer, Session, SimulatedLink
from scripts.hardware.export_hailo_calib_set import SDK
from scripts.hardware.validate_pinmux import load
from validation.hil.hil_replay_harness import bridge
from virtual_gates import result


def surge(
    bus: int, peak: float, resistance: float, duration_ms: int, junction: int
) -> dict[str, float]:
    """Former pulse 5a screen. Thevenin decay to 10%, opposed diode + TVS, open load."""
    # ST LDP01-35AY table 4. Extrapolation beyond the short pulse rating needs a bench test.
    k = 1 + 0.00099 * (junction - 25)
    knee = 36.9 * k + 1.5
    dynamic = 0.091 * k
    supply = bus + (peak - bus) * np.exp(-math.log(10) * np.arange(duration_ms + 1) / duration_ms)
    current = np.maximum(0, (supply - knee) / (resistance + dynamic))
    clamp = supply - current * resistance
    energy = np.trapezoid(current * clamp, dx=0.001)
    return dict(
        bus_v=bus,
        open_v=peak,
        source_ohm=resistance,
        duration_ms=duration_ms,
        tj_c=junction,
        clamp_v=float(max(clamp)),
        peak_a=float(max(current)),
        energy_j=float(energy),
    )


def check_sources(codes: set[str], manifest: Path) -> int:
    """Offline coverage of the part IDs observed in the pinned vendor publications."""
    sources = json.loads(manifest.read_bytes())["vendor_documents"]["evidence"]
    matches = set()
    for source in sources:
        if (
            not source["url"].startswith("https://")
            or source["bytes"] <= 0
            or not re.fullmatch("[a-f0-9]{64}", source["sha256"])
        ):
            raise ValueError("invalid source record")
        matches.update(source["mpns"])
    if matches != codes:
        raise ValueError("manufacturer code lacks matching review evidence")
    return len(matches)


def power(directory: Path = ROOT / "hardware/pcb/carrier") -> dict[str, Any]:
    pcb.verify_export(directory)
    cfg = load()
    with (directory / "BOM.csv").open(encoding="ascii") as src:
        rows = {r["Reference"]: r for r in csv.DictReader(src)}
    parts = pcb.order_codes(cfg)
    if set(parts) != set(rows) or any(
        (rows[k]["Manufacturer"], rows[k]["Candidate_MPN"], rows[k]["Companion_MPN"]) != part
        or not part[1]
        for k, part in parts.items()
    ):
        raise ValueError("unmatched manufacturer code")
    codes = {code for part in parts.values() for code in part[1:] if code}
    reviewed = check_sources(codes, ROOT / "docs/ARCH_C_REVIEW_SOURCES.json")
    margins = {
        k: 100 * (1 - int(rows[k]["Load_mA"]) / int(rows[k]["Assumed_hot_mA"]))
        for k in ("U1", "U2")
    }
    pulses = [
        surge(*case, tj)
        for case, tj in product(((12, 87, 1.5, 200), (24, 174, 4.0, 350)), (25, 125))
    ]
    # Off-state leakage screen into a 1 kOhm bleed. No reverse conduction through body diode.
    reverse = [v * 1e3 / (1e7 + 1e3) for v in (-12, -24)]
    buses = {v[0] for ref, v in pcb.ESD.items() if rows[ref]["Module"] == v[0] + "_ESD"}
    valid = (
        min(margins.values()) >= 25
        and max(abs(v) for v in reverse) < 0.01
        and parts["Q1"][1:] == ("LM74700QDBVRQ1", "CSD19536KTT")
        and parts["D1"][1] == parts["D2"][1] == "LDP01-35AY"
        and buses == set(cfg["esd"])
        and all(
            0 < p["peak_a"] <= 95 and p["clamp_v"] < cfg["surge"]["screening_ceiling_v"]
            for p in pulses
        )
    )
    return dict(
        matched_refs=len(rows),
        reviewed_codes=reviewed,
        arrays=len(pcb.ESD),
        margin_pct=margins,
        pulses=pulses,
        reverse_v=reverse,
        screen_passed=valid,
    )


def rf() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    geometry = (0.9, 0.425)
    for angle, pol, deposit in product((0, 15, 30), ("TE", "TM"), ("none", "mud", "dust")):
        dry = -2 * oblique(angle, pol, COAT, geometry)[1]
        for index in range(1, 6):
            loss = -2 * oblique(angle, pol, COAT, geometry, index / 10, deposit=deposit)[1]
            if not np.isfinite(loss).all():
                raise ValueError("nonfinite attenuation")
            delta = float(np.min(loss - dry))
            rows.append(
                dict(
                    angle_deg=angle,
                    polarization=pol,
                    deposit=deposit,
                    film_mm=index / 10,
                    min_excess_db=delta,
                    peak_il_db=float(max(loss)),
                    peak_ghz=BAND[int(np.argmax(loss))],
                    withdraw=WetLatch().update(0, delta),
                )
            )
    return dict(
        cases=rows,
        points=len(rows) * len(BAND),
        peak_db=max(r["peak_il_db"] for r in rows),
        min_excess_db=min(r["min_excess_db"] for r in rows),
    )


async def live(native: Path | None = None) -> dict[str, Any]:
    """Wait for the compiled supervisor after each packet. Timestamps use a virtual clock."""
    command = [str(native)] if native else [str(bridge()), "--hud"]
    proc = await asyncio.create_subprocess_exec(
        *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
    )
    assert proc.stdin and proc.stdout
    session = Session(42)
    peer = Companion(session, lambda image: None)
    slot = PacketBuffer()
    ticks = []
    delayed = b""
    try:
        async with asyncio.timeout(15):
            if native:
                for _ in range(8):
                    if (await proc.stdout.readline()).strip() == b"RV-LINK 4.5.1":
                        break
                else:
                    raise RuntimeError("expected Zephyr 4.5.1")
            # 25 Hz, delayed seq 3 arrives after 4. Last good packet at 240 ms.
            for now in [
                40000,
                80000,
                120000,
                160000,
                200000,
                240000,
                280000,
                320000,
                360000,
                390000,
                391000,
                400000,
                440000,
            ]:
                seq = now // HEARTBEAT_US
                packet = HazardPacket(
                    seq,
                    now,
                    State.NOMINAL_FUSION,
                    threats=(Threat(Kind.FCW, 99, -500, 500, 1200, 3200),),
                    session_id=42,
                    observed_us=now,
                )
                auth = 0
                wire = bytes(64)
                if now == 120000:
                    slot.pack(packet, session)
                    delayed = bytes(slot.data)
                if now == 200000:
                    wire = delayed[:64]
                    if peer.write(delayed, now):
                        raise ValueError("companion accepted a replay")
                    auth = 42 if hmac.compare_digest(delayed[64:], session.tag(wire)) else 0
                elif now == 440000:
                    peer.tick(now, False)
                elif now == 120000 or 240000 < now < 400000:
                    peer.tick(now)
                else:
                    await send(Loopback(peer, now), session, packet, slot)
                    wire = bytes(slot.wire)
                    auth = session.session_id
                flags = 4 if now == 440000 else 0
                proc.stdin.write(
                    f"{now} {auth} 3 {flags} 1 1 0 36 38 38 230 {wire.hex()}\n".encode()
                )
                await proc.stdin.drain()
                reply = (await proc.stdout.readline()).split()
                if len(reply) < 10:
                    raise RuntimeError("incomplete firmware response")
                ticks.append(
                    dict(
                        us=now,
                        accepted=reply[6] == b"1",
                        enabled=reply[5] == b"1",
                        mask=int(reply[1]),
                        peer=peer.visible,
                    )
                )
            proc.stdin.close()
            if await proc.wait():
                raise RuntimeError("firmware replay exited abnormally")
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    expected = {40000, 80000, 160000, 240000, 400000}
    valid = all(
        t["accepted"] == (t["us"] in expected)
        and t["enabled"] == (t["us"] not in (391000, 440000))
        and bool(t["mask"]) == t["enabled"]
        and t["peer"] == (t["us"] not in (200000, 391000, 440000))
        for t in ticks
    )
    return dict(target="Zephyr 4.5.1" if native else "host C11", ticks=ticks, passed=valid)


def run(native: Path | None = None) -> dict[str, Any]:
    carrier = power()
    reserve = Reserve().usable_j() / LOAD_W
    net = SimulatedLink()
    probe = HazardPacket(
        1, 100000, State.CRITICAL_FAULT, session_id=net.session.session_id, observed_us=100000
    )
    primary = net.transmit(probe)
    repeat = HazardPacket(
        2, 140000, State.CRITICAL_FAULT, session_id=net.session.session_id, observed_us=140000
    )
    backup = net.transmit(repeat, wifi=False)
    sequence = Sequencer()
    actions = []
    for ok, fault in ((True, False), (False, True), (True, False)):
        sequence.sample(
            rails_good=ok,
            fault=fault,
            stopping=False,
            inhibit=lambda: actions.append("inhibit"),
            persist_pending=lambda: actions.append("preserve"),
        )
    remaining = min(
        crank(bus, cold=True, dip_ms=ms, low_v=2.8) for bus, ms in product((12, 24), (15, 50))
    )
    streams = [asyncio.run(live())]
    if native is not None:
        streams.append(asyncio.run(live(native)))
    path = ROOT / "config/extrinsics_arch_c.yaml"
    pin = "a9a5bb7938643a693ff0b60f920f58007235c288f33b8de1dde091373c094eb8"
    calibration = extrinsics(path, "SIL", pin, simulation=True)
    pixel = calibration.project(np.array([1.0, 0.0, 10.0]))
    sweep = rf()
    return result(
        dict(
            reserve=remaining > 0 and reserve > OFF_SECONDS + POLL_S + SHUTDOWN_SECONDS,
            sequencer=actions == ["inhibit", "preserve"] and not sequence.running,
            fallback=primary is not None
            and primary.bearer == Bearer.WIFI
            and backup is not None
            and backup.bearer == Bearer.BLE
            and max(primary.at_us - probe.tx_us, backup.at_us - repeat.tx_us) < 10000,
            power=carrier["screen_passed"],
            link=all(s["passed"] for s in streams) and streams[-1]["ticks"] == streams[0]["ticks"],
            wet_veto=len(sweep["cases"]) == 90
            and sweep["points"] == 7290
            and all(row["withdraw"] for row in sweep["cases"]),
            extrinsics=pixel == (368, 320),
        ),
        hold_up_s=reserve,
        worst_crank_remaining_j=remaining,
        carrier=carrier,
        firmware=streams,
        wet=sweep,
        hef=SDK,
        projection=pixel,
    )
