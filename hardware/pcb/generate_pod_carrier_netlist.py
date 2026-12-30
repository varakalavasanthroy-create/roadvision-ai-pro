"""KiCad legacy S-expression connectivity for a module carrier. No PCB layout or footprints."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from scripts.hardware.validate_pinmux import Config, load, validate

LABEL = "PRE_FAB_SOFTWARE_NETLIST_PHYSICAL_GATE_OPEN"
Parts = dict[str, tuple[str, dict[int, str]]]
HEADER = {
    2: 3,
    3: 5,
    7: 26,
    8: 24,
    9: 21,
    10: 19,
    11: 23,
    14: 8,
    15: 10,
    18: 12,
    22: 15,
    23: 16,
    24: 18,
    25: 22,
}


def parts(cfg: Config) -> Parts:
    validate(cfg)
    nets = {}
    for group, signals in {
        "spi0_sclk_mosi_miso": ["SCLK", "MOSI", "MISO"],
        "imu_ce": ["CE0", "CE1"],
        "imu_drdy": ["IRQ0", "IRQ1"],
        "i2c1_sda_scl": ["SDA", "SCL"],
        "tmp112_alert_n": ["ALERT0", "ALERT1"],
        "gnss_tx_rx": ["TX", "RX"],
        "pps": ["PPS"],
    }.items():
        for bcm, signal in zip(cfg["gpio"][group], signals, strict=True):
            nets[HEADER[bcm]] = signal
    board: Parts = {"J1": ("Pi5_signal_header", {**nets, 6: "GND", 20: "GND"})}

    def add(ref: str, value: str, *pins: str) -> None:
        board[ref] = (value, dict(enumerate(pins, 1)))

    add("J2", "12V_24V_input", "VIN", "GND")
    add("F1", "automotive_fuse", "VIN", "FUSED")
    add("D1", "bidirectional_TVS", "FUSED", "GND")
    add("Q1", "reverse_block_module", "FUSED", "GND", "BLOCKED_REV")
    add("FL1", "ISO7637_filter_module", "BLOCKED_REV", "GND", "PROTECTED")
    add("U1", "5V_6A_buck_module", "PROTECTED", "GND", "SYS5")
    add("U2", "3V3_500mA_buck_module", "SYS5", "GND", "SENS3V3")
    add("J3", "to_external_USB_C_PD_source", "SYS5", "GND")
    for i in range(2):
        add(
            f"J{4 + i}",
            "ICM42688P_module",
            "SENS3V3",
            "GND",
            "SCLK",
            "MOSI",
            "MISO",
            f"CE{i}",
            f"IRQ{i}",
        )
        add(
            f"J{6 + i}",
            "TMP112_module",
            "SENS3V3",
            "GND",
            "SDA",
            "SCL",
            f"ALERT{i}",
            "SENS3V3" if i else "GND",
        )
        add(f"R{1 + i}", "10k_alert_pullup", "SENS3V3", f"ALERT{i}")
    add("J8", "VEML7700_module", "SENS3V3", "GND", "SDA", "SCL")
    add("R3", "series_RX", "GNSS_TX", "RX")
    add("R4", "series_TX", "TX", "GNSS_RX")
    add("J9", "MAX_M10S_module", "SENS3V3", "GND", "GNSS_RX", "GNSS_TX", "PPS")
    return board


def erc(board: Parts) -> dict[str, list[tuple[str, int]]]:
    nets: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for ref, (_, pins) in board.items():
        if len(pins) < 2 or min(pins) < 1:
            raise ValueError("invalid pin assignment")
        for pin, net in pins.items():
            nets[net].append((ref, pin))
    if any(len(nodes) < 2 for nodes in nets.values()):
        raise ValueError("floating net")
    if {pin for pin, net in board["J1"][1].items() if net != "GND"} != set(HEADER.values()) or any(
        n in board["J1"][1].values() for n in ("VIN", "SYS5", "SENS3V3")
    ):
        raise ValueError("Pi backfeed or missing pin")
    for i in (0, 1):
        if set(nets[f"CE{i}"]) != {("J1", 24 + 2 * i), (f"J{4 + i}", 6)} or board[f"J{6 + i}"][1][
            6
        ] != ("SENS3V3" if i else "GND"):
            raise ValueError("wrong address strap or chip select")
    if set(nets["SYS5"]) != {("U1", 3), ("U2", 1), ("J3", 1)} or set(nets["PROTECTED"]) != {
        ("FL1", 3),
        ("U1", 1),
    }:
        raise ValueError("supply bypass")
    # Independently trace protection and signal endpoints from the connector
    # schedule. Comparing only against parts() would miss generator regressions.
    required = {
        "VIN": {("J2", 1), ("F1", 1)},
        "FUSED": {("F1", 2), ("D1", 1), ("Q1", 1)},
        "BLOCKED_REV": {("Q1", 3), ("FL1", 1)},
        "SENS3V3": {
            ("U2", 3),
            ("R1", 1),
            ("R2", 1),
            ("J7", 6),
            *((f"J{i}", 1) for i in range(4, 10)),
        },
        "GND": {
            ("J1", 6),
            ("J1", 20),
            ("J6", 6),
            *((ref, 2) for ref in ("D1", "Q1", "FL1", "U1", "U2")),
            *((f"J{i}", 2) for i in range(2, 10)),
        },
        "TX": {("J1", 8), ("R4", 1)},
        "RX": {("J1", 10), ("R3", 2)},
        "GNSS_TX": {("J9", 4), ("R3", 1)},
        "GNSS_RX": {("R4", 2), ("J9", 3)},
        "PPS": {("J9", 5), ("J1", 12)},
    }
    for i in range(2):
        required[f"IRQ{i}"] = {("J1", 15 + i), (f"J{4 + i}", 7)}
        required[f"ALERT{i}"] = {("J1", (18, 22)[i]), (f"J{6 + i}", 5), (f"R{1 + i}", 2)}
    for pin, name, device_pin in ((23, "SCLK", 3), (19, "MOSI", 4), (21, "MISO", 5)):
        required[name] = {("J1", pin), ("J4", device_pin), ("J5", device_pin)}
    for pin, name, device_pin in ((3, "SDA", 3), (5, "SCL", 4)):
        required[name] = {("J1", pin), *((ref, device_pin) for ref in ("J6", "J7", "J8"))}
    for name, endpoints in required.items():
        if set(nets[name]) != endpoints:
            raise ValueError(f"unexpected endpoints for {name}")
    if board != parts(load()):
        raise ValueError("unreviewed module pin change")
    return dict(nets)


def generate(out: Path) -> None:
    board = parts(load())
    nets = erc(board)
    out.mkdir(parents=True, exist_ok=False)
    rows = ['(export (version "E")', f' (design (source "{LABEL}"))', " (components"]
    with (out / "BOM.csv").open("x", newline="") as stream:
        csvout = csv.writer(stream)
        csvout.writerow(["Reference", "Module", "Pins_in_order", "Status"])
        for ref, (value, pins) in board.items():
            csvout.writerow([ref, value, " ".join(f"{k}={pins[k]}" for k in sorted(pins)), LABEL])
            rows.append(f'  (comp (ref "{ref}") (value "{value}"))')
    rows.extend([" )", " (nets"])
    for code, (name, nodes) in enumerate(sorted(nets.items()), 1):
        rows.append(f'  (net (code "{code}") (name "{name}")')
        for ref, pin in nodes:
            rows.append(f'   (node (ref "{ref}") (pin "{pin}"))')
        rows.append("  )")
    (out / "pod_carrier.net").write_text("\n".join(rows + [" )", ")", ""]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    generate(parser.parse_args().out)
