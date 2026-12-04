"""Index one original COD1 shield trace and two pinned rig references, without launching a client."""

import json
import math
from pathlib import Path
import re

from audit_formations import HERE, ROOT, reference


def shield_trace():
    log_path = ROOT / "docs/blueprint-cod1/evidence/regression-cod1-3-272.txt"
    lines = log_path.read_text().splitlines()
    source = [dict(line=i, record=line) for i, line in enumerate(lines, 1)
              if "[blueprint-cover-candidate]" in line or "[blueprint-autonomy-cover]" in line]
    assert len(source) == 14
    def get_position(label, row):
        raw = re.search(rf"{label}=\(([^)]*)\)", row["record"])[1]
        return tuple(map(float, raw.split(", ")))
    first = get_position("shield", source[0])
    at_cover = next(row for row in source if "tick=40 " in row["record"])
    at_stop = source[-1]
    assert "cover=true" in at_cover["record"] and "pathTarget=BlockPos" in at_cover["record"]
    assert "tick=180 " in at_stop["record"] and "node=none/done" in at_stop["record"]
    assert "onGround=true" in at_stop["record"] and "phase=IDLE skill=0" in at_stop["record"]
    return {"original": reference(log_path), "trace_rows": source,
            "initial_position": first, "cover_position_tick40": get_position("shield", at_cover),
            "last_position_tick180": get_position("position", at_stop),
            "horizontal_total_net_displacement": math.dist(first, get_position("position", at_stop)),
            "actors": "One registered shield soldier. Nearby two classified allies are BacklineCow in this test, never both crossbow soldiers.",
            "limits": "Sparse shared server clock; no actor UUID, client animation, foot contact, yaw or weapon matrices."}


def pinned(root, files):
    base = ROOT / "tools/cod4/immune-feedback-research/sources" / root
    info = json.loads((base / "source.json").read_text())
    return {"repo": info["repo"], "commit": info["commit"], "record": reference(base / "source.json"),
            "read_source": [{**reference(base / name), "lines": lines} for name, lines in files]}


def main():
    t = "src/main/java/twilightforest/"
    a = "src/main/java/com/github/alexmodguy/alexscaves/"
    data = {
        "shield_trace": shield_trace(),
        "twilight_forest": {
            **pinned("TeamTwilight__twilightforest",
                     [(t + "client/model/entity/UpperGoblinKnightModel.java", [(79, 92), (116, 162)]),
                      (t + "entity/monster/UpperGoblinKnight.java", [(137, 143), (236, 258)])]),
            "application": "Spear under right arm and shield under left. Explicit shield counter-rotation and constrained arm swing preserve frontal defense in locomotion. Treat the soldier's shield yaw, blade axis and gait as independent observations."},
        "alexs_caves": {
            **pinned("AlexModGuy__AlexsCaves",
                     [(a + "client/model/DeepOneKnightModel.java", [(225, 247), (384, 393)]),
                      (a + "client/render/entity/DeepOneKnightRenderer.java", [(14, 28)]),
                      (a + "server/entity/living/DeepOneKnightEntity.java", [(119, 132), (143, 156)])]),
            "application": "Render the held arm chain and world weapon separately through the release and pickup. Use to disambiguate actual object transfer from an authored support hand that never reaches its object."},
        "knight_phantoms": {
            **pinned("TeamTwilight__twilightforest",
                     [(t + "entity/boss/KnightPhantom.java", [(407, 465), (516, 520), (552, 575)]),
                      (t + "entity/ai/goal/PhantomUpdateFormationAndMoveGoal.java", [(82, 104), (138, 199)]),
                      (t + "client/renderer/entity/KnightPhantomRenderer.java", [(46, 61)]),
                      (t + "client/model/entity/KnightPhantomModel.java", [(110, 116)])]),
            "application": "The source preserves an individual attacker while the others join a new route; the model renderer reads the actual charge bit. Use a same-cohort sample that records shared formation progress and separate action ages per actor.",
            "bind_pose_card_viewed": reference(ROOT / "build/creature-reference-1000/cards/twilightforest-KnightPhantomModel.png"),
            "card_limit": "Older untextured partial extraction. The card shows detached limbs and provides no route or gameplay evidence."},
        "reference_status": "Three scoped implementation comparisons read from pinned local source. No new formal credit or production asset change.",
    }
    (HERE / "shield-and-reference-controls.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
