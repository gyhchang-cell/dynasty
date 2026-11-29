"""Check every authored shaft boundary cell for an alternative opening."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools/blueprint"))
from review_chensha_architecture import load_coordinates

_, piece, _, _, _ = load_coordinates()
cell = piece.cell
# Enumerate the full outer shell. This checks for a second way into the shaft
# above the stair-search volume using the same unchanged geometry source.
shaft_boundary = {
    (x, y, z) for x in range(40, 45) for y in range(77) for z in range(6, 11)
    if x in (40, 44) or z in (6, 10) or y in (0, 76)
}
shaft_open = sorted(p for p in shaft_boundary if cell(*p) == "AIR")
expected_open = [(40, y, 8) for y in (1, 2, 3, 73, 74, 75)]
assert shaft_open == expected_open
assert all(cell(*p) == "MASONRY_0" for p in shaft_boundary - set(shaft_open))
west_side_of_low_opening = [
    {"position": (39, y, 8), "block": cell(39, y, 8)} for y in (1, 2, 3)
]
assert all(item["block"] == "QUARTZ_BLOCK" for item in west_side_of_low_opening)

expected = json.loads((HERE / "shaft-shell-readback.json").read_text())["coordinate_evidence"]
seen = {
    "cells_examined": len(shaft_boundary),
    "air_openings": [list(p) for p in shaft_open],
    "outside_low_opening": [{"position": list(i["position"]), "block": i["block"]} for i in west_side_of_low_opening],
}
assert seen == expected
print("Verified authored shaft cells:", len(shaft_boundary))
