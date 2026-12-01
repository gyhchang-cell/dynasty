"""Trace dry routes from the chamber to the dock in authored Wangsi geometry."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.with_name("audit-20261126-wangsi-pump-court")))
from verify_route import AIR, JAVA, WATER, digest, index, load_grid, reachable
from build_wangsi import STONE

WEST = ((48, 110), (28, 110), (28, 118), (48, 118), (48, 123))
EAST = ((48, 110), (68, 110), (68, 118), (48, 118), (48, 123))


def main():
    grid = load_grid()

    def cell(x, y, z):
        return grid[index(x, y, z)]

    def assert_dry_stand(x, z):
        assert cell(x, 16, z) not in (AIR, WATER)
        assert cell(x, 17, z) == cell(x, 18, z) == AIR

    endpoints = {}
    for side, route in (("west", WEST), ("east", EAST)):
        steps = 0
        for (x1, z1), (x2, z2) in zip(route, route[1:]):
            assert x1 == x2 or z1 == z2
            steps += abs(x1-x2) + abs(z1-z2)
            for x in range(min(x1,x2),max(x1,x2)+1):
                for z in range(min(z1,z2),max(z1,z2)+1):
                    assert_dry_stand(x, z)
        start, end = ((x,17,z) for x,z in (route[0],route[-1]))
        assert end in reachable(grid, start) and start in reachable(grid, end)
        endpoints[side] = {"waypoints_xyz": [(x,17,z) for x,z in route], "horizontal_steps": steps}

    wall_openings = {str(x): [z for z in range(103,118) if cell(x,17,z) == cell(x,18,z) == AIR] for x in (29,67)}
    assert wall_openings == {"29":[109,110,111],"67":[109,110,111]}
    rear_opening = [x for x in range(20,77) if cell(x,17,119) == cell(x,18,119) == AIR]
    assert rear_opening == list(range(46,51))
    for x in range(42,55):
        assert all(cell(x,17,z) == cell(x,18,z) == STONE for z in range(113,117))
    assert all(cell(x,16,120) == AIR for x in (28,68))

    print(json.dumps({
        "source_sha256": {name: digest(JAVA.with_name(name)) for name in ("WangsiArchitecture.java","WangsiPiece.java")},
        "route": endpoints,
        "hall_side_openings_at_y17": wall_openings,
        "court_rear_opening_x_at_z119": rear_opening,
        "dais_bounds_at_y17_18": {"x":[42,54],"z":[113,116]},
        "side_direct_exit_missing_floor_at_xyz": [(28,16,120),(68,16,120)],
        "scope": "Dry voxel walk at foot Y17, without jumping. Excludes outside terrain, combat, interactions and shared saves.",
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
