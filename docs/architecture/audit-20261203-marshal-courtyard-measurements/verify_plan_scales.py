"""Replay the scale-bar measurements and check the bound arena evidence offline."""

import hashlib
import json
from math import dist, isclose
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_binding(binding):
    path = (HERE / binding["path"]).resolve()
    assert path.is_relative_to(PROJECT), path
    assert hashlib.sha256(path.read_bytes()).hexdigest() == binding["sha256"], path
    return path


def verify_plan(plan):
    check_binding(plan["local_image"])
    scale = plan["scale_bar"]
    pixels_per_metre = dist(*scale["endpoints_px"]) / scale["metres"]
    route = plan["route_px"]
    direct = dist(route[0], route[-1]) / pixels_per_metre
    walked = sum(dist(a, b) for a, b in zip(route, route[1:])) / pixels_per_metre
    assert walked > direct
    assert len(route) == len(plan["route_landmarks"])
    assert isclose(direct, plan["straight_metres"], abs_tol=0.01)
    assert isclose(walked, plan["route_metres"], abs_tol=0.01)
    print(f'{plan["name"]}  {direct:.1f} m / {walked:.1f} m')


def verify_gate_mark_spacing(record):
    check_binding(record["local_image"])
    assert_ledger_entry(record["ledger"], record["reference_id"])
    pixels_per_metre = dist(*record["scale_endpoints_px"]) / record["scale_metres"]
    distance = dist(*record["gate_mark_centres_px"]) / pixels_per_metre
    assert isclose(distance, record["direct_metres"], abs_tol=0.01)
    print(f'{record["name"]}  门位标记相距 {distance:.1f} m')


def assert_ledger_entry(binding, reference_id):
    ledger = read_json(check_binding(binding))
    entries = ledger.get("new_entries", ledger.get("entries", []))
    assert reference_id in {entry["id"] for entry in entries}, reference_id


def main():
    record = read_json(HERE / "门院尺度与门间路线.json")
    arena = record["arena"]
    geometry = read_json(check_binding(arena["geometry_receipt"]))
    returns = read_json(check_binding(arena["exit_receipt"]))
    piece = check_binding(arena["current_piece"])
    check_binding(arena["current_structure"])
    assert returns["piece_sha256"] == hashlib.sha256(piece.read_bytes()).hexdigest()
    assert arena["footprint_blocks"] == geometry["footprint_cells"]
    assert arena["inner_blocks"] == geometry["inner_open_cells"]
    assert arena["gate_blocks"] == geometry["gate_open_cells"]
    assert isclose(arena["gate_ratio_to_inner_width"], arena["gate_blocks"][0] / arena["inner_blocks"][0])
    assert returns["known_floor_boundary_exits"] == [[x, 1, 0] for x in range(13, 20)]
    assert returns["gate_cross_section"] == [[x, 1, 2] for x in range(13, 20)]
    assert arena["exit_count"] == 1 and arena["dual_gate_spacing"] is None
    for route in returns["inner_perimeter_returns"]:
        corners = route["corners"]
        steps = sum(abs(a[0] - b[0]) + abs(a[2] - b[2]) for a, b in zip(corners, corners[1:]))
        assert all(point[1] == 1 for point in corners)
        assert steps == route["horizontal_steps"] == arena["existing_return_trace_blocks"]
    measured_ids = set()
    for plan in record["measured_plans"]:
        assert plan["reference_id"] not in measured_ids
        assert_ledger_entry(plan["ledger"], plan["reference_id"])
        measured_ids.add(plan["reference_id"])
        verify_plan(plan)
    for row in record["published_dimensions"]:
        assert_ledger_entry(row["ledger"], row["reference_id"])
        if "local_image" in row:
            check_binding(row["local_image"])
    verify_gate_mark_spacing(record["gate_mark_spacing"])
    print(f'已校验 {len(measured_ids)} 幅图、{len(record["published_dimensions"])} 处已刊尺寸与现有演武院源码。')


if __name__ == "__main__":
    main()
