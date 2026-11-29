"""Check the authored floor-level courtyard routes against the fixed voxel record."""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURE = HERE.with_name("audit-20261120-marshal-courtyard-337") / "source-space.json"
PIECE = ROOT / "src/main/java/com/dynasty/blueprint/boss/MarshalCourtyardPiece.java"
AIR = "minecraft:air"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def flood(stands, start):
    assert start in stands
    reached = {start}
    queue = deque([start])
    while queue:
        x, z = queue.popleft()
        for point in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if point in stands and point not in reached:
                reached.add(point)
                queue.append(point)
    return reached


def check_segments(stands, corners):
    steps = 0
    for (x0, z0), (x1, z1) in zip(corners, corners[1:]):
        dx, dz = x1 - x0, z1 - z0
        assert (dx == 0) != (dz == 0)
        run = abs(dx) + abs(dz)
        assert all((x0 + i * dx // run, z0 + i * dz // run) in stands
                   for i in range(run + 1))
        steps += run
    return dict(corners=[(x, 1, z) for x, z in corners], horizontal_steps=steps)


def main():
    original = json.loads(FIXTURE.read_text())
    assert digest(PIECE) == original["source_sha256"]
    layers = {(row["y"], row["z"]): [
        block for block, count in row["runs_x"] for _ in range(count)
    ] for row in original["rows"] if row["y"] in (0, 1, 2)}
    stands = {(x, z) for x in range(33) for z in range(33)
              if str(layers[0, z][x]).startswith("minecraft:")
              and layers[0, z][x] != AIR
              and layers[1, z][x] == layers[2, z][x] == AIR}
    centre_adjacent = (16, 17)
    reachable = flood(stands, centre_adjacent)
    uses_boundary = {(x, z) for x, z in reachable if x in (0, 32) or z in (0, 32)}
    assert uses_boundary == {(x, 0) for x in range(13, 20)}
    gate_cut = {(x, 2) for x in range(13, 20)}
    assert not (flood(stands - gate_cut, centre_adjacent) & uses_boundary)
    routes = [
        ((16, 17), (4, 17), (4, 4), (16, 4), (16, 0)),
        ((16, 17), (28, 17), (28, 4), (16, 4), (16, 0)),
    ]
    result = dict(
        piece_sha256=digest(PIECE),
        fixed_voxel_record_sha256=digest(FIXTURE),
        coordinate_system="local source XYZ, feet at Y1",
        known_floor_boundary_exits=sorted((x, 1, z) for x, z in uses_boundary),
        gate_cross_section=sorted((x, 1, z) for x, z in gate_cut),
        inner_perimeter_returns=[check_segments(stands, route) for route in routes],
        scope="Authored full-block floor only; unknown terrain beyond the structure, runtime mechanisms, and block alteration excluded.",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
