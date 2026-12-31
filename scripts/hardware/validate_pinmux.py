"""Check the fixed bench contract before probing hardware or generating a netlist."""

import re
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml

from pod.bench.platform_io import linux_host
from pod.bench.sensors import ALS, PHASE1_BENCH_PINMAP, TMP

CONFIG = Path(__file__).resolve().parents[2] / "config/hardware_pinmux_arch_c.yaml"
Config = dict[str, Any]


class PinLoader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError("duplicate pin configuration key")
        return result


def load() -> Config:
    cfg: Config = yaml.load(CONFIG.read_bytes(), Loader=PinLoader)
    validate(cfg)
    return cfg


def unique(values: list[Any], name: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"conflicting {name}")


def serial_paths(gnss: str, cli: str, data: str) -> None:
    unique([gnss, cli, data], "UART")
    if gnss != "/dev/ttyAMA0":
        raise ValueError("use the mapped GNSS UART")
    for name in (cli, data):
        if not re.fullmatch(
            r"/dev/(?:tty(?:ACM|USB)[0-9]+|serial/by-(?:id|path)/[A-Za-z0-9_:.+-]+)", name
        ):
            raise ValueError("expected USB serial device")
        if ".." in name or (
            linux_host()
            and not re.fullmatch(r"/dev/tty(?:ACM|USB)[0-9]+", str(Path(name).resolve()))
        ):
            raise ValueError("unresolved USB serial alias")
    if linux_host():
        unique([Path(p).resolve() for p in (gnss, cli, data)], "UART")


def validate(cfg: Config) -> None:
    if cfg.get("target") != "PHASE1_BENCH_PINMAP" or cfg.get("board") != "raspberry-pi-5-8gb":
        raise ValueError("unexpected carrier")
    gpio = cfg["gpio"]
    unique([pin for pins in gpio.values() for pin in pins], "GPIO")
    if any(type(pin) is not int for pins in gpio.values() for pin in pins) or any(
        type(cs) is not int for cs in cfg["spi0"].values()
    ):
        raise ValueError("integer pin numbers required")
    if {name: tuple(pins) for name, pins in gpio.items()} != PHASE1_BENCH_PINMAP:
        raise ValueError("bench pin drift")
    unique(list(cfg["i2c1"].values()), "I2C address")
    unique(list(cfg["spi0"].values()), "SPI select")
    if cfg["i2c1"] != {"veml7700": ALS, "tmp112_core": TMP[0], "tmp112_housing": TMP[1]} or cfg[
        "spi0"
    ] != {"imu_a": 0, "imu_b": 1}:
        raise ValueError("bus mismatch")
    uart = cfg["uart"]
    if set(uart) != {"gnss", "radar_cli", "radar_data"} or any(
        not isinstance(v, list) or len(v) != 2 or not isinstance(v[0], str) or type(v[1]) is not int
        for v in uart.values()
    ):
        raise ValueError("malformed UART mapping")
    serial_paths(uart["gnss"][0], uart["radar_cli"][0], uart["radar_data"][0])
    if uart.get("gnss") != ["/dev/ttyAMA0", 9600] or {k: v[1] for k, v in uart.items()} != {
        "gnss": 9600,
        "radar_cli": 115200,
        "radar_data": 921600,
    }:
        raise ValueError("invalid serial assignment")
    if cfg["external"] != dict(
        camera="usb3-uvc", radar="usb-uart-or-rj45", ai="pcie-hailo8l", companion="ble"
    ):
        raise ValueError("unexpected host mapping")
    if cfg["input_v"] != [12, 24] or cfg["protection"] != [
        "fuse",
        "bidirectional_tvs",
        "reverse_block",
        "iso7637_filter",
    ]:
        raise ValueError("incomplete input protection")
    if cfg["surge"] != dict(
        standards=["ISO7637-2", "ISO16750-2"],
        topology="opposed_common_anode",
        tvs="LDP01-35AY",
        reverse_controller="LM74700QDBVRQ1",
        series_fet="CSD19536KTT",
        standoff_v=30,
        screening_ceiling_v=60,
        reverse_controller_max_v=65,
    ):
        raise ValueError("unreviewed transient protection")
    if cfg["esd"] != dict(
        usb3="TPD4E05U06QDQARQ1",
        can="ESD2CAN24DBZRQ1",
        uart="TPD2E2U06QDBZRQ1",
        spi="TPD2E2U06QDBZRQ1",
        i2c="TPD2E2U06QDBZRQ1",
    ):
        raise ValueError("missing ESD coverage")
    rails = cfg["rails"]
    if set(rails) != {"SYS5", "SENS3V3"}:
        raise ValueError("unexpected rail")
    if (rails["SYS5"]["capacity_ma"], rails["SENS3V3"]["capacity_ma"]) != (8000, 1000):
        raise ValueError("rating differs from carrier modules")
    for name, driver, mv, loads in (
        ("SYS5", "U1", 5000, {"pi5_kit_usb", "U2"}),
        ("SENS3V3", "U2", 3300, {*cfg["i2c1"], *cfg["spi0"], "gnss", "pullups"}),
    ):
        rail = rails[name]
        if rail["driver"] != driver or rail["mv"] != mv or set(rail["loads_ma"]) != loads:
            raise ValueError("rail assignment")
        currents = list(rail["loads_ma"].values())
        if (
            any(type(i) is not int or i <= 0 for i in [*currents, rail["capacity_ma"]])
            or type(rail["hot_ma"]) is not int
            or not 0 < rail["hot_ma"] <= rail["capacity_ma"]
            or rail["mpn"] != ("LM70880QRRXRQ1" if name == "SYS5" else "TPS62160QDSGRQ1")
            or 4 * sum(currents) > 3 * rail["hot_ma"]
        ):
            raise ValueError("rail current budget")
    if (
        rails["SYS5"]["loads_ma"]["pi5_kit_usb"] < 5000
        or rails["SYS5"]["loads_ma"]["U2"] < 500
        or 5 * rails["SYS5"]["loads_ma"]["U2"] * 8 < 33 * sum(rails["SENS3V3"]["loads_ma"].values())
    ):
        raise ValueError("unbudgeted downstream load")


if __name__ == "__main__":
    from hardware.pcb.generate_pod_carrier_netlist import verify_export

    verify_export(CONFIG.parents[1] / "hardware/pcb/carrier")
    print("PHASE1_BENCH_PINMAP validated. PHYSICAL_GATE_OPEN")
