"""Check the fixed bench contract before probing hardware or generating a netlist."""

from pathlib import Path
from typing import Any

import yaml

from pod.bench.sensors import ALS, PHASE1_BENCH_PINMAP, TMP

CONFIG = Path(__file__).resolve().parents[2] / "config/hardware_pinmux_arch_c.yaml"
Config = dict[str, Any]


def load() -> Config:
    cfg: Config = yaml.safe_load(CONFIG.read_bytes())
    validate(cfg)
    return cfg


def unique(values: list[Any], name: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"conflicting {name}")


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
    unique([Path(item[0]).resolve() for item in uart.values()], "UART")
    if (
        uart.get("gnss") != ["/dev/ttyAMA0", 9600]
        or {k: v[1] for k, v in uart.items()}
        != {"gnss": 9600, "radar_cli": 115200, "radar_data": 921600}
        or any(not v[0].startswith("/dev/") for v in uart.values())
    ):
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
    rails = cfg["rails"]
    if set(rails) != {"SYS5", "SENS3V3"}:
        raise ValueError("unexpected rail")
    if (rails["SYS5"]["capacity_ma"], rails["SENS3V3"]["capacity_ma"]) != (6000, 500):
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
            or sum(currents) > rail["capacity_ma"]
        ):
            raise ValueError("rail current budget")
    if (
        rails["SYS5"]["loads_ma"]["pi5_kit_usb"] < 5000
        or rails["SYS5"]["loads_ma"]["U2"] < rails["SENS3V3"]["capacity_ma"]
    ):
        raise ValueError("unbudgeted downstream load")


if __name__ == "__main__":
    load()
    print("PHASE1_BENCH_PINMAP validated. PHYSICAL_GATE_OPEN")
