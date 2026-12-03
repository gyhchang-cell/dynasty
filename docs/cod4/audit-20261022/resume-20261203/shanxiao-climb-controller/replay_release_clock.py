"""Execute the saved Dynasty and GeckoLib animation-clock branches in Python."""

import hashlib
import json
import sys
from functools import cache
from pathlib import Path
from zipfile import ZipFile

from readback import ASSET, ID, ROOT, read, ref

HELPERS = ROOT / "tools/cod4/program-release-regression"
sys.path.insert(0, str(HELPERS))
from release_program import CompiledClass, Method, Object, read_decoder
from release_scalar import ScalarEvaluator, float32

PARSER = ROOT / "docs/art/armor-arctic-binary-followup-20261114/read-class-python.py"
MOD = ROOT / "modpack/mods/dynasty-1.4.0.jar"
REBUILD = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"
GECKO_JAR = ROOT / "modpack/mods/geckolib-forge-1.20.1-4.8.4.jar"
GECKO = "software/bernie/geckolib/core/animation/"
CTRL, STATE = GECKO + "AnimationController", GECKO + "AnimationController$State"
ENTITY = "com/dynasty/blueprint/TemplateMob"
SUB, KIND = ENTITY + "$1", ENTITY + "$Kind"
ANIM, LOOP = GECKO + "Animation", GECKO + "Animation$LoopType"
QUEUE = GECKO + "AnimationProcessor$QueuedAnimation"
LOOP_DESC = f"(Lsoftware/bernie/geckolib/core/animatable/GeoAnimatable;L{CTRL};L{ANIM};)Z"
PROCESS = Method(CTRL, "processCurrentAnimation", "(DDZ)V")
ADJUST = Method(SUB, "adjustTick", "(D)D")
CLOCK_END = 138


class ClockEvaluator(ScalarEvaluator):
    @cache
    def program(self, method):
        to_call = {0x89: "l2f / (J)F", 0x8D: "f2d / (F)D", 0x62: "fadd / (FF)F", 0x6B: "dmul / (DD)D"}
        return {pc: (0xB8, raw, "fixture/ClimbFloat / " + to_call[op]) if op in to_call else (op, raw, callee)
                for pc, (op, raw, callee) in super().program(method).items()}

    def invoke(self, method, receiver, values):
        if method.owner == "fixture/ClimbFloat":
            if method.name == "fadd":
                return float32(sum(values))
            if method.name == "dmul":
                return values[0] * values[1]
            return float32(values[0])
        return super().invoke(method, receiver, values)


