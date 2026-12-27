"""Structured hexahedral mesh of the Run 7 three-layer Fluent coupon, SI units."""

from collections import defaultdict
from pathlib import Path


def write_mesh(path: Path) -> None:
    nx, ny = 70, 4
    z = [-0.0006, -0.0003] + [k * 0.0005 for k in range(33)]
    nz = len(z) - 1

    def node(i: int, j: int, k: int) -> int:
        return 1 + i + (nx + 1) * (j + (ny + 1) * k)

    def cell(i: int, j: int, k: int) -> int:
        return 1 + i + nx * (j + ny * k)

    def region(k: int) -> int:
        return 1 if k < 2 else 2 if k < 14 else 3

    faces: dict[str, list[str]] = defaultdict(list)
    # Right-hand normals point toward c0. Internal faces appear once.
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                a, b, c, d, e, f, g, h = [
                    node(i + u, j + v, k + w)
                    for u, v, w in [
                        (0, 0, 0),
                        (1, 0, 0),
                        (1, 1, 0),
                        (0, 1, 0),
                        (0, 0, 1),
                        (1, 0, 1),
                        (1, 1, 1),
                        (0, 1, 1),
                    ]
                ]
                n = cell(i, j, k)
                interior = "interior-" + str(region(k))

                def add(
                    name: str, vertices: tuple[int, ...], other: int = 0, here: int = n
                ) -> None:
                    faces[name].append(" ".join(format(x, "x") for x in (*vertices, here, other)))

                air = region(k) == 3
                if i == 0:
                    add("cabin-inlet" if air else "insulated", (a, d, h, e))
                if j == 0:
                    add("insulated", (a, e, f, b))
                if k == 0:
                    add("skin-contact", (a, b, c, d))
                if i == nx - 1:
                    add("outlet" if air else "insulated", (b, f, g, c))
                else:
                    add(interior, (b, f, g, c), n + 1)
                if j == ny - 1:
                    add("insulated", (d, c, g, h))
                else:
                    add(interior, (d, c, g, h), n + nx)
                if k == nz - 1:
                    add("insulated", (e, h, g, f))
                else:
                    add(
                        "coupled-" + str(k) if region(k + 1) != region(k) else interior,
                        (e, h, g, f),
                        n + nx * ny,
                    )
    total = sum(map(len, faces.values()))
    assert total == (nx + 1) * ny * nz + nx * (ny + 1) * nz + nx * ny * (nz + 1)
    last = node(nx, ny, nz)
    lines = ["(2 3)", f"(10 (0 1 {last:x} 0 3))", f"(10 (a 1 {last:x} 1 3)("]
    lines += [
        f"{i * 0.14 / nx:.12g} {j * 0.005 / ny:.12g} {zz:.12g}"
        for zz in z
        for j in range(ny + 1)
        for i in range(nx + 1)
    ]
    lines.extend(["))", f"(12 (0 1 {nx * ny * nz:x} 0))"])
    zones = []
    for idx, lo, hi, name in [(1, 0, 2, "tr90"), (2, 2, 14, "az91d"), (3, 14, nz, "air")]:
        kind = "fluid" if idx == 3 else "solid"
        lines.append(
            f"(12 ({idx:x} {1 + lo * nx * ny:x} {hi * nx * ny:x} {1 if idx == 3 else 17:x} 4))"
        )
        zones.append(f"(45 ({idx} {kind} {name})())")
    lines.append(f"(13 (0 1 {total:x} 0))")
    offset = 1
    for zid, (label, records) in enumerate(faces.items(), 20):
        kind, code = {"outlet": ("pressure-outlet", 5), "cabin-inlet": ("velocity-inlet", 10)}.get(
            label, ("interior", 2) if label.startswith("interior") else ("wall", 3)
        )
        lines.extend(
            [f"(13 ({zid:x} {offset:x} {offset + len(records) - 1:x} {code:x} 4)(", *records, "))"]
        )
        zones.append(f"(45 ({zid} {kind} {label})())")
        offset += len(records)
    path.write_text("\n".join(lines + zones) + "\n", "ascii")
