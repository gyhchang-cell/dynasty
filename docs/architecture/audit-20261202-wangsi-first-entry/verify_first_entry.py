"""Read back the authored approach beneath the Yin-Yang Gate."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.with_name("audit-20261126-wangsi-pump-court")))
from verify_route import AIR, JAVA, digest, index, load_grid, reachable
from build_wangsi import STONE, WOOD


def foot_y(z):
    if z <= 8:
        return 41
    return max(13, 49 - z)


def main():
    grid = load_grid()

    def cell(x, y, z):
        return grid[index(x, y, z)]

    gate_width = range(45, 52)
    path = [(48, foot_y(z), z) for z in range(1, 39)]
    assert sum(a[1] - b[1] == 1 for a, b in zip(path, path[1:])) == 28
    assert all(a[1] - b[1] in (0, 1) for a, b in zip(path, path[1:]))

    for x in gate_width:
        assert cell(x, 40, 0) == 0
        assert all(cell(x, y, 0) == AIR for y in (41, 42, 43))
        assert cell(x, 44, 1) == WOOD
        for _, y, z in path:
            assert cell(x, y - 1, z) == STONE
            assert all(cell(x, yy, z) == AIR for yy in range(y, y + 3))
    assert all(cell(x, 41, 1) == STONE for x in (44, 52))
    start, end = path[0], path[-1]
    assert end in reachable(grid, start)
    assert start in reachable(grid, end)

    piece = JAVA.with_name("WangsiPiece.java")
    structure = JAVA.with_name("WangsiStructure.java")
    assert 'new BlockPos(48,44,0),"阴阳界"' in piece.read_text()
    assert "BlockPos(x,high-40,z)" in structure.read_text()
    assert "GenerationStub(origin.offset(48,41,3)" in structure.read_text()

    print(json.dumps({
        "source_sha256": {source.name: digest(source) for source in (JAVA, piece, structure)},
        "coordinate_scope": "local structure XYZ",
        "gate_width_x": [45, 51],
        "entrance_sign_xyz": [48, 44, 0],
        "inner_lintel_clear_height": 3,
        "minimum_verified_air_height": 3,
        "terrain_owned_threshold_floor": {"x": [45, 51], "y": 40, "z": 0},
        "structural_start": start,
        "market_first_level_step": [48, 13, 36],
        "market_route_end": end,
        "one_block_risers": 28,
        "route_xyz": path,
        "dry_reverse_reachable": True,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
