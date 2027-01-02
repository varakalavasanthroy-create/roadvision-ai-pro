"""Reinforce the measured D5 shoulder while retaining the R3 mounting datums."""

from typing import Any

from mechanical.cad.spaceclaim.run10e_design import prism
from mechanical.cad.spaceclaim.run10e_r3_design import design_r3


def design_r4(keyway_mouth: bool = False) -> dict[str, Any]:
    config = design_r3(d5_edge_rounds=True)
    key = next(part for part in config["products"]["pod"] if part["name"] == "D5_KEYED_QUICK_RELEASE")
    # The R3 fine-mesh maximum was at (36, 49.732, 4) mm. The integral taper
    # thickens that shoulder from 1.8 mm to 3.3 mm without moving the upper
    # mounting face, the four bearing seats, or the keyway's straight sides.
    key["unions"].append(prism([35, 43, .7], [0, 1, 0], [0, 0, 1],
                               [[0, 1.5], [3, 0], [7, 0], [7, 1.55], [0, 1.55]], 8))
    key["rounds"][-3:] = [
        {"center_mm": [80, 50, 3.1], "radius_mm": 2.5},
        {"center_mm": [80, 20, 3.1], "radius_mm": 2.5},
        {"center_mm": [35, 50, 2.35], "radius_mm": 2.75},
        {"center_mm": [43, 24.5, 4], "radius_mm": .5},
        {"center_mm": [39, 29, 4], "radius_mm": .5},
    ]
    config["study"] = "Run 10E-R4 D5 shoulder reinforcement"
    config["limitations"].append("The R4 changes are a local 1.5 mm shoulder reinforcement, R2.75 mm hotspot round, "
                                 "and R0.5 mm keyway entry blends. Preserved CAD datums still require a mating-part fit check.")
    if keyway_mouth:
        # The R4 medium +Z peak moved to the small blend's exit at (35, 29.5, 4).
        # Round the convex plan edges of the keyway mouth into the open area.
        key["rounds"].extend({"center_mm": center, "radius_mm": 2.75}
                             for center in ([35, 29, 3.1], [43, 20, 3.1]))
        config["study"] = "Run 10E-R4 D5 keyway mouth relief"
        config["limitations"].append("The keyway-mouth variant rounds the two open entrance corners to R2.75 mm. "
                                     "The straight gauge and mounting-face datums are retained.")
    return config
