"""Secondary edited bodies, visible native controls and the installed local loop."""

from itertools import chain
import json
import sys
from zipfile import ZipFile

from evidence import HERE, ROOT, RELEASE, REBUILD, RESOURCES, bones, digest, lookup, read, reference
from poses import Pose

sys.path.insert(0, str(HERE.parent / "shanxiao-climb-controller"))
from replay_release_clock import ANIM, CLOCK_END, CTRL, GECKO_JAR, LOOP, PROCESS, QUEUE, Inputs
from release_program import CompiledClass, Method, Object, read_decoder
from run_fixture import PARSER


ACTOR_CLASS = "com/dynasty/expansion/SecondaryMob"
ACTION_CLASS = "com/dynasty/expansion/SecondaryCombatActions"
RENDERER_CLASS = "com/dynasty/expansion/ExpansionClient$Model"
ART_RUN = ROOT / "docs/art/secondary-cuboid-v1/native/cuboid-strict16-all31-01"
ADJUST_LOCAL = Method(CTRL, "adjustTick", "(D)D")
ACTORS = {"venom_scorpion": ("pinch", "sting"), "stone_worm": ("burrow", "eruption"),
          "corpse_beetle": ("burrow", "eruption"), "giant_python": ("coil",),
          "carp_spirit": ("pounce", "return_water")}


class BodyLoop(Inputs):
    def run_frames(self, duration, ticks):
        animator = Object(ACTOR_CLASS)
        animation = Object(ANIM, {"length": duration})
        loop = Object(LOOP, {"implementation": "lambda$static$3"})
        clip = Object(QUEUE, {"animation": animation, "loopType": loop})
        controller = Object(CTRL, {"animatable": animator, "currentAnimation": clip,
                                   "animationState": self.states["RUNNING"], "animationSpeedModifier": None,
                                   "shouldResetTick": False, "tickOffset": 100.0, "loop_resets": 0})
        frames = []
        for tick in ticks:
            now = tick + 100
            adjusted = self.vm.run(ADJUST_LOCAL, controller, [now])
            local = {0: controller, 1: adjusted, 3: now, 5: False}
            self.vm.execute(PROCESS, local, 0, stop_before=CLOCK_END)
            frames.append({"local_age_ticks": tick, "sampled_ticks": local[1],
                           "total_wraps": controller.fields["loop_resets"]})
        return frames


def track_signals(rig, clip, tick):
    pose = Pose(rig, clip["bones"], tick)
    body = pose.pivot("body").round(5).tolist()
    if "stinger" in rig:
        return {"body_pivot": body, "stinger_pivot": pose.pivot("stinger").round(5).tolist(),
                "left_to_right_pincer_gap": round(pose.gap(pose.parts["left_pincer"], pose.parts["right_pincer"]), 5)}
    points = pose.points([n for n, cuboids in pose.parts.items() if cuboids])
    body_pose = {"body_pivot": body, "head_pivot": pose.pivot("head").round(5).tolist(),
                 "bottom_y": round(float(points[:, 1].min()), 5)}
    if "segment_6" in rig:
        body_pose["head_to_tail_gap"] = round(pose.gap(pose.parts["head"], pose.parts["segment_6"]), 5)
    if "tail_tip" in rig and "left_fin" in rig:
        body_pose["tail_tip_pivot"] = pose.pivot("tail_tip").round(5).tolist()
    return body_pose


def original_art(actor):
    out = []
    for image in sorted(ART_RUN.glob(f"*-{actor}-*.png")):
        index = image.name.split("-", 1)[0]
        raw = ART_RUN / f"{index}-state.json"
        frame = read(raw)
        assert frame["entity"] == actor and frame["stage"] == int(index)
        out.append({"image": reference(image), "input": reference(raw), **frame})
    assert len(out) == 11
    assert not any(row["clip"] in ACTORS[actor] for row in out)
    return out


def normalized(binary, rows):
    def resolved(row):
        if row["op"] == "invokedynamic":
            constant_pool_index = int(row["operands_hex"][:4], 16)
            _, bootstrap, signature = binary.scope["cp"][constant_pool_index]
            return binary.scope["sym"](signature), binary.scope["boot"][bootstrap]
        return row.get("constant", row["operands_hex"])
    return [(r["op"], resolved(r)) for r in rows]


