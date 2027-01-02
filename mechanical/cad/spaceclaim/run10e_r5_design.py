"""R5 metal D5 insert and integral polymer bearing collars."""

from typing import Any

from mechanical.cad.spaceclaim.run10e_design import cylinder
from mechanical.cad.spaceclaim.run10e_r4_design import design_r4


def design_r5() -> dict[str, Any]:
    config = design_r4(keyway_mouth=True)
    parts = {part["name"]: part for part in config["products"]["pod"]}
    housing = parts["IP67_HOUSING_PROPOSAL"]
    # Integral collars spread the bearing reaction through the thin floor.
    housing["post_cut_unions"].extend(cylinder([x, y, 5.45], [0, 0, 1], 4.25, .48)
                                     for x, y in ((46, 30), (71, 30), (46, 43), (71, 43)))
    config["native_products"] = ["pod"]
    config["study"] = "Run 10E-R5 Al 6061-T6 D5 insert and polymer bearing collars"
    config["limitations"].append("The insert has the R2.75 keyway relief and a flat housing-facing flange. "
                                 "The candidate uses four integral polymer bearing collars. The 276 MPa yield "
                                 "is a specified screening input pending stock and post-molding temper qualification.")
    return config
