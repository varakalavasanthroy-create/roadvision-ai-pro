"""Run 10E-R3 load-path proposal with kernel rounds and unchanged interface datums."""

from typing import Any

from mechanical.cad.spaceclaim.run10e_design import box, cylinder
from mechanical.cad.spaceclaim.run10e_r2_design import design_r2


def design_r3(temple_collar: bool = False, left_root_rounds: bool = False,
              d5_edge_rounds: bool = False) -> dict[str, Any]:
    config = design_r2()
    config["study"] = "Run 10E-R3"
    glasses = {part["name"]: part for part in config["products"]["glasses"]}
    for center in (-5, 5):
        pad = glasses[f"TR90_NOSE_PAD_{center}"]
        pad["shape"] = box(center - 2.5, 0, -10, 5, 11, 1.6)
        # Keep the footprint and brow datum. The 1.95 mm depth maintains
        # clearance to the Rx clip starting at y=2 mm.
        pad["unions"] = [box(center - 2.4, 0, -8.6, 4.8, 1.95, 8.6)]
        pad["rounds"] = [{"center_mm": [center, 1.95, -8.4], "radius_mm": 1.5}]
    for side, x in ((-1, -72), (1, 68)):
        temple = glasses[f"TR90_CURVED_TEMPLE_{side}"]
        temple["unions"][-2:] = [box(x, 9, 1.5, 4, 5.5, 3.5)]
        temple["rounds"] = [{"center_mm": [x + 2, 14.5, 2], "radius_mm": 1.5}]
    if temple_collar:
        # The initial R3 hotspot moved to the right housing entrance at
        # (68, 15, 2). Continue its section to the hinge without closing the
        # cavity or moving the electronics, then round the collar nose.
        right = glasses["TR90_CURVED_TEMPLE_1"]
        right["unions"][-1] = box(64, 9, -4, 8, 6.4, 8)
        right["rounds"] = [{"center_mm": [64, 9, 0], "radius_mm": 1.5}]
        config["study"] = "Run 10E-R3 temple collar iteration"
    if left_root_rounds:
        # Fine-mesh +X peak at the rear battery housing shoulder. Blend the
        # three re-entrant edges with the contact and battery datums retained.
        left = glasses["TR90_CURVED_TEMPLE_-1"]
        left["rounds"].extend({"center_mm": center, "radius_mm": 1.5}
                              for center in ([-68, 122, 0], [-70, 122, 2], [-70, 122, -2]))
        config["study"] = "Run 10E-R3 bilateral temple root iteration"

    pod = {part["name"]: part for part in config["products"]["pod"]}
    key = pod["D5_KEYED_QUICK_RELEASE"]
    key["density_g_cm3"] = 2.70
    web_bottom = 2.2 if d5_edge_rounds else 2.4
    key["shape"] = box(35, 20, web_bottom, 45, 30, 4-web_bottom)
    fasteners = ((46, 30), (71, 30), (46, 43), (71, 43))
    key["unions"] = [cylinder([x, y, 0], [0, 0, 1], 4.1, web_bottom+.1) for x, y in fasteners]
    key["rounds"] = [{"center_mm": [x, y, web_bottom], "radius_mm": 2.0} for x, y in fasteners]
    if d5_edge_rounds:
        # Medium-mesh governing D5 stress was at the rear outer corner
        # (80, 50, 4). Keep the keyed notch and round the other plan corners.
        key["rounds"].extend({"center_mm": [x, y, (web_bottom+4)/2], "radius_mm": 2.0}
                             for x, y in ((80, 50), (80, 20), (35, 50)))
        config["study"] = "Run 10E-R3 D5 web and outer corner iteration"
    key["material_screen"] = "AL6061_T6"
    shell = pod["IP67_HOUSING_PROPOSAL"]
    shell["post_cut_unions"] = [cylinder([x, y, 5.25], [0, 0, 1], 2.5, 2.5) for x, y in fasteners]
    shell["rounds"] = [{"center_mm": [x, y, 5.5], "radius_mm": 2.0} for x, y in fasteners]
    for x in (20, 88):
        for y in (25, 50):
            standoff = pod[f"M2P5_STANDOFF_{x}_{y}"]
            standoff["shape"] = cylinder([x, y, 5.5], [0, 0, 1], 3.2, 2.5)
            standoff["material_screen"] = "AL6061_T6"

    config["computational_repair"] = True
    config["limitations"].append("The R3 load paths, T6 temper and bonded support representation are screening assumptions. "
                                 "D5 key mating, fastener preload and pad compliance require separate qualification.")
    return config
