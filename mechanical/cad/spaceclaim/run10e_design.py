"""Parametric design proposal in mm; detailed supplier interfaces remain unqualified."""

from __future__ import annotations

import math
from typing import Any


def box(x: float, y: float, z: float, a: float, b: float, c: float) -> dict[str, Any]:
    return {"kind": "box", "dimensions": [x, y, z, a, b, c]}


def cylinder(origin: list[float], axis: list[float], radius: float, length: float) -> dict[str, Any]:
    return {"kind": "cylinder", "origin": origin, "axis": axis, "radius": radius, "length": length}


def prism(origin: list[float], u: list[float], v: list[float], points: list[list[float]], depth: float) -> dict[str, Any]:
    return {"kind": "prism", "origin": origin, "u": u, "v": v, "points": points, "depth": depth}


def design() -> dict[str, Any]:
    products: dict[str, list[dict[str, Any]]] = {"glasses": [], "pod": []}

    def add(product: str, name: str, density: float, shape: dict[str, Any], *,
            cuts: list[dict[str, Any]] | None = None, unions: list[dict[str, Any]] | None = None) -> None:
        products[product].append({"name": name, "density_g_cm3": density, "shape": shape,
                                  "cuts": cuts or [], "unions": unions or []})

    add("glasses", "AZ91D_BROW_D6_DATUM", 1.81, box(-72, 0, 0, 144, 5, 4))
    for side in (-1, 1):
        x = -68.0 if side == -1 else 9.0
        add("glasses", f"TR90_LENS_RIM_{side}", 1.01, box(x, 0, -32, 59, 1.5, 32),
            cuts=[box(x + 2, -.1, -30, 55, 1.7, 27)])
        lens_x = x + 2
        cuts = [box(42, .39, -11, 20, .72, 8)] if side == 1 else []
        add("glasses", f"CLEAR_LENS_ENVELOPE_{side}", 1.2, box(lens_x, .4, -30, 55, .7, 27), cuts=cuts)
        hinge_x = -72 if side == -1 else 68
        add("glasses", f"TI_SPRING_HINGE_{side}", 4.51, box(hinge_x, 5, -2, 4, 4, 4))
        housing = box(-72, 72, -4, 8, 50, 8) if side == -1 else box(64, 15, -4, 8, 25, 8)
        cavity = box(-71.4, 72.6, -3.4, 6.8, 48.8, 6.8) if side == -1 else box(64.6, 15.6, -3.4, 6.8, 23.8, 6.8)
        chip_x = -71.5 if side == -1 else 68.5
        cuts = [cavity, box(chip_x, 60, -2.01, 3, 3, .46)]
        if side == -1:
            cuts.append(box(-71.4, 20, -1.4, 2.8, 20, 2.8))
        add("glasses", f"TR90_CURVED_TEMPLE_{side}", 1.01,
            {"kind": "curved_temple", "x": hinge_x, "start_y": 9, "width": 4,
             "section_height": 4, "arc_radius": 20, "centerline_length": 148},
            unions=[housing], cuts=cuts)
        add("glasses", f"TMP112_CONTACT_SENSOR_{side}", 3.0, box(chip_x + .05, 60.05, -1.96, 2.9, 2.9, .35))
    add("glasses", "MICROLED_525NM_PERIPHERAL_MODULE", 2.0, box(65, 18, -3, 6, 15, 5))
    add("glasses", "LEFT_MCU_BOARD_ENVELOPE", 1.8, box(-71.2, 20.2, -1.2, 2.4, 19.6, 2.4))
    add("glasses", "LEFT_200MAH_LIPO_ENVELOPE", 2.1, box(-71, 75, -3, 6, 44, 5))
    add("glasses", "UPPER_RIGHT_WAVEGUIDE_ZONE", 2.45, box(42, .4, -11, 20, .7, 8))
    add("glasses", "BROW_IMU_ALS_HOUSING", 1.01, box(-4, 5, 0, 8, 5, 4),
        cuts=[box(-3.5, 5.5, .5, 7, 4, 3)])
    add("glasses", "ICM42688P_BROW_MODULE", 2.0, box(-2.5, 6, 1, 2, 3, 1))
    add("glasses", "VEML7700_BROW_MODULE", 2.0, box(.5, 6, 1, 2.5, 3, 1))
    add("glasses", "MAGNETIC_RX_CLIP", 1.02, box(-8, 2, -5, 16, 3, 5),
        cuts=[box(-6, 2, -5, 12, 2, 4)])
    for center in (-5.0, 5.0):
        add("glasses", f"TR90_NOSE_PAD_{center:g}", 1.01, box(center - 2.5, 0, -10, 5, 11, 1),
            unions=[box(center - .25, 0, -9, .5, .5, 9)])

    angle = math.radians(15)
    sine, cosine, tangent = math.sin(angle), math.cos(angle), math.tan(angle)

    def front_y(z: float) -> float:
        return 2 + tangent * (28 - z)

    # u=X, v=down the tilted face; inward normal=(0,cos15,sin15).
    face_origin = [4.0, front_y(25), 25.0]
    u, v, normal = [1.0, 0.0, 0.0], [0.0, sine, -cosine], [0.0, cosine, sine]

    def face_rect(x: float, down: float, normal_mm: float, width: float, height: float, depth: float) -> dict[str, Any]:
        origin = [face_origin[i] + u[i] * x + v[i] * down + normal[i] * normal_mm for i in range(3)]
        return prism(origin, u, v, [[0, 0], [width, 0], [width, height], [0, height]], depth)

    outer: list[list[float]] = [[front_y(4), 4], [62, 4], [62, 28], [front_y(28), 28]]
    inner: list[list[float]] = [[front_y(5.5) + 1.8, 5.5], [60.5, 5.5], [60.5, 26.5], [front_y(26.5) + 1.8, 26.5]]
    shell = prism([0, 0, 0], [0, 1, 0], [0, 0, 1], outer, 115)
    shell_cavity = prism([1.5, 0, 0], [0, 1, 0], [0, 0, 1], inner, 112)
    camera_origin = [99.0, front_y(17), 17.0]
    camera_cut = cylinder([camera_origin[i] - normal[i] for i in range(3)], normal, 6.2, 14)
    gland_cut = cylinder([96, 59, 16], [0, 1, 0], 4.2, 10)
    add("pod", "IP67_HOUSING_PROPOSAL", 1.2, shell,
        cuts=[shell_cavity, face_rect(-.2, -.2, -.1, 78.4, 16.4, 4), camera_cut, gland_cut,
              *[box(x, y, 26.4, 8, 8, 1.7) for x, y in ((28, 33), (45, 32), (66, 34))]])
    add("pod", "ASA_RADOME_0P900MM_15DEG", 1.07, face_rect(0, 0, 0, 78, 16, .9))
    add("pod", "PTFE_LINER_0P350MM", 2.2, face_rect(0, 0, .9, 78, 16, .35))
    gasket = face_rect(-.2, -.2, 0, 78.4, 16.4, 1.4)
    add("pod", "RADOME_PERIMETER_GASKET", 1.15, gasket,
        cuts=[face_rect(0, 0, -.1, 78, 16, 1.6)])
    add("pod", "RADAR_PATCH_REFERENCE_BOARD_AIRGAP_1P900MM", 1.9, face_rect(0, 0, 3.15, 78, 16, .254))
    # Four 1 mm triangular frame edges lie outside the uniform RF slab.
    drip_origin = [face_origin[i] + v[i] * 17 for i in range(3)]
    add("pod", "PERIMETER_1MM_45DEG_DRIP_EDGE", 1.07,
        prism(drip_origin, [0, -cosine, -sine], [0, sine, -cosine], [[0, 0], [1, 0], [0, 1]], 78))
    top_origin = [face_origin[i] + u[i]*78 - v[i] for i in range(3)]
    add("pod", "TOP_PERIMETER_1MM_45DEG_DRIP_EDGE", 1.07,
        prism(top_origin, [0, -cosine, -sine], [0, -sine, cosine], [[0, 0], [1, 0], [0, 1]], 78))
    left_origin = [face_origin[i] - u[i] - v[i] for i in range(3)]
    add("pod", "LEFT_PERIMETER_1MM_45DEG_DRIP_EDGE", 1.07,
        prism(left_origin, [0, -cosine, -sine], [-1, 0, 0], [[0, 0], [1, 0], [0, 1]], 18))
    right_origin = [face_origin[i] + u[i]*79 + v[i]*17 for i in range(3)]
    add("pod", "RIGHT_PERIMETER_1MM_45DEG_DRIP_EDGE", 1.07,
        prism(right_origin, [0, -cosine, -sine], [1, 0, 0], [[0, 0], [1, 0], [0, 1]], 18))
    camera_back = [camera_origin[i] + normal[i] * .5 for i in range(3)]
    add("pod", "RECESSED_HDR_CAMERA_BARREL", 2.7, cylinder(camera_back, normal, 6, 10),
        cuts=[cylinder([camera_back[i] - normal[i] * .1 for i in range(3)], normal, 4.1, 10.2)])
    add("pod", "CAMERA_BARREL_TO_HOUSING_SEAL", 1.15,
        cylinder(camera_back, normal, 6.2, 3),
        cuts=[cylinder([camera_back[i] - normal[i] * .1 for i in range(3)], normal, 6, 3.2)])
    add("pod", "HDR_CAMERA_LENS_ENVELOPE", 2.45,
        cylinder([camera_back[i] + normal[i] * .2 for i in range(3)], normal, 4, 1))
    # Close the nominal barrel/lens clearance for the sealed CHT domain. Physical
    # compression and IP67 performance remain unverified assembly requirements.
    camera_seal = [camera_back[i] + normal[i] * .2 for i in range(3)]
    add("pod", "CAMERA_RADIAL_SEALING_RING", 1.15,
        cylinder(camera_seal, normal, 4.1, 1),
        cuts=[cylinder([camera_seal[i] - normal[i] * .1 for i in range(3)], normal, 4, 1.2)])
    add("pod", "CNC_ALUMINUM_TOP_HEATSINK", 2.7, box(10, 20, 28, 95, 40, 1.2))
    for index in range(20):
        add("pod", f"ALUMINUM_FIN_{index:02}", 2.7, box(12 + index * 4.5, 20, 29.2, 1, 40, 12))
    mount = box(35, 20, 0, 45, 30, 4)
    add("pod", "D5_KEYED_QUICK_RELEASE", 1.3, mount, cuts=[box(35, 20, 0, 8, 9, 4)])
    for x in (18.0, 97.0):
        cup = cylinder([x, 42, 0], [0, 0, 1], 10, 4)
        add("pod", f"SUCTION_PAD_{x:g}", 1.15, cup,
            cuts=[cylinder([x, 42, 1.4], [0, 0, 1], 6.2, 2.7)])
        add("pod", f"MAGNET_{x:g}", 7.5, cylinder([x, 42, 1.5], [0, 0, 1], 6, 2))
    add("pod", "REAR_316SS_SAFETY_TETHER_LUG", 8.0, box(99, 60, 0, 14, 7, 4),
        cuts=[box(103, 62, -.1, 6, 3, 4.2)])
    add("pod", "IP68_M8_GLAND_ENVELOPE", 1.3, cylinder([96, 56, 16], [0, 1, 0], 4, 12),
        cuts=[cylinder([96, 55.9, 16], [0, 1, 0], 2, 12.2)])
    add("pod", "GLAND_CABLE_4MM_SEALING_ENVELOPE", 1.3,
        cylinder([96, 56, 16], [0, 1, 0], 2, 12))
    add("pod", "GLAND_TO_HOUSING_RADIAL_SEAL", 1.15,
        cylinder([96, 59, 16], [0, 1, 0], 4.2, 3),
        cuts=[cylinder([96, 58.9, 16], [0, 1, 0], 4, 3.2)])
    add("pod", "MAIN_PCB_ENVELOPE", 1.9, box(15, 20, 8, 78, 35, 1.6),
        cuts=[cylinder([x, y, 7.9], [0, 0, 1], 1.35, 1.8) for x in (20, 88) for y in (25, 50)])
    for x in (20, 88):
        for y in (25, 50):
            add("pod", f"M2P5_STANDOFF_{x}_{y}", 2.7, cylinder([x, y, 5.5], [0, 0, 1], 2.4, 2.5),
                cuts=[cylinder([x, y, 5.4], [0, 0, 1], 1.1, 2.7)])
    for name, shape in (("IMX8MP_3P5W", box(25, 30, 9.6, 14, 14, 2)),
                        ("AWR2944_2P2W_BGA_ENVELOPE", box(43, 30, 9.6, 12, 12, 2)),
                        ("HAILO8L_2P0W_ENVELOPE", box(62, 30, 9.6, 18, 18, 2)),
                        ("D6_CHASSIS_IMU", box(82, 32, 9.6, 3, 3, 1))):
        add("pod", name, 2.0, shape)
    for name, x, y in (("IMX8MP", 28, 33), ("AWR2944", 45, 32), ("HAILO8L", 66, 34)):
        add("pod", f"{name}_TIM_PAD", 2.3, box(x, y, 11.6, 8, 8, .3))
        add("pod", f"{name}_AL_HEAT_PEDESTAL", 2.7, box(x, y, 11.9, 8, 8, 16.1))
    return {
        "schema_version": 1, "products": products,
        "payload_allowance_g": {"glasses": 20.0, "pod": 226.0},
        "payload_allowance_source": "Unchanged mechanical/cad/budget.json totals; conservative allowance in addition to modeled envelopes",
        "targets": {"frame_width_mm": 144, "temple_centerline_length_mm": 148,
                    "asa_mm": .9, "ptfe_mm": .35, "air_gap_mm": 1.9, "face_tilt_deg": 15,
                    "lens_vlt_target_pct": 85, "coupler_datum_limit_mm": .05},
        "limitations": [
            "Parametric design proposal; supplier footprints/interfaces remain UNASSIGNED in the source BOM.",
            "VLT, optical eyebox/foveal obstruction, IP67/IP68 sealing and magnet/suction retention require physical evidence.",
            "The 1 mm drip feature is a perimeter frame edge, not a taper through the uniform 0.9 mm RF aperture.",
            "PCB/package/component shapes are envelopes; the 266 solder balls, copper layers and solder constitutive data are absent.",
            "Mass includes conservative legacy payload allowances in addition to explicitly modeled envelope solids.",
        ],
    }