class Inputs:
    def __init__(self, classes):
        self.vm = ClockEvaluator(classes, self)
        self.states = {name: Object(STATE) for name in ("RUNNING", "STOPPED", "PAUSED", "TRANSITIONING")}
        self.kinds = {name: Object(KIND) for name in ("BEAST", "BRONZE_SNAKE")}

    @staticmethod
    def evaluate(method):
        return method.name in {"adjustTick", "lambda$static$2", "lambda$static$3"}

    @staticmethod
    def instance_of(value, owner):
        return owner == "java/lang/Double" and isinstance(value, float)

    def static(self, owner, field, descriptor):
        return {STATE: self.states, KIND: self.kinds}[owner][field]

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == ENTITY:
            key = {"m_9236_": "world", "m_6084_": "alive", "m_21224_": "dying"}.get(name, name)
            return receiver.fields[key]
        if name == "m_46467_":
            return receiver.fields["time"]
        if owner in (SUB, CTRL) and name == "getAnimationState":
            return receiver.fields["animationState"]
        if owner == CTRL and name == "resetEventKeyFrames":
            receiver.fields["loop_resets"] += 1
            return None
        if owner == CTRL and name == "adjustTick":
            return self.vm.run(ADJUST, receiver, args)
        if owner == QUEUE or owner == ANIM:
            return receiver.fields[name]
        if owner == LOOP and name == "shouldPlayAgain":
            return self.vm.run(Method(LOOP, receiver.fields["implementation"], LOOP_DESC), None, args)
        if owner == "java/lang/Math" and name == "max":
            return max(args)
        if owner == "java/util/function/Function" and name == "apply":
            return 1.0
        if owner == "java/lang/Double" and name == "doubleValue":
            return receiver
        raise ValueError(f"Unexpected clock dependency: {method}")

    def sample(self, duration, loop, first, ticks, *, kind="BEAST", face="south", skill=0):
        mob = Object(ENTITY, {"kind": self.kinds[kind], "climbFace": face, "climbStartTime": first if face else -1,
                              "skillId": skill, "skillStartTime": first if skill else -1,
                              "actionAge": 5.5, "animationPartial": 0.0, "alive": True, "dying": False,
                              "world": Object("net/minecraft/world/level/Level", {"time": first})})
        stage = Object(QUEUE, {"animation": Object(ANIM, {"length": duration}),
                               "loopType": Object(LOOP, {"implementation": "lambda$static$3" if loop else "lambda$static$2"})})
        fields = {"this$0": mob, "currentAnimation": stage, "animatable": mob, "animationSpeedModifier": object(),
                  "shouldResetTick": False, "tickOffset": float(first), "loop_resets": 0}
        controller = Object(SUB, fields)
        data = []
        for tick in ticks:
            # Reflect the RUNNING path of process() around the executed adjustTick and loop branch.
            fields["animationState"] = self.states["RUNNING"]
            mob.fields["world"].fields["time"] = int(tick)
            mob.fields["animationPartial"] = tick % 1
            adjusted = self.vm.run(ADJUST, controller, [tick])
            loc = {0: controller, 1: adjusted, 3: tick, 5: False}
            prior_resets = fields["loop_resets"]
            self.vm.execute(PROCESS, loc, 0, stop_before=CLOCK_END)
            data.append({"wall_age": tick - first, "entering_branch_tick": adjusted, "sampled_keyframe_tick": loc[1],
                         "loop_reset": fields["loop_resets"] != prior_resets,
                         "paused": fields["animationState"] is self.states["PAUSED"]})
        return data


def main():
    with ZipFile(GECKO_JAR) as z:
        binary = {k: z.read(k + ".class") for k in (CTRL, LOOP)}
    with ZipFile(MOD) as release, ZipFile(REBUILD) as rebuilt:
        binary[SUB] = release.read(SUB + ".class")
        assert rebuilt.read(SUB + ".class") == binary[SUB]
    decoder = read_decoder(PARSER)
    classes = {k: CompiledClass.read(decoder, raw) for k, raw in binary.items()}
    boundary = next(r for r in classes[CTRL].method_body(PROCESS) if r["offset"] == CLOCK_END)
    assert "MolangParser / INSTANCE" in boundary["constant"]
    clips = read(ASSET / f"animations/blueprint/{ID}.animation.json")["animations"]
    length = lambda n: clips[f"animation.{ID}.{n}"]["animation_length"] * 20
    vm = Inputs(classes)
    ticks = [1095 + n / 2 for n in range(18, 37)]
    wall = vm.sample(length("climb"), True, 1095, ticks)
    local = vm.sample(length("climb"), True, 1095, ticks, kind="BRONZE_SNAKE")
    hurt = vm.sample(length("hurt"), False, 1095, [1107.5, 1108])
    assert all(row["sampled_keyframe_tick"] == 0 and row["loop_reset"] for row in wall if row["wall_age"] >= 12)
    assert next(row for row in local if row["wall_age"] == 13)["sampled_keyframe_tick"] == 1
    assert all(row["paused"] and row["sampled_keyframe_tick"] >= 10 for row in hurt)
    print(json.dumps({
        "scope": "Executes compiled Dynasty adjustTick, GeckoLib super.adjustTick, and GeckoLib loop/pause decision through instruction 138. No frame drawing or real entity actor.",
        "fixture_inputs": "Each supplied frame enters RUNNING after the clip is established, with live BEAST and synchronized face/epoch at tick 1095, playback rate 1. The hurt variant injects the already-selected hurt clip while the face remains present. The local-clock control bypasses the BEAST epoch override using BRONZE_SNAKE.",
        "carriers": [ref(path) for path in (MOD, REBUILD, GECKO_JAR)],
        "members": {key + ".class": hashlib.sha256(raw).hexdigest() for key, raw in binary.items()},
        "helpers": [ref(PARSER), ref(HELPERS / "release_program.py"), ref(HELPERS / "release_scalar.py")],
        "wall_climb": wall, "local_clock_control": local, "wall_hurt_clock": hurt,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
