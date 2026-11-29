"""Check the east egress against the authored Wangsi structure, offline."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.with_name("audit-20261126-wangsi-pump-court")))
from verify_route import AIR, JAVA, WATER, digest, index, load_grid, reachable
from build_wangsi import STONE

EGRESS = (
    (87, 13, 72), (87, 13, 85), (93, 13, 85), (93, 13, 66),
    (93, 13, 63), (48, 13, 63),
)
BRIDGE = (
    (48, 13, 63), (48, 13, 64), (48, 17, 68), (48, 17, 84),
    (48, 16, 85), (48, 17, 86), (48, 17, 89),
)


def trace(corners):
    cells = [corners[0]]
    for start, end in zip(corners, corners[1:]):
        steps = max(abs(b - a) for a, b in zip(start, end))
        delta = tuple((b - a) // steps for a, b in zip(start, end))
        assert tuple(a + steps * d for a, d in zip(start, delta)) == end
        assert sum(abs(d) for d in (delta[0], delta[2])) == 1
        cells.extend(
            tuple(a + i * d for a, d in zip(start, delta))
            for i in range(1, steps + 1)
        )
    return cells


def main():
    grid = load_grid()

    def block(x, y, z):
        return grid[index(x, y, z)]

    for x in range(86, 89):
        for z in range(68, 73):
            y = z - 60
            assert block(x, y, z) == STONE
            for water_y in range(y + 1, 12):
                assert block(x, water_y, z) == WATER
        assert block(x, 11, 67) == WATER
        assert block(x, 11, 70) == WATER
        assert block(x, 12, 71) == AIR
        assert block(x, 12, 86) == AIR

    route_receipts = {}
    for name, corners in (("east_egress_to_market", EGRESS), ("bridge_to_court_front", BRIDGE)):
        cells = trace(corners)
        for x, y, z in cells:
            assert block(x, y - 1, z) == STONE
            assert block(x, y, z) == block(x, y + 1, z) == AIR
        assert all(abs(a[1] - b[1]) <= 1 for a, b in zip(cells, cells[1:]))
        assert cells[-1] in reachable(grid, cells[0])
        assert cells[0] in reachable(grid, cells[-1])
        route_receipts[name] = {"corners": corners, "step_count": len(cells) - 1}

    result = {
        "java_layout_sha256": digest(JAVA),
        "coordinates": "structure-local XYZ; direction names refer to local plan",
        "east_treads": [{"x": [86, 88], "z": z, "surface_y": z - 60}
                        for z in range(68, 73)],
        "dry_landing": EGRESS[0],
        "misleading_edges": {"north_straight_water_gap_z": [67, 70],
                             "south_edge_of_landing_z": 85,
                             "south_next_cell_floor_y12_at_x87": "air"},
        "routes": route_receipts,
        "verification_scope": "authored voxels and dry standability in both directions; no swim, sprint, jumping physics, or live trap behavior",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
