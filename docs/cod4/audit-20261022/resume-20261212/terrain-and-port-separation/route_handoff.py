"""Bind T35 navigation thresholds to installed Forge sources without running Java."""
import hashlib
import json
from pathlib import Path
import struct
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[5]
OUT = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def float32(value):
    return struct.unpack(">f", struct.pack(">f", value))[0]


def source_clip(name, fragments, archive):
    member, = [p for p in archive.namelist() if p.endswith(f"/{name}.java")]
    data = archive.read(member)
    lines = data.decode().splitlines()
    refs = {}
    for fragment in fragments:
        matches = [i for i, line in enumerate(lines, 1) if fragment in line]
        assert matches, (member, fragment)
        refs[fragment] = matches
    return {"member": member, "sha256": sha(data), "lines": refs}


def main():
    source = ROOT / "src/main/java/com/dynasty/entity/ImperialSoldier.java"
    data = source.read_bytes()
    body = data.decode()
    assert all(fragment in body for fragment in (
        "extends PathfinderMob", "if(!ground||error<.12*.12)getNavigation().stop()",
        "else if(tickCount%5==0)getNavigation().moveTo", "Math.abs(delta.y)>.1",
    ))
    for override in ("createNavigation(", "setCanOpenDoors(", "setCanPassDoors(",
                     "new OpenDoorGoal(", "setMaxUpStep("):
        assert override not in body, override
    shape_receipt = json.loads((OUT / "t35-door-and-slope.json").read_text())
    forge_path = ROOT / shape_receipt["native_shape_source"]["path"]
    with ZipFile(forge_path) as archive:
        requirements = {
            "Mob": ("new GroundPathNavigation", "this.navigation.tick()", "this.moveControl.tick()"),
            "LivingEntity": ("this.setMaxUpStep(0.6F)",),
            "IForgeEntity": ("default float getStepHeight()",),
            "NodeEvaluator": ("protected boolean canOpenDoors", "protected boolean canPassDoors"),
            "GroundPathNavigation": ("this.nodeEvaluator.setCanPassDoors(true)",),
            "WalkNodeEvaluator": ("voxelshape.max(Direction.Axis.Y)", "getMobJumpHeight()",
                                  "Math.max(1.125D", "this.canOpenDoors() && flag",
                                  "DOOR_OPEN && !flag", "this.hasCollisions(aabb)"),
            "BlockPathTypes": ("DOOR_OPEN(0.0F)", "DOOR_WOOD_CLOSED(-1.0F)", "DOOR_IRON_CLOSED(-1.0F)"),
            "PathNavigation": ("this.getGroundY(vec32)", "this.maxDistanceToWaypoint ="),
            "MoveControl": ("this.mob.getStepHeight()", "this.mob.getJumpControl().jump()"),
        }
        clips = {name: source_clip(name, fragments, archive)
                 for name, fragments in requirements.items()}
    width = float32(0.6)
    base_step = float32(0.6)
    rise_rows = []
    for rise in (0, 0.1, 0.125, 0.5, 0.6, 0.625, 1, 1.125, 1.126):
        rise_rows.append({
            "rise": rise,
            "direct_height_condition": rise <= .1,
            "base_move_control_rise_exceeds_step_height": rise > base_step,
            "walk_evaluator_floor_rise_gate_allows": rise <= max(1.125, base_step),
        })
    handoff = [
        {"entity_tick_mod_5": phase, "invalid_slot_stop_immediate": True,
         "valid_slot_on_direct_rejection_requests_path_now": phase == 0,
         "ticks_until_next_request_if_condition_persists": (-phase) % 5}
        for phase in range(5)
    ]
    result = {
        "scope": "T35 input gates and timing, no world, path search, or controller execution",
        "entity_source": str(source.relative_to(ROOT)), "entity_source_sha256": sha(data),
        "forge_source": shape_receipt["native_shape_source"], "forge_members": clips,
        "closed_wood_door_default": "DOOR_WOOD_CLOSED, negative path malus",
        "closed_iron_door_default": "DOOR_IRON_CLOSED, negative path malus",
        "open_door_default": "DOOR_OPEN, neutral path malus; still subject to physical collision",
        "base_step_height": base_step,
        "path_advance_horizontal_tolerance_per_axis": float32(.75 - float32(width / 2)),
        "path_advance_vertical_comparison": "strictly less than 1.0, or corner shortcut",
        "arrival_error_cutoff": .12, "rise_threshold_controls": rise_rows,
        "path_request_phase_controls": handoff,
        "runtime_checks": [
            "Closed door vs already open door in otherwise same aisle and same paid cohort.",
            "Valid full-block destination beyond bottom stair vs destination itself on bottom stair.",
            "Log node, requested Y, actual feet Y, yaw and UUID during five-tick handoff window.",
        ],
    }
    assert handoff[1]["ticks_until_next_request_if_condition_persists"] == 4
    assert not rise_rows[-1]["walk_evaluator_floor_rise_gate_allows"]
    (OUT / "t35-route-handoff.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
