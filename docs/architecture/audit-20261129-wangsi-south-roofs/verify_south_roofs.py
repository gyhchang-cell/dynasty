"""Check each house's own route to its roof and the shared rooftop network."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.with_name("audit-20261126-wangsi-pump-court")))

from verify_route import AIR, D, H, JAVA, W, compressed, digest, index, load_grid, path, reachable
from build_wangsi import TILE, WOOD

HOUSE_COLUMNS = (7, 26, 57, 76)


def crop_house(grid, x, z):
    cropped = bytearray(len(grid))
    for y in range(H):
        for row in range(z - 10, z + 13):
            start = index(x - 1, y, row)
            end = start + 15
            cropped[start:end] = grid[start:end]
    return cropped


def main():
    grid = load_grid()
    above_street = grid.copy()
    above_street[:18 * W * D] = bytes(18 * W * D)
    checks = []
    roofs = []
    for z in (28, 48):
        for x in HOUSE_COLUMNS:
            front = (x + 6, 13, z)
            roof = (x + 6, 26, z + 6)
            roofs.append(roof)
            direct = reachable(crop_house(grid, x, z), front)
            detour = path(reachable(grid, front), roof)
            assert front in reachable(grid, roof)
            assert (roof in direct) == (z == 28)
            rec = {
                "house": [x, z], "door": front, "roof": roof,
                "reachable_within_house_corridor": roof in direct,
                "highest_reachable_foot_y_within_corridor": max(y for _, y, _ in direct),
                "whole_market_shortest_steps": len(detour) - 1,
            }
            if z == 48:
                assert (x + 6, 22, 42) in direct
                assert all(grid[index(col, 22, 41)] == WOOD for col in range(x + 5, x + 8))
                blocked = [(x + 5, 23, 41), (x + 6, 24, 41), (x + 7, 23, 41)]
                assert all(grid[index(*point)] == TILE for point in blocked)
                assert grid[index(x + 6, 23, 41)] == AIR
                assert max(y for _, y, _ in direct) == 22
                rec.update(tile_blocking_feet_or_head=blocked,
                           detour_min_z=min(t[2] for t in detour),
                           detour=compressed(detour))
            checks.append(rec)
    groups = {tuple(p for p in roofs if p in reachable(above_street, roof)) for roof in (roofs[0], roofs[2])}
    assert sorted(map(len, groups)) == [4, 4]
    west, east = sorted(groups)
    assert set(west).isdisjoint(east)
    crossing = path(reachable(grid, (32, 26, 54)), (63, 26, 54))
    assert len(crossing) - 1 == 181
    assert min(y for _, y, _ in crossing) == 13
    print(json.dumps(dict(
        java_layout_sha256=digest(JAVA),
        house_route_crop="local X from x-1 to x+13 and Z from z-10 to z+12",
        coordinate_system="structure-local XYZ, foot height unless material cell",
        housing=checks, roof_components_above_foot_y18=[west, east],
        representative_cross_market=dict(start=crossing[0], end=crossing[-1], steps=len(crossing)-1,
                                         lowest_foot_y=min(t[1] for t in crossing), route=compressed(crossing)),
        scope="Authored full-block geometry, adjacent horizontal motion with up to one-block elevation change and head clearance. Native parkour and long drops are outside this check.",
    ), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
