"""Read authored Chensha geometry without starting a JVM or opening a world."""
from collections import Counter, deque
from functools import cache
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools/blueprint"))
from review_chensha_architecture import load_coordinates

_, piece, _, _, _ = load_coordinates()
source = (ROOT / "src/main/java/com/dynasty/dungeon/ChenshaPiece.java").read_text()
corner_body = source.split("returnSteleOffsets(){", 1)[1].split("}", 1)[0]
corners = tuple(tuple(map(int, coords)) for coords in re.findall(
    r"new BlockPos\((\d+),(\d+),(\d+)\)", corner_body
))
assert corners == ((20, 1, 9), (43, 1, 9), (20, 1, 22), (43, 1, 22))
lift = (41, 1, 8)
coffin = (31, 10, 17)
core = (24, 0, 12)
assert 'new BlockPos(41,1,8),"imperial_vault","return_lift",DungeonContent.ELEVATOR.get()' in source
directions = ((1, 0), (-1, 0), (0, 1), (0, -1))


@cache
def cell(x, y, z, opened=()):
    if (x, y, z) in opened or (x, y, z) == core:
        return "AIR"
    if (x, y, z) in (lift, coffin) or (x, y, z) in corners:
        return "MECHANISM_COLLISION"
    return piece.cell(x, y, z)


def inside(x, y, z):
    return 8 <= x <= 55 and 1 <= y <= 18 and 2 <= z <= 29


def supports(material, allow_mercury):
    if material is None or material in {"AIR", "WATER"} or material.startswith(("CHAIN", "LADDER")):
        return False
    return material != "MERCURY_CHANNEL" or allow_mercury


def stand(p, opened, allow_mercury):
    x, y, z = p
    return (
        inside(*p)
        and cell(x, y, z, opened) == cell(x, y + 1, z, opened) == "AIR"
        and supports(cell(x, y - 1, z, opened), allow_mercury)
    )


def neighbors(p, opened, mercury, drop):
    x, y, z = p
    for dx, dz in directions:
        nx, nz = x + dx, z + dz
        up = (nx, y + 1, nz)
        if stand(up, opened, mercury) and cell(x, y + 2, z, opened) == "AIR":
            yield up
        for distance in range(drop + 1):
            next_pos = (nx, y - distance, nz)
            if stand(next_pos, opened, mercury) and all(
                cell(nx, h, nz, opened) == "AIR" for h in range(y - distance, y + 2)
            ):
                yield next_pos
                break


def search(starts, ends, opened, mercury=False, drop=1):
    previous = {start: None for start in sorted(starts) if stand(start, opened, mercury)}
    queue = deque(previous)
    while queue:
        pos = queue.popleft()
        for next_pos in neighbors(pos, opened, mercury, drop):
            if next_pos not in previous:
                previous[next_pos] = pos
                queue.append(next_pos)
    finish = next((pos for pos in previous if pos in ends), None)
    path = deque()
    while finish is not None:
        path.appendleft(finish)
        finish = previous[finish]
    return list(path), previous


def approaches(pos, opened, mercury=False):
    x, y, z = pos
    return {(x + dx, y, z + dz) for dx, dz in directions
            if stand((x + dx, y, z + dz), opened, mercury)}


stairs_foot = {(x, 1, 28) for x in range(30, 35)}
result = {}
for corner in corners:
    opened = (corner,)
    starts = approaches(corner, ())
    ends = approaches(lift, opened)
    route, reachable = search(starts, ends, opened)
    permissive_route, _ = search(starts, ends, opened, mercury=True, drop=3)
    approach_from_stairs, _ = search(stairs_foot, starts, ())
    result[str(corner)] = {
        "closed_stele_dry_adjacent_cells": sorted(starts),
        "stair_foot_to_corner": approach_from_stairs,
        "corner_to_lift_dry": route,
        "corner_to_lift_allowing_mercury_and_3_block_drops": permissive_route,
        "dry_reachable_cells": len(reachable),
        "dry_reachable_cell_counts_by_y": dict(sorted(Counter(p[1] for p in reachable).items())),
    }

# Actual room voxels at the five-shaft footprint and its neighborhood.
rows = []
for y in range(0, 13):
    for z in range(5, 12):
        rows.append({"y": y, "z": z, "first_x": 37,
                     "materials": [cell(x, y, z) for x in range(37, 46)]})
assert cell(40, 1, 8) == cell(40, 2, 8) == "AIR"
assert cell(39, 1, 8) == cell(39, 2, 8) == "QUARTZ_BLOCK"
assert [cell(41, y, 8) for y in range(72, 76)] == ["MASONRY_0", "AIR", "AIR", "AIR"]
assert len([row for row in result.values() if row["corner_to_lift_dry"]]) == 1
assert not any(row["stair_foot_to_corner"] and row["corner_to_lift_dry"] for row in result.values())
input_paths = (
    "tools/blueprint/review_chensha_architecture.py",
    "src/main/java/com/dynasty/dungeon/ChenshaPiece.java",
    "src/main/java/com/dynasty/dungeon/ChenshaArchitecture.java",
    "src/main/java/com/dynasty/dungeon/ChenshaVaultLayout.java",
    "src/main/java/com/dynasty/dungeon/DungeonMechanismBlock.java",
    "src/main/java/com/dynasty/dungeon/DungeonMechanismBlockEntity.java",
    "src/main/java/com/dynasty/dungeon/ChenshaMercuryMoat.java",
)
report = {
    "scope": "Authored local voxel center points. Body uses two air cells and authored support. Crossing uses cardinal moves, at most one block up, and limited downward drops. This has no native collision, jump, sprint, ray, world or interaction evidence.",
    "coordinate_frame": "Coordinates are added to the ChenshaPiece origin. Feet coordinates are used for routes and interaction approaches.",
    "input_sha256": {p: sha256((ROOT / p).read_bytes()).hexdigest() for p in input_paths},
    "lower_stair_foot_candidates": sorted(stairs_foot),
    "lift": lift,
    "closed_lift_adjacent": sorted(approaches(lift, ())),
    "landing": (41, 73, 8),
    "landing_y72_to75": [cell(41, y, 8) for y in range(72, 76)],
    "shaft_mouth_xy_by_z8": {str(x): [cell(x, y, 8) for y in range(0, 7)] for x in range(37, 44)},
    "corners": result,
    "shaft_section": rows,
    "java_started": False,
    "game_started": False,
}
(OUT / "route-readback.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
for corner, row in result.items():
    print(corner, len(row["stair_foot_to_corner"]), len(row["corner_to_lift_dry"]),
          len(row["corner_to_lift_allowing_mercury_and_3_block_drops"]))