def main():
    decoder = read_decoder(PARSER)
    method = Method(ACTOR_CLASS, "registerControllers",
                    "(Lsoftware/bernie/geckolib/core/animation/AnimatableManager$ControllerRegistrar;)V")
    with ZipFile(GECKO_JAR) as jar:
        gecko = {k: CompiledClass.read(decoder, jar.read(k + ".class")) for k in (CTRL, LOOP)}
    with ZipFile(RELEASE) as release, ZipFile(REBUILD) as rebuild:
        classes = {}
        for name in (ACTOR_CLASS, ACTION_CLASS, RENDERER_CLASS):
            data = release.read(name + ".class")
            built = rebuild.read(name + ".class")
            classes[name] = {"release_sha256": digest(data), "rebuilt_sha256": digest(built)}
            if name == ACTOR_CLASS:
                actors = [CompiledClass.read(decoder, raw) for raw in (data, built)]
            else:
                assert data == built, name
        selectors = [[m for m in binary.scope["methods"] if m["name"].startswith("lambda$registerControllers$")][0]
                     for binary in actors]
        assert all(any("/ thenLoop /" in str(r.get("constant")) for r in selector["instructions"]) for selector in selectors)
        assert normalized(actors[0], selectors[0]["instructions"]) == normalized(actors[1], selectors[1]["instructions"])
        ctor = actors[0].method_body(method)
        assert normalized(actors[0], ctor) == normalized(actors[1], actors[1].method_body(method))
        window = next(i for i, row in enumerate(ctor) if row.get("constant") == "body")
        assert ctor[window + 1]["op"] == "op_07"  # Four transition ticks.
        manifest = ART_RUN / "runtime-manifest.json"
        bindings = lookup(manifest)
        result = {}
        for actor, targets in ACTORS.items():
            asset = {k: f"assets/dynasty/{folder}/secondary/{actor}.{suffix}"
                     for k, folder, suffix in (("rig", "geo", "geo.json"), ("animation", "animations", "animation.json"),
                                               ("texture", "textures/entity", "png"))}
            packaged = {k: release.read(path) for k, path in asset.items()}
            assert all(packaged[k] == rebuild.read(path) == (RESOURCES / path).read_bytes() for k, path in asset.items())
            native_matches = {k: digest(packaged[k]) == bindings[path] for k, path in asset.items()}
            assert native_matches["animation"]
            if actor != "carp_spirit":
                assert all(native_matches.values())
            rig = bones(packaged["rig"])
            bank = json.loads(packaged["animation"])["animations"]
            authored = {}
            for clip_name in targets:
                clip = bank[clip_name]
                duration = round(clip["animation_length"] * 20)
                age = list(range(duration + 7))
                clock = BodyLoop(gecko).run_frames(duration, age)
                assert clock[duration]["sampled_ticks"] == 0 and clock[duration + 4]["sampled_ticks"] == 4
                authored[clip_name] = {
                    "duration_ticks": duration, "loop_default": clip["loop"], "same_channels_as_special": clip == bank["special"],
                    "clip_space_frames": [{"tick": tick, **track_signals(rig, clip, tick)}
                                          for tick in range(duration + 1)],
                    "established_local_loop": clock,
                }
            duplicate = {a: [b for b in targets if a != b and bank[a] == bank[b]] for a in targets}
            result[actor] = {
                "assets": {k: {"member": path, "sha256": digest(packaged[k])} for k, path in asset.items()},
                "native_asset_matches": native_matches, "authored": authored,
                "exact_duplicate_action_names": duplicate, "native_frames": original_art(actor),
            }
    print(json.dumps({
        "scope": "Four actors match the old art capture in all three asset types. Carp matches the animation only. Both current carriers agree. Old art scenes selected generic synchronized keys. Named clips are tested separately on an already-running Gecko clock, without a packet-delay, transition or autonomous client pose claim.",
        "carrier": reference(RELEASE), "gecko": reference(GECKO_JAR), "native_manifest": reference(ART_RUN / "runtime-manifest.json"),
        "classes": classes, "body_controller_semantics_match": True,
        "binding_lines": [reference(ROOT / "src/main/java/com/dynasty/expansion" / name) for name in
                          ("ExpansionClient.java", "SecondaryMob.java", "SecondaryCombatActions.java")],
        "finite_action_source_windows": {
            "venom_scorpion": {"start": 0, "first_possible_touch": 6, "last_contact_attempt": 12, "cancel": 18},
            "stone_worm_and_corpse_beetle": {"start": 0, "last_burrow_tick": 18, "eruption_first_tick": 19,
                                           "last_eruption_contact_attempt": 30},
            "giant_python": {"hold_duration_when_bound": 32, "body_refresh_every_valid_hold_tick": True},
            "carp_spirit": {"launch": 5, "contact_attempts": [6, 18], "return_first_tick": 19,
                            "return_cancels_if_in_water_or_at": 44},
        },
        "actors": result,
    }, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
