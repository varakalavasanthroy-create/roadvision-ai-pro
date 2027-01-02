"""Run 10E-R2 parametric reinforcement and heat-source placement proposal."""

from typing import Any

from mechanical.cad.spaceclaim.run10e_design import box, cylinder, design, prism


def design_r2() -> dict[str, Any]:
    config = design()
    glasses = {part["name"]: part for part in config["products"]["glasses"]}
    for side, x in ((-1, -72), (1, 68)):
        temple = glasses[f"TR90_CURVED_TEMPLE_{side}"]
        # Keep the original hinge interface and add a rounded 1.5 mm shoulder
        # along the temple root in the otherwise unused space above the beam.
        temple["unions"].extend([
            box(x, 9, 1.5, 4, 5.5, 2),
            cylinder([x, 14.5, 2], [1, 0, 0], 1.5, 4),
        ])
    # Move heat-generating envelopes forward within the existing cavities.
    # Component electrical and optical interfaces require separate qualification.
    glasses["LEFT_MCU_BOARD_ENVELOPE"]["shape"] = box(-71.2, 20.2, -1.2, 2.4, 12, 2.4)
    glasses["MICROLED_525NM_PERIPHERAL_MODULE"]["shape"] = box(65, 16.5, -3, 6, 12, 5)

    pod = {part["name"]: part for part in config["products"]["pod"]}
    shell = pod["IP67_HOUSING_PROPOSAL"]
    shell["post_cut_unions"] = []
    # The fins of the load spreaders sit inside the floor below the 8 mm PCB
    # datum. Each integral cross transfers a mount reaction over a wider area.
    for x, y in ((46, 30), (71, 30), (46, 43), (71, 43)):
        shell["post_cut_unions"].extend([
            prism([x - 7, y - 1.2, 5.25], [1, 0, 0], [0, 0, -1],
                  [[0, 0], [14, 0], [8, -2.4], [6, -2.4]], 2.4),
            prism([x + 1.2, y - 5, 5.25], [0, 1, 0], [0, 0, -1],
                  [[0, 0], [10, 0], [6, -2.4], [4, -2.4]], 2.4),
        ])
    config["study"] = "Run 10E-R2"
    config["thermal_screen"] = {
        "power_w_by_zone": {"left_mcu_board_envelope": .325, "microled_525nm_peripheral_module": .325},
        "nominal_ambient_c": 25, "stress_ambient_c": 40, "still_air_h_w_m2k": 5,
        "az91d_k_w_mk": 72, "tr90_k_w_mk": .22,
        "reference": "https://doi.org/10.3390/s20051446",
    }
    config["limitations"].append(
        "R2 rounded temple-root shoulder is an integral screening reinforcement. Component envelopes and "
        "elastic head-contact support require qualification. Literature reductions are not applied as credits."
    )
    return config
