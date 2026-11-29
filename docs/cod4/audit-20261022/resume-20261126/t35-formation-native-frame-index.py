"""Index preserved GUARD frame sources without inventing same-entity chronology."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
ART = ROOT / "docs/art/guard-proportion-v3/native/guard-proportion-final-02"
RECEIPT = ROOT / "docs/art/bestiary-v43/t35-paid-formation-root-20261120/capture-audit-receipt.json"


def read_state(number):
    name = f"{number:02d}-state.json"
    path = ART / name
    data = path.read_bytes()
    relative = str(path.relative_to(ROOT))
    assert hashlib.sha256(data).hexdigest() == expected[relative]
    views = sorted(path for path in ART.glob(f"{number:02d}-*.png"))
    return relative, json.loads(data), [
        {"path": str(view.relative_to(ROOT)), "sha256": hashlib.sha256(view.read_bytes()).hexdigest()}
        for view in views]


expected = json.loads(RECEIPT.read_text())["native_inputs"]
stage_path, stage, stage_images = read_state(18)
assert len(stage_images) == 1 and stage["frames"] == len(stage["renderedCounts"])
ids = [{row["id"] for row in sample["entities"]} for sample in stage["movementSamples"]]
assert all(row == ids[0] for row in ids) and len(ids[0]) == 18
closeups = []
for number in range(19, 23):
    path, state, images = read_state(number)
    assert len(images) == 1
    sample = state["serverMovement"][0]
    entity = sample["entities"][0]["id"]
    closeups.append({
        "stage": number,
        "source": path,
        "images": images,
        "fixture_local_entity_id": entity,
        "server_snapshot_settled": sample["settled"],
        "body_yaw_at_capture": state["bodyYaw"],
        "right_knee_range_over_stage_radians": state["actualKneeRange"][str(entity)],
    })
assert len({row["fixture_local_entity_id"] for row in closeups}) == 4
print(json.dumps({
    "ordinary_followers": {
        "source": stage_path,
        "images": stage_images,
        "server_fixture_settled_values": [sample["settled"] for sample in stage["movementSamples"]],
        "rendered_timing_frame_count": stage["frames"],
        "actual_native_image_count": len(stage_images),
        "right_knee_range_count": len(stage["actualRenderedRightKneeRadians"]),
        "scope": stage["scope"],
    },
    "separate_closeups": closeups,
    "same_paid_uuid_frames_for_turn_slot_change_hurt_resume": 0,
}, indent=2))
