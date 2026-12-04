"""Bind native source controls and measure interrupted body endpoints, entirely offline."""
import csv
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "resume-20261203/cod1-marsh-procession-body"))
from evidence import REBUILD, RELEASE, RESOURCES, ROOT, bones, digest, read, reference
from poses import Pose

ACTOR = "mojia_jueying_cike"
REGISTRY = "com/dynasty/blueprint/elite"
SOURCES = ROOT / "src/main/java"
NATIVE_INDEX = (HERE.parents[1] / "resume-20261129/model-native-audit/retained-native-frame-index.json")
PARTS = ("ink_case", "left_fold_wing", "left_outer_fold", "left_dagger_carriage", "left_reverse_dagger",
         "right_dagger_carriage", "right_reverse_dagger", "left_silk_tail1", "right_silk_tail1")
BRANCHES = (
    ("stealth", (0, 1, 69, 70, 72, 78, 79, 80, 81, 83, 110), (79, 80)),
    ("field", (0, 3, 4, 5, 9, 10, 14, 15, 26, 27, 38, 39, 50, 51, 55, 56, 57, 90, 91), (3, 4, 14, 26, 38, 50, 55)),
    ("mist", (0, 1, 3, 4, 5, 6, 7, 8, 28, 57, 58), (0, 3, 5)),
)
REFERENCE_ROOT = ROOT / "tools/cod4/legacy-migration-acceptance/helpers/halley-migration/batch-053"
WIGHT_BASE = REFERENCE_ROOT / "sources/Angry-Pixel__The-Betweenlands/src/main/java/thebetweenlands"


def named_source(path, contains):
    lines = path.read_text().splitlines()
    locations = {}
    for phrase in contains:
        locations[phrase] = next(num for num, line in enumerate(lines, 1) if phrase in line)
    return {**reference(path), "lines": locations}


def inputs():
    geo = f"assets/dynasty/geo/blueprint/elite/{ACTOR}.geo.json"
    animation = f"assets/dynasty/animations/blueprint/elite/{ACTOR}.animation.json"
    historical = read(NATIVE_INDEX)["v35"]["assets"][ACTOR]
    with ZipFile(RELEASE) as current, ZipFile(REBUILD) as rebuild:
        members = {n: digest(current.read(n)) for n in (geo, animation)}
        for n, sha in members.items():
            assert sha == digest(rebuild.read(n)) == digest((RESOURCES / n).read_bytes()) == historical["body_assets"][n]
        classes = [f"{REGISTRY}/InkAssassin{suffix}.class" for suffix in ("", "$1")]
        classes += [f"{REGISTRY}/client/InkAssassinRenderer{suffix}.class" for suffix in ("", "$1")]
        class_bytes = {n: {"current": digest(current.read(n)), "rebuild": digest(rebuild.read(n))} for n in classes}
        assert all(row["current"] == row["rebuild"] for row in class_bytes.values())
        body, actions = bones(current.read(geo)), json.loads(current.read(animation))["animations"]
    assert historical["fixture_requested_skill"] == 412
    assert all(frame["skill_elapsed_verified"] is None for frame in historical["frames"])
    return body, actions, {"resources": members, "classes": class_bytes,
                           "earlier_index": reference(NATIVE_INDEX), "only_native_sequence": historical["webp"],
                           "native_frame_count": len(historical["frames"]), "native_selected_skill": 412}


def sample_body(body, actions):
    def pose(clip, t):
        return Pose(body, actions[f"animation.{ACTOR}.{clip}"]["bones"], t)
    idle = pose("idle", 0)
    # Match the exact same vertex in every pose, even when rotational rounding changes ties.
    weapons = tuple(f"{side}_reverse_dagger" for side in ("left", "right"))
    edge = {part: (i, j) for part in weapons for i, j in
            [np.unravel_index(np.argmax(np.linalg.norm(np.array([b.vertices for b in idle.parts[part]]) -
                idle.pivot(part), axis=2)), (len(idle.parts[part]), 8))]}
    def point(p, n):
        i, j = edge[n]
        return p.parts[n][i].vertices[j]
    def cmove(a, b, part):
        return float(np.linalg.norm(a - b))
    def delta(p, q):
        return {**{n: cmove(p.pivot(n), q.pivot(n), n) for n in PARTS},
                **{n + "_distal_vertex": cmove(point(p, n), point(q, n), n) for n in weapons}}
    output = {"hurt_target_distance_by_tick": {tick: delta(pose("hurt", tick), idle) for tick in (0, 2, 7)},
              "as_authored_stealth_visible_count": {}, "branches": {}}
    with (HERE / "local-transition-poses.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("authored_clip", "action_age", "part", "x_px", "y_px", "z_px", "distance_to_idle0_px"))
        for clip, ticks, edges in BRANCHES:
            results = {}
            for t in ticks:
                current = pose(clip, t)
                distance = delta(current, idle)
                for n in PARTS:
                    writer.writerow([clip, t, n, *np.round(current.pivot(n), 6), round(distance[n], 6)])
                for n in weapons:
                    writer.writerow([clip, t, n + "_distal_vertex", *np.round(point(current, n), 6),
                                     round(distance[n + "_distal_vertex"], 6)])
                if t in edges:
                    results[t] = {"to_idle0": distance, "to_first_hurt_frame": delta(current, pose("hurt", 0)),
                                  "to_hurt_peak_at_2": delta(current, pose("hurt", 2))}
                if clip == "stealth":
                    output["as_authored_stealth_visible_count"][t] = (0 if 1 <= t < 80 else
                        sum(len(cuboids) for name, cuboids in current.parts.items() if name != "death_wash"))
            output["branches"][clip] = results
    assert output["branches"]["field"][4]["to_idle0"]["left_dagger_carriage"] > 1.9
    assert output["branches"]["field"][14]["to_idle0"]["left_dagger_carriage"] > 4.9
    assert output["as_authored_stealth_visible_count"][79] == 0 < output["as_authored_stealth_visible_count"][80]
    return output


def main():
    body, actions, provenance = inputs()
    sources = {
        "selector": named_source(SOURCES / REGISTRY / "InkAssassin.java",
                                  ("private void stop(", "void breakField(", "boolean concealed(",
                                   "public String visualAnimation()", "if(def==STEALTH){setInvisible(false)",
                                   'new AnimationController<InkAssassin>(this,"body",0')),
        "renderer": named_source(SOURCES / REGISTRY / "client/InkAssassinRenderer.java",
                                  ("b.setHidden(e.concealed())",)),
        "anchor_damage": named_source(SOURCES / REGISTRY / "InkSpike.java", (
            "public boolean hurt", "public void die")),
        "reference_fixtures": named_source(SOURCES / REGISTRY / "InkAssassinGameTests.java", (
            "void finiteConcealmentKeepsColliderAndBackContactReallyTriplesDamage",
            "void aLateWallCancelsRearEmergenceWithoutRefundingCooldown",
            "void fourRealDiagonalPassesDealFourContactsAndAnchorsExpire",
            "void nativePlayerSweepAgainstNearbyBaitActuallyBreaksAnAnchor")),
        "clock": named_source(SOURCES / "com/dynasty/blueprint/combat/TimedAttack.java", (
            "public void cancel()", "public void stun(", "now < stunnedUntil")),
    }
    research = {
        "candidate": "The Betweenlands Wight. Independently readable implementation reference, not a research-gate credit.",
        "upstream_commit": "eafac1c217cdf304d477b025708e0dadf82b6953",
        "local_source_manifest": reference(REFERENCE_ROOT / "source-manifest.json"),
        "body_renderer": named_source(WIGHT_BASE / "client/render/entity/RenderWight.java",
                                       ("if(!entity.isVolatile())", "this.mainModel = MODEL_HEAD_ONLY;", "this.mainModel = MODEL;")),
        "synchronized_state": named_source(WIGHT_BASE / "common/entity/mobs/EntityWight.java",
                                            ("this.volatileReceivedDamage += dealtDamage", "this.setVolatile(false)", "this.dataManager.set(VOLATILE_STATE_DW")),
        "application": "Use paired positive/abort capture with visible full-body branch and same actor. Wight switches silhouette with its own synchronized volatile state; the Dynasty model has distinct timing.",
    }
    data = {"inputs": provenance, "sources": sources, "model_space": sample_body(body, actions),
            "related_reference_candidate": research,
            "limits": "No live ink anchor interruption, no client transition frames, no hit result measured from these poses."}
    (HERE / "interrupt-evidence.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
